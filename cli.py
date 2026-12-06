"""Консольний запуск гри (шар представлення).

Запуск:  python cli.py

Файли користувача (сейви й створені персонажі) лежать у системній папці
додатків, див. data/paths.py.
"""
from datetime import datetime

from core import Game, GameConfig, StorageError, profile_from_entry
from core.profile import CharacterProfile
from data import (GenshinApi, JsonCatalogRepository, JsonProfileRepository, JsonSaveRepository,
                  app_dir, load_config, resource_path)

DEFAULT_CONFIG = resource_path("data", "characters.json")


# ---------------------------------------------------------------- дрібні помічники

def show_time(iso):
    """Час у сейві зберігається в UTC, показуємо місцевий."""
    return datetime.fromisoformat(iso).astimezone().strftime("%d.%m.%Y %H:%M")


def ask_number(label, default):
    raw = input(f"{label} [{default}]: ").strip()
    if not raw:
        return default
    try:
        value = float(raw.replace(",", "."))
    except ValueError:
        raise ValueError(f"«{raw}» - не число")
    return int(value) if value.is_integer() else value


def ask_index(label, count):
    """Питає номер від 1 до count."""
    raw = input(label).strip()
    if not raw.isdigit() or not 1 <= int(raw) <= count:
        raise ValueError("Невірний номер")
    return int(raw) - 1


def show_state(game):
    for c in game.characters:
        mark = "  " if c.is_alive else "x "
        effects = ", ".join(e.name for e in c.effects)
        print(f"{mark}[{c.team}] {c.name}: {c.health}/{c.max_health} HP"
              + (f"  ({effects})" if effects else ""))


# ---------------------------------------------------------------- гра

class Session:
    """Одна партія: сама гра плюс те, що потрібно для збереження."""

    def __init__(self, game, saves, slot=None):
        self.game = game
        self.saves = saves
        self.slot = slot        # назва сейву, з яким ми працюємо
        self.unsaved = False    # чи були ходи після останнього збереження

    def save(self):
        default = self.slot or "save1"
        name = input(f"Назва сейву [{default}]: ").strip() or default
        info = self.saves.save(name, self.game)
        self.slot = info.name
        self.unsaved = False
        print(f"Збережено: {info.name}")

    def choose_action(self, actor):
        """Повертає номер дії, або None, якщо гравець вирішив вийти."""
        print(f"\nХід: {actor.name}")
        print("  0 - звичайна атака")
        for i, ab in enumerate(actor.profile.abilities, 1):
            print(f"  {i} - {ab.name} ({ab.kind})")
        while True:
            raw = input("Дія (s - зберегти, h - історія, q - вийти): ").strip().lower()
            if raw == "q":
                if self.unsaved and input("Є незбережені ходи. Вийти? (y/n): ").lower() != "y":
                    continue
                return None
            if raw == "s":
                try:
                    self.save()
                except StorageError as e:
                    print(f"Помилка: {e}")
                continue
            if raw == "h":
                print("\n".join(self.game.history))
                continue
            if raw.isdigit() and int(raw) <= len(actor.profile.abilities):
                return int(raw)
            print("Невірний вибір")

    def choose_target(self, actor, action_id):
        targets = [c for c in self.game.characters if actor.can_target(action_id, c)]
        for i, t in enumerate(targets, 1):
            print(f"  {i} - {t.name} ({t.health} HP)")
        while True:
            raw = input("Ціль: ").strip()
            if raw.isdigit() and 1 <= int(raw) <= len(targets):
                return targets[int(raw) - 1]
            print("Невірний вибір")

    def play(self):
        game = self.game
        shown = len(game.history)  # те, що вже було до цього запуску, не повторюємо
        show_state(game)
        while not game.winner:
            print("\n".join(game.history[shown:]))
            shown = len(game.history)

            actor = game.current_actor
            if actor.team == "heroes":
                action_id = self.choose_action(actor)
                if action_id is None:
                    return
                target = self.choose_target(actor, action_id)
                game.do_action(action_id, target.name)
            else:
                game.auto_action()
            self.unsaved = True

        print("\n".join(game.history[shown:]))
        show_state(game)


# ---------------------------------------------------------------- пункти меню

def new_game(config, profiles, saves):
    heroes = config.heroes + profiles.load_all()
    print("Доступні герої:")
    for i, p in enumerate(heroes, 1):
        print(f"  {i} - {p.name} (HP {p.health:g}, шкода {p.damage:g})")

    raw = input("Номери через пробіл [Enter - стандартна команда]: ").split()
    if raw:
        picked = []
        for number in raw:
            if not number.isdigit() or not 1 <= int(number) <= len(heroes):
                raise ValueError(f"Невірний номер: {number}")
            picked.append(heroes[int(number) - 1])
        team = picked
    else:
        team = config.heroes

    game = Game()
    game.start_game(GameConfig(heroes=team, enemies=config.enemies))
    Session(game, saves).play()


def continue_game(saves):
    last = saves.last()
    if last is None:
        raise StorageError("Збережених ігор ще немає")
    print(f"Завантажуємо «{last.name}» (крок {last.turn})")
    Session(saves.load(last.name), saves, last.name).play()


