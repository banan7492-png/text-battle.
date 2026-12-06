import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import Game, StorageError
from core.models import Ability, Effect, Item
from core.profile import CharacterProfile
from data import JsonProfileRepository, JsonSaveRepository, app_dir, load_config, resource_path

DEFAULT_CONFIG = Path(__file__).parent.parent / "data" / "characters.json"


def new_game(seed=1, moves=0):
    game = Game(seed=seed)
    game.start_game(load_config(DEFAULT_CONFIG))
    for _ in range(moves):
        game.auto_action()
    return game


class TempDirCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)


class SaveRepositoryTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.repo = JsonSaveRepository(self.folder / "saves")

    def test_save_and_load_keeps_state(self):
        game = new_game(seed=3, moves=5)
        self.repo.save("slot1", game)
        loaded = self.repo.load("slot1")

        self.assertEqual(game.history, loaded.history)
        self.assertEqual([(c.name, c.health) for c in game.characters],
                         [(c.name, c.health) for c in loaded.characters])
        self.assertEqual(game.current_actor.name, loaded.current_actor.name)

    def test_loaded_game_can_be_continued(self):
        self.repo.save("slot1", new_game(seed=3, moves=5))
        loaded = self.repo.load("slot1")
        for _ in range(1000):
            if loaded.winner:
                break
            loaded.auto_action()
        self.assertIsNotNone(loaded.winner)

    def test_effects_survive_save(self):
        game = new_game(moves=0)
        hero = game.team("heroes")[0]
        hero.add_effect(Effect("Ярість", bonus=0.3, turns=2))
        self.repo.save("fx", game)
        loaded = self.repo.load("fx")
        effect = loaded.find(hero.name).effects[0]
        self.assertEqual((effect.name, effect.bonus, effect.turns), ("Ярість", 0.3, 2))

    def test_last_is_the_newest(self):
        self.assertIsNone(self.repo.last())
        self.repo.save("first", new_game())
        self.repo.save("second", new_game(moves=2))
        self.repo.save("first", new_game(moves=4))  # перезапис робить його найновішим
        self.assertEqual([s.name for s in self.repo.list()], ["first", "second"])
        self.assertEqual(self.repo.last().name, "first")

    def test_list_info(self):
        game = new_game(moves=2)
        info = self.repo.save("a", game)
        self.assertEqual(info.turn, game.turn.number)
        self.assertEqual(self.repo.list()[0].turn, game.turn.number)

    def test_list_skips_broken_files(self):
        self.repo.save("good", new_game())
        (self.folder / "saves" / "bad.json").write_text("{ не json", encoding="utf-8")
        self.assertEqual([s.name for s in self.repo.list()], ["good"])

    def test_load_missing(self):
        with self.assertRaises(StorageError):
            self.repo.load("nothing")

    def test_load_broken_file(self):
        self.repo.save("x", new_game())
        (self.folder / "saves" / "x.json").write_text("{ не json", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.repo.load("x")

    def test_load_damaged_game_data(self):
        self.repo.save("x", new_game())
        path = self.folder / "saves" / "x.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["game"]["characters"]
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(StorageError):
            self.repo.load("x")

    def test_unknown_version(self):
        self.repo.save("x", new_game())
        path = self.folder / "saves" / "x.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["version"] = 99
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(StorageError):
            self.repo.load("x")

    def test_bad_names(self):
        for name in ["", "   ", "../hack", "a/b", "a" * 41]:
            with self.assertRaises(StorageError, msg=name):
                self.repo.save(name, new_game())

    def test_name_with_spaces_and_cyrillic(self):
        self.repo.save("мій сейв", new_game())
        self.assertEqual(self.repo.list()[0].name, "мій_сейв")
        self.repo.load("мій сейв")

    def test_delete(self):
        self.repo.save("x", new_game())
        self.repo.delete("x")
        self.assertEqual(self.repo.list(), [])
        with self.assertRaises(StorageError):
            self.repo.delete("x")

    def test_no_temp_files_left(self):
        self.repo.save("x", new_game())
        names = [p.name for p in (self.folder / "saves").iterdir()]
        self.assertEqual(names, ["x.json"])


class ProfileRepositoryTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.repo = JsonProfileRepository(self.folder / "user_characters.json")

    def test_empty_when_no_file(self):
        self.assertEqual(self.repo.load_all(), [])

    def test_add_and_reload(self):
        self.repo.add(CharacterProfile("Лицар", 90, 12, armor=3, resist=0.2, speed=120))
        again = JsonProfileRepository(self.folder / "user_characters.json").load_all()
        self.assertEqual([(p.name, p.health, p.armor, p.resist, p.speed) for p in again],
                         [("Лицар", 90, 3, 0.2, 120)])

    def test_items_and_abilities_roundtrip(self):
        profile = CharacterProfile("Жрець", 60, 5)
        profile.add_item(Item("Посох", damage=2, bonus=0.1))
        profile.add_ability(Ability("Світло", kind="heal", power=20,
                                    effect=Effect("Спокій", bonus=0.1, turns=2), on_self=True))
        self.repo.add(profile)
        loaded = self.repo.load_all()[0]
        self.assertEqual(loaded, profile)

    def test_duplicate_name(self):
        self.repo.add(CharacterProfile("Лицар", 90, 12))
        with self.assertRaises(StorageError):
            self.repo.add(CharacterProfile("лицар", 50, 5))

    def test_delete(self):
        self.repo.add(CharacterProfile("A", 10, 1))
        self.repo.add(CharacterProfile("B", 10, 1))
        self.repo.delete("a")
        self.assertEqual([p.name for p in self.repo.load_all()], ["B"])
        with self.assertRaises(StorageError):
            self.repo.delete("A")

    def test_broken_file(self):
        (self.folder / "user_characters.json").write_text("[{\"name\": \"X\"}]", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.repo.load_all()

    def test_user_character_can_play(self):
        self.repo.add(CharacterProfile("Лицар", 90, 12))
        config = load_config(DEFAULT_CONFIG)
        config.heroes = [self.repo.load_all()[0]]
        game = Game(seed=2)
        game.start_game(config)
        saves = JsonSaveRepository(self.folder / "saves")
        saves.save("s", game)
        self.assertEqual(saves.load("s").team("heroes")[0].name, "Лицар")


class ConfigAndPathsTest(unittest.TestCase):
    def test_default_config_loads(self):
        config = load_config(DEFAULT_CONFIG)
        self.assertTrue(config.heroes and config.enemies)

    def test_missing_config(self):
        with self.assertRaises(StorageError):
            load_config("no_such_file.json")

    def test_env_overrides_app_dir(self):
        old = os.environ.get("TEXTBATTLE_HOME")
        os.environ["TEXTBATTLE_HOME"] = "/tmp/somewhere"
        try:
            self.assertEqual(app_dir(), Path("/tmp/somewhere"))
        finally:
            if old is None:
                del os.environ["TEXTBATTLE_HOME"]
            else:
                os.environ["TEXTBATTLE_HOME"] = old

    def test_default_app_dir_is_inside_home(self):
        old = os.environ.pop("TEXTBATTLE_HOME", None)
        try:
            self.assertEqual(app_dir().name, "TextBattle")
        finally:
            if old is not None:
                os.environ["TEXTBATTLE_HOME"] = old


class ResourcePathTest(unittest.TestCase):
    def test_from_source(self):
        self.assertEqual(resource_path("data", "characters.json"), DEFAULT_CONFIG.resolve())
        self.assertTrue(resource_path("data", "characters.json").exists())

    def test_frozen_uses_meipass(self):
        with tempfile.TemporaryDirectory() as tmp:
            sys.frozen = True
            sys._MEIPASS = tmp
            try:
                self.assertEqual(resource_path("data", "x.json"), Path(tmp) / "data" / "x.json")
            finally:
                del sys.frozen
                del sys._MEIPASS


if __name__ == "__main__":
    unittest.main()
