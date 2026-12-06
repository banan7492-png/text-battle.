"""
Головне вікно гри.

Вікно працює як консоль: у великому полі виводиться журнал бою, а замість
вводу з клавіатури гравець тисне кнопки (дія, потім ціль). Рухом гри керують
сигнали Qt: натискання кнопки викликає обробник, обробник просуває гру.
"""
from functools import partial

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QAction, QFontDatabase
from PyQt6.QtWidgets import (QGroupBox, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                             QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
                             QToolBar, QVBoxLayout, QWidget)

from core import Game, GameConfig, StorageError
from .catalog_window import CatalogWindow
from .dialogs import CharacterDialog, LoadDialog, NewGameDialog

KIND_NAMES = {"physical": "фізична", "magic": "магічна", "heal": "лікування"}


class MainWindow(QMainWindow):
    def __init__(self, config, saves, profiles, delay=400, catalog=None):
        super().__init__()
        self.config = config      # стандартні герої й вороги
        self.saves = saves
        self.profiles = profiles
        self.catalog = catalog    # каталог персонажів із сервера (може бути None)
        self.delay = delay        # пауза перед ходом комп'ютера, мс

        self.game = None
        self.slot = None          # назва сейву, з яким працюємо
        self.unsaved = False      # чи були ходи після останнього збереження
        self.shown = 0            # скільки рядків журналу вже у вікні

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.computer_move)

        self.setWindowTitle("Текстова битва")
        self.resize(950, 620)
        self._build_toolbar()
        self._build_body()
        self.refresh_toolbar()
        self.write("Оберіть «Нова гра» або «Продовжити» на панелі зверху.")

    # ---------------------------------------------------------------- побудова вікна

    def _build_toolbar(self):
        bar = QToolBar("Меню")
        bar.setMovable(False)
        self.addToolBar(bar)

        self.new_action = self._action(bar, "Нова гра", self.new_game)
        self.continue_action = self._action(bar, "Продовжити", self.continue_last)
        self.save_action = self._action(bar, "Зберегти", self.save_clicked)
        self.load_action = self._action(bar, "Завантажити...", self.load_clicked)
        bar.addSeparator()
        self.character_action = self._action(bar, "Новий персонаж...", self.create_character)
        self.catalog_action = self._action(bar, "Каталог...", self.open_catalog)
        self.catalog_action.setEnabled(self.catalog is not None)

    def _action(self, bar, text, handler):
        action = QAction(text, self)
        action.triggered.connect(handler)
        bar.addAction(action)
        return action

    def _build_body(self):
        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)

        self.console = QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setFont(mono)

        self.state_view = QPlainTextEdit()
        self.state_view.setReadOnly(True)
        self.state_view.setFont(mono)

        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(QLabel("Стан бійців"))
        side_layout.addWidget(self.state_view)

        splitter = QSplitter()
        splitter.addWidget(self.console)
        splitter.addWidget(side)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        # сюди кладемо кнопки вибору дії або цілі
        self.choice_box = QGroupBox()
        self.choice_layout = QHBoxLayout(self.choice_box)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addWidget(splitter, 1)
        layout.addWidget(self.choice_box)
        self.setCentralWidget(central)
        self.clear_choices("")

    def refresh_toolbar(self):
        self.continue_action.setEnabled(self.saves.last() is not None)
        self.save_action.setEnabled(self.game is not None)

    # ---------------------------------------------------------------- вивід

    def write(self, text):
        self.console.appendPlainText(text)

    def flush_log(self):
        """Дописує в консоль тільки нові рядки журналу."""
        history = self.game.history
        for line in history[self.shown:]:
            self.write(line)
        self.shown = len(history)

    def show_state(self):
        lines = []
        for c in self.game.characters:
            mark = " " if c.is_alive else "x"
            effects = ", ".join(e.name for e in c.effects)
            team = "Герої " if c.team == "heroes" else "Вороги"
            line = f"{mark} {team} {c.name}: {c.health:g}/{c.max_health:g} HP"
            lines.append(line + (f" ({effects})" if effects else ""))
        self.state_view.setPlainText("\n".join(lines))

    def error(self, message):
        QMessageBox.warning(self, "Помилка", message)

    # ---------------------------------------------------------------- кнопки вибору

    def clear_choices(self, title):
        self.choice_box.setTitle(title)
        while self.choice_layout.count():
            item = self.choice_layout.takeAt(0)
            item.widget().deleteLater()

    def set_choices(self, title, options):
        """options - список пар (текст кнопки, функція без аргументів)."""
        self.clear_choices(title)
        for text, callback in options:
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, cb=callback: cb())
            self.choice_layout.addWidget(button)

    # ---------------------------------------------------------------- хід гри

    def start(self, game, slot=None):
        """Підставляє гру у вікно (нову або завантажену) і запускає її."""
        self.timer.stop()
        self.game = game
        self.slot = slot
        self.unsaved = False
        self.shown = 0
        self.console.clear()
        self.refresh_toolbar()
        self.advance()

    def advance(self):
        """Показує нове, а далі або чекає гравця, або планує хід комп'ютера."""
        self.flush_log()
        self.show_state()

        if self.game.winner:
            who = "Герої" if self.game.winner == "heroes" else "Вороги"
            self.clear_choices(f"Гру закінчено: {who} перемогли")
            return

        actor = self.game.current_actor
        if actor.team == "heroes":
            self.ask_action(actor)
        else:
            self.clear_choices(f"Ходить {actor.name}...")
            self.timer.start(self.delay)

    def computer_move(self):
        if self.game is None or self.game.winner:
            return
        self.game.auto_action()
        self.unsaved = True
        self.advance()

    def ask_action(self, actor):
        options = [("Звичайна атака", partial(self.ask_target, actor, 0))]
        for number, ability in enumerate(actor.profile.abilities, 1):
            text = f"{ability.name} ({KIND_NAMES.get(ability.kind, ability.kind)})"
            options.append((text, partial(self.ask_target, actor, number)))
        self.set_choices(f"Хід: {actor.name}. Оберіть дію", options)

    def ask_target(self, actor, action_id):
        targets = [c for c in self.game.characters if actor.can_target(action_id, c)]
        options = [(f"{t.name} ({t.health:g}/{t.max_health:g})",
                    partial(self.do_action, action_id, t.name)) for t in targets]
        options.append(("Назад", partial(self.ask_action, actor)))
        self.set_choices(f"{actor.name}: оберіть ціль", options)

    def do_action(self, action_id, target_name):
        self.game.do_action(action_id, target_name)
        self.unsaved = True
        self.advance()

    # ---------------------------------------------------------------- сейви

    def confirm_discard(self):
        """Питає, чи можна кинути гру з незбереженими ходами."""
        if not self.unsaved:
            return True
        answer = QMessageBox.question(
            self, "Незбережені ходи", "Є ходи після останнього збереження. Продовжити без збереження?")
        return answer == QMessageBox.StandardButton.Yes

    def save_game(self, name):
        info = self.saves.save(name, self.game)
        self.slot = info.name
        self.unsaved = False
        self.refresh_toolbar()
        self.write(f"[Збережено: {info.name}]")

    def load_save(self, name):
        self.start(self.saves.load(name), name)

    def save_clicked(self):
        name, ok = QInputDialog.getText(self, "Зберегти гру", "Назва сейву:",
                                        text=self.slot or "save1")
        if not ok:
            return
        try:
            self.save_game(name)
        except StorageError as e:
            self.error(str(e))

    def load_clicked(self):
        if not self.confirm_discard():
            return
        dialog = LoadDialog(self.saves, self)
        accepted = dialog.exec()
        self.refresh_toolbar()  # у діалозі сейви могли видалити
        if accepted and dialog.chosen:
            try:
                self.load_save(dialog.chosen)
            except StorageError as e:
                self.error(str(e))

    def continue_last(self):
        if not self.confirm_discard():
            return
        last = self.saves.last()
        if last is None:
            self.error("Збережених ігор ще немає")
            return
        try:
            self.load_save(last.name)
        except StorageError as e:
            self.error(str(e))

    # ---------------------------------------------------------------- нова гра, персонажі

    def new_game(self):
        if not self.confirm_discard():
            return
        try:
            mine = self.profiles.load_all()
        except StorageError as e:
            self.error(str(e))
            return
        heroes = self.config.heroes + mine
        default_names = [p.name for p in self.config.heroes]
        dialog = NewGameDialog(heroes, default_names, self)
        if dialog.exec():
            self.start_new(dialog.selected())

    def start_new(self, team):
        game = Game()
        try:
            game.start_game(GameConfig(heroes=team, enemies=self.config.enemies))
        except ValueError as e:
            self.error(str(e))
            return
        self.start(game)

    def create_character(self):
        taken = [p.name for p in self.config.heroes + self.config.enemies]
        dialog = CharacterDialog(taken, self)
        if not dialog.exec():
            return
        try:
            self.profiles.add(dialog.profile)
        except StorageError as e:
            self.error(str(e))
            return
        self.write(f"[Створено персонажа «{dialog.profile.name}», він з'явиться в списку нової гри]")

    def open_catalog(self):
        CatalogWindow(self.catalog, self.profiles, self).exec()

    def closeEvent(self, event):
        if self.confirm_discard():
            self.timer.stop()
            event.accept()
        else:
            event.ignore()
