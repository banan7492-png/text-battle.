"""Невеликі діалоги: склад команди, список сейвів, створення персонажа."""
from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                             QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMessageBox, QPushButton, QSpinBox,
                             QVBoxLayout)

from core import StorageError
from core.profile import CharacterProfile


def show_time(iso):
    """Час у сейві зберігається в UTC, показуємо місцевий."""
    return datetime.fromisoformat(iso).astimezone().strftime("%d.%m.%Y %H:%M")


class NewGameDialog(QDialog):
    """Вибір героїв: стандартних і створених користувачем."""

    def __init__(self, heroes, default_names, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Нова гра")
        self.heroes = heroes

        self.list = QListWidget()
        for profile in heroes:
            item = QListWidgetItem(f"{profile.name}  (HP {profile.health:g}, шкода {profile.damage:g})")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            checked = profile.name in default_names
            item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            self.list.addItem(item)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Оберіть героїв:"))
        layout.addWidget(self.list)
        layout.addWidget(buttons)

    def selected(self):
        return [p for i, p in enumerate(self.heroes)
                if self.list.item(i).checkState() == Qt.CheckState.Checked]

    def _accept(self):
        if not self.selected():
            QMessageBox.warning(self, "Нова гра", "Оберіть хоча б одного героя")
            return
        self.accept()


class LoadDialog(QDialog):
    """Список сейвів. Тут же можна видалити зайвий."""

    def __init__(self, saves, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Завантажити гру")
        self.saves = saves
        self.chosen = None

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self._load())
        self.load_button = QPushButton("Завантажити")
        self.load_button.clicked.connect(self._load)
        self.delete_button = QPushButton("Видалити")
        self.delete_button.clicked.connect(self._delete)
        cancel = QPushButton("Скасувати")
        cancel.clicked.connect(self.reject)

        row = QHBoxLayout()
        row.addWidget(self.delete_button)
        row.addStretch()
        row.addWidget(self.load_button)
        row.addWidget(cancel)

        layout = QVBoxLayout(self)
        layout.addWidget(self.list)
        layout.addLayout(row)
        self.resize(420, 300)
        self._fill()

    def _fill(self):
        self.list.clear()
        for info in self.saves.list():
            item = QListWidgetItem(f"{info.name}  -  крок {info.turn}, {show_time(info.saved_at)}")
            item.setData(Qt.ItemDataRole.UserRole, info.name)
            self.list.addItem(item)
        has_saves = self.list.count() > 0
        if has_saves:
            self.list.setCurrentRow(0)
        self.load_button.setEnabled(has_saves)
        self.delete_button.setEnabled(has_saves)

    def _current_name(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _load(self):
        self.chosen = self._current_name()
        if self.chosen:
            self.accept()

    def _delete(self):
        name = self._current_name()
        if name is None:
            return
        answer = QMessageBox.question(self, "Видалити сейв", f"Видалити «{name}»?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.saves.delete(name)
        except StorageError as e:
            QMessageBox.warning(self, "Помилка", str(e))
        self._fill()


class CharacterDialog(QDialog):
    """Створення власного персонажа (базові характеристики)."""

    def __init__(self, taken_names, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Новий персонаж")
        self.taken = [n.casefold() for n in taken_names]
        self.profile = None

        self.name = QLineEdit()
        self.health = self._spin(1, 9999, 100)
        self.damage = self._spin(1, 999, 15)
        self.armor = self._spin(0, 999, 0)
        self.speed = self._spin(1, 1000, 100)
        self.resist = QDoubleSpinBox()
        self.resist.setRange(0, 1)
        self.resist.setSingleStep(0.05)

        form = QFormLayout()
        form.addRow("Ім'я", self.name)
        form.addRow("Здоров'я", self.health)
        form.addRow("Шкода", self.damage)
        form.addRow("Броня", self.armor)
        form.addRow("Резист (0..1)", self.resist)
        form.addRow("Швидкість", self.speed)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    @staticmethod
    def _spin(low, high, value):
        spin = QSpinBox()
        spin.setRange(low, high)
        spin.setValue(value)
        return spin

    def _accept(self):
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, "Новий персонаж", "Ім'я не може бути порожнім")
            return
        if name.casefold() in self.taken:
            QMessageBox.warning(self, "Новий персонаж", f"Ім'я «{name}» уже зайняте")
            return
        try:
            self.profile = CharacterProfile(
                name=name, health=self.health.value(), damage=self.damage.value(),
                armor=self.armor.value(), resist=round(self.resist.value(), 2),
                speed=self.speed.value())
        except ValueError as e:
            QMessageBox.warning(self, "Новий персонаж", str(e))
            return
        self.accept()