def load_game(saves):
    found = saves.list()
    if not found:
        raise StorageError("Збережених ігор ще немає")
    for i, s in enumerate(found, 1):
        print(f"  {i} - {s.name}, крок {s.turn}, {show_time(s.saved_at)}")
    chosen = found[ask_index("Який сейв: ", len(found))]
    Session(saves.load(chosen.name), saves, chosen.name).play()


def create_character(config, profiles):
    name = input("Ім'я: ").strip()
    if not name:
        raise ValueError("Ім'я не може бути порожнім")
    taken = [p.name for p in config.heroes + config.enemies]
    if name.casefold() in (t.casefold() for t in taken):
        raise ValueError(f"Ім'я «{name}» уже зайняте стандартними персонажами")

    profile = CharacterProfile(
        name=name,
        health=ask_number("Здоров'я", 100),
        damage=ask_number("Шкода", 15),
        armor=ask_number("Броня", 0),
        resist=ask_number("Резист (від 0 до 1)", 0),
        speed=ask_number("Швидкість", 100),
    )  # межі значень перевіряє сам профіль
    profiles.add(profile)
    print(f"Персонажа «{name}» збережено")


def delete_character(profiles):
    mine = profiles.load_all()
    if not mine:
        raise StorageError("Ви ще не створили жодного персонажа")
    for i, p in enumerate(mine, 1):
        print(f"  {i} - {p.name}")
    chosen = mine[ask_index("Кого видалити: ", len(mine))]
    profiles.delete(chosen.name)
    print(f"Видалено: {chosen.name}")


# ---------------------------------------------------------------- каталог персонажів

def refresh_catalog(catalog):
    print("Завантажуємо список із сервера...")

    def progress(done, total):
        print(f"\r  {done}/{total}", end="", flush=True)

    entries = catalog.refresh(progress)
    print(f"\nГотово, персонажів у каталозі: {len(entries)}")


def list_catalog(catalog):
    entries = catalog.entries()
    if not entries:
        raise StorageError("Каталог порожній, спершу оновіть його (пункт 1)")
    for i, e in enumerate(entries, 1):
        print(f"  {i:>3} - {e.name} ({e.short_info()})")
    return entries


def show_character(catalog):
    entries = list_catalog(catalog)
    entry = entries[ask_index("Номер персонажа: ", len(entries))]
    print(f"\n{entry.name}  -  {entry.title}")
    print(f"Стихія: {entry.vision}, зброя: {entry.weapon}, регіон: {entry.nation}, рідкість: {entry.rarity}★")
    if entry.description:
        print(entry.description)
    print(f"Графіка (сервер): {entry.image_url}")
    try:
        # з кешу, а якщо там немає - завантажуємо й кладемо в кеш
        print(f"Графіка (файл):   {catalog.fetch_portrait(entry)}")
    except StorageError as e:
        print(f"Портрет недоступний: {e}")


def add_from_catalog(catalog, profiles):
    entries = list_catalog(catalog)
    entry = entries[ask_index("Кого додати до гри: ", len(entries))]
    profile = profile_from_entry(entry)
    profiles.add(profile)
    print(f"«{profile.name}» додано: HP {profile.health:g}, шкода {profile.damage:g}, "
          f"швидкість {profile.speed:g}. Він з'явиться у виборі героїв нової гри")


def catalog_menu(catalog, profiles):
    while True:
        print("\n--- Каталог персонажів ---")
        print("1 - Оновити з сервера")
        print("2 - Список персонажів")
        print("3 - Докладно про персонажа")
        print("4 - Додати персонажа до гри")
        print("0 - Назад")
        try:
            choice = input("> ").strip()
            if choice == "1":
                refresh_catalog(catalog)
            elif choice == "2":
                list_catalog(catalog)
            elif choice == "3":
                show_character(catalog)
            elif choice == "4":
                add_from_catalog(catalog, profiles)
            elif choice == "0":
                return
            else:
                print("Невідома команда")
        except (StorageError, ValueError) as e:
            print(f"\nПомилка: {e}")


def main():
    folder = app_dir()
    saves = JsonSaveRepository(folder / "saves")
    profiles = JsonProfileRepository(folder / "user_characters.json")
    catalog = JsonCatalogRepository(folder / "catalog", GenshinApi())
    try:
        config = load_config(DEFAULT_CONFIG)
    except StorageError as e:
        print(f"Помилка: {e}")
        return

    while True:
        last = saves.last()
        print("\n1 - Нова гра")
        print("2 - Продовжити" + (f" («{last.name}», {show_time(last.saved_at)})" if last else ""))
        print("3 - Завантажити гру зі списку")
        print("4 - Створити персонажа")
        print("5 - Видалити свого персонажа")
        print("6 - Каталог персонажів (з сервера)")
        print("0 - Вихід")
        try:
            choice = input("> ").strip()
            if choice == "1":
                new_game(config, profiles, saves)
            elif choice == "2":
                continue_game(saves)
            elif choice == "3":
                load_game(saves)
            elif choice == "4":
                create_character(config, profiles)
            elif choice == "5":
                delete_character(profiles)
            elif choice == "6":
                catalog_menu(catalog, profiles)
            elif choice == "0":
                break
            else:
                print("Невідома команда")
        except (StorageError, ValueError) as e:
            print(f"Помилка: {e}")
        except (EOFError, KeyboardInterrupt):
            print()
            break


if __name__ == "__main__":
    main()
