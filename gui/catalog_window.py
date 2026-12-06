"""
Каталог персонажів: прокручуваний список карток (портрет, ім'я, коротка інформація).

Усе, що ходить у мережу (оновлення списку, завантаження портретів), робить окремий
потік, щоб вікно не зависало. Потік повертає результат сигналами Qt.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QPushButton, QScrollArea, QVBoxLayout, QWidget)

from core import StorageError, profile_from_entry

PORTRAIT_SIZE = 120
PORTRAIT_THREADS = 4
DESCRIPTION_LIMIT = 220

# потоки, що ще працюють; тримаємо посилання, щоб Python не знищив їх посеред роботи
_running = set()


class CatalogWorker(QThread):
    """Оновлює список (за потреби) і докачує портрети, яких ще немає на диску."""
    progress = pyqtSignal(str)
    listed = pyqtSignal(object)        # новий список CatalogEntry
    portrait = pyqtSignal(str, str)    # id персонажа, шлях до файлу
    failed = pyqtSignal(str)

    def __init__(self, catalog, entries, refresh):
        super().__init__()
        self.catalog = catalog
        self.entries = entries
        self.refresh = refresh

    def run(self):
        try:
            if self.refresh:
                self.entries = self.catalog.refresh(
                    lambda done, total: self.progress.emit(f"Список: {done}/{total}"))
                self.listed.emit(self.entries)
            self._load_portraits()
        except StorageError as e:
            self.failed.emit(str(e))

    def _load_portraits(self):
        missing = [e for e in self.entries if self.catalog.cached_portrait(e) is None]
        if not missing:
            return
        errors = 0
        with ThreadPoolExecutor(max_workers=PORTRAIT_THREADS) as pool:
            jobs = {pool.submit(self.catalog.fetch_portrait, e): e for e in missing}
            for number, job in enumerate(as_completed(jobs), 1):
                try:
                    self.portrait.emit(jobs[job].id, str(job.result()))
                except StorageError:
                    errors += 1
                self.progress.emit(f"Портрети: {number}/{len(missing)}")
        if errors:
            self.failed.emit(f"Не вдалося завантажити портретів: {errors}")


class CharacterCard(QFrame):
    """Одна картка: портрет зліва, текст і кнопка справа."""
    add_clicked = pyqtSignal(object)

    def __init__(self, entry):
        super().__init__()
        self.entry = entry
        self.setFrameShape(QFrame.Shape.StyledPanel)

        self.picture = QLabel("...")
        self.picture.setFixedSize(PORTRAIT_SIZE, PORTRAIT_SIZE)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)

        name = QLabel(f"<b style='font-size:15px'>{entry.name}</b>")
        title = QLabel(entry.title)
        info = QLabel(f"{entry.short_info()} · {entry.nation}")
        text = entry.description
        if len(text) > DESCRIPTION_LIMIT:
            text = text[:DESCRIPTION_LIMIT].rstrip() + "…"
        description = QLabel(text)
        description.setWordWrap(True)

        button = QPushButton("Додати до гри")
        button.clicked.connect(lambda: self.add_clicked.emit(self.entry))

        right = QVBoxLayout()
        for label in (name, title, info, description):
            right.addWidget(label)
        right.addStretch()
        right.addWidget(button, alignment=Qt.AlignmentFlag.AlignRight)

        layout = QHBoxLayout(self)
        layout.addWidget(self.picture)
        layout.addLayout(right, 1)

    def set_portrait(self, path):
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.picture.setText("немає\nпортрета")
            return
        self.picture.setPixmap(pixmap.scaled(
            PORTRAIT_SIZE, PORTRAIT_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))


class CatalogWindow(QDialog):
    def __init__(self, catalog, profiles, parent=None, autostart=True):
        super().__init__(parent)
        self.setWindowTitle("Каталог персонажів")
        self.resize(720, 640)
        self.catalog = catalog
        self.profiles = profiles
        self.cards = {}       # id персонажа -> картка
        self.worker = None

        self.search = QLineEdit()
        self.search.setPlaceholderText("Пошук за іменем")
        self.search.textChanged.connect(self.apply_filter)
        self.refresh_button = QPushButton("Оновити з сервера")
        self.refresh_button.clicked.connect(lambda: self.start_worker(refresh=True))
        self.status = QLabel("")

        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.refresh_button)

        self.cards_layout = QVBoxLayout()
        self.cards_layout.addStretch()
        holder = QWidget()
        holder.setLayout(self.cards_layout)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(scroll, 1)
        layout.addWidget(self.status)

        try:
            self.show_entries(self.catalog.entries())
        except StorageError as e:
            self.status.setText(str(e))
        if autostart:
            # порожній кеш - перший запуск, одразу тягнемо дані; інакше лише докачуємо портрети
            self.start_worker(refresh=not self.cards)

    # ---------------------------------------------------------------- картки

    def show_entries(self, entries):
        for card in self.cards.values():
            self.cards_layout.removeWidget(card)
            card.deleteLater()
        self.cards = {}
        for entry in entries:
            card = CharacterCard(entry)
            card.add_clicked.connect(self.add_to_game)
            path = self.catalog.cached_portrait(entry)  # лише диск, без мережі
            if path:
                card.set_portrait(path)
            self.cards[entry.id] = card
            self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)
        self.apply_filter()
        if entries:
            self.status.setText(f"Персонажів: {len(entries)}")

    def apply_filter(self):
        needle = self.search.text().strip().casefold()
        for card in self.cards.values():
            card.setVisible(needle in card.entry.name.casefold())

    def set_portrait(self, char_id, path):
        card = self.cards.get(char_id)
        if card:
            card.set_portrait(path)

    # ---------------------------------------------------------------- потік

    def start_worker(self, refresh):
        if self.worker is not None and self.worker.isRunning():
            return
        entries = [card.entry for card in self.cards.values()]
        if not refresh and not entries:
            return
        worker = CatalogWorker(self.catalog, entries, refresh)
        worker.progress.connect(self.status.setText)
        worker.listed.connect(self.show_entries)
        worker.portrait.connect(self.set_portrait)
        worker.failed.connect(self.status.setText)
        worker.finished.connect(lambda: self.worker_done(worker))
        self.worker = worker
        _running.add(worker)
        self.refresh_button.setEnabled(False)
        worker.start()

    def worker_done(self, worker):
        _running.discard(worker)
        if worker is self.worker:
            self.refresh_button.setEnabled(True)

    def done(self, result):
        # закрили вікно: потік дороблює у фоні, але вікно він уже не чіпає
        if self.worker is not None and self.worker.isRunning():
            for signal in (self.worker.progress, self.worker.listed,
                           self.worker.portrait, self.worker.failed):
                signal.disconnect()
        super().done(result)

    # ---------------------------------------------------------------- гра

    def add_to_game(self, entry):
        try:
            profile = profile_from_entry(entry)
            self.profiles.add(profile)
        except (StorageError, ValueError) as e:
            QMessageBox.warning(self, "Помилка", str(e))
            return
        self.status.setText(f"«{profile.name}» додано до гри: HP {profile.health:g}, "
                            f"шкода {profile.damage:g}. Він з'явиться в «Нова гра»")
