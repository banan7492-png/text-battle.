import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # вікна без екрана
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QPushButton
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

from core.profile import CharacterProfile
from data import JsonProfileRepository, JsonSaveRepository, load_config

DEFAULT_CONFIG = Path(__file__).parent.parent / "data" / "characters.json"


@unittest.skipUnless(HAVE_QT, "PyQt6 не встановлено")
class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from gui import MainWindow
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.config = load_config(DEFAULT_CONFIG)
        self.saves = JsonSaveRepository(self.folder / "saves")
        self.profiles = JsonProfileRepository(self.folder / "user.json")
        self.window = MainWindow(self.config, self.saves, self.profiles, delay=0)
        self.addCleanup(self.close_window)

    def close_window(self):
        self.window.unsaved = False  # інакше closeEvent покаже діалог і тест зависне
        self.window.close()

    # --- помічники

    def settle(self):
        """Чекає, поки комп'ютер доходить свої ходи."""
        for _ in range(500):
            if not self.window.timer.isActive():
                break
            QTest.qWait(1)
        QTest.qWait(1)  # дати Qt прибрати старі кнопки

    def buttons(self):
        return [b for b in self.window.choice_box.findChildren(QPushButton)
                if not b.isHidden() or b.parent() is self.window.choice_box]

    def click(self, index):
        self.buttons()[index].click()
        self.settle()

    def start(self, seed_team=None):
        self.window.start_new(seed_team or self.config.heroes)
        self.settle()

    def play_to_the_end(self):
        for _ in range(500):
            if self.window.game.winner:
                return
            self.click(0)          # звичайна атака
            self.click(0)          # перша ціль

    # --- тести

    def test_start_state(self):
        self.assertFalse(self.window.save_action.isEnabled())
        self.assertFalse(self.window.continue_action.isEnabled())
        self.assertIn("Нова гра", self.window.console.toPlainText())

    def test_new_game_shows_log_state_and_actions(self):
        self.start()
        text = self.window.console.toPlainText()
        self.assertIn("Крок 1", text)
        self.assertIn("Воїн", self.window.state_view.toPlainText())
        self.assertIn("Гоблін", self.window.state_view.toPlainText())
        self.assertTrue(self.window.save_action.isEnabled())
        self.assertEqual(self.window.game.current_actor.team, "heroes")
        self.assertEqual(self.buttons()[0].text(), "Звичайна атака")

    def test_action_then_target_makes_a_move(self):
        self.start()
        actor = self.window.game.current_actor.name
        self.click(0)
        self.assertIn("оберіть ціль", self.window.choice_box.title())
        self.assertEqual(self.buttons()[-1].text(), "Назад")
        self.click(0)
        self.assertIn(f"{actor} б'є", self.window.console.toPlainText())
        self.assertTrue(self.window.unsaved)

    def test_back_returns_to_actions(self):
        self.start()
        self.click(0)
        self.click(len(self.buttons()) - 1)
        self.assertIn("Оберіть дію", self.window.choice_box.title())

    def test_play_until_winner(self):
        self.start()
        self.play_to_the_end()
        self.assertIsNotNone(self.window.game.winner)
        self.assertIn("перемогли", self.window.console.toPlainText())
        self.assertEqual(self.buttons(), [])

    def test_save_and_load_restores_game(self):
        self.start()
        self.click(0)
        self.click(0)
        before = [(c.name, c.health) for c in self.window.game.characters]
        self.window.save_game("slot1")
        self.assertFalse(self.window.unsaved)
        self.assertEqual(self.window.slot, "slot1")

        self.click(0)
        self.click(0)  # ще хід після збереження
        self.window.load_save("slot1")
        self.settle()
        self.assertEqual([(c.name, c.health) for c in self.window.game.characters], before)
        self.assertFalse(self.window.unsaved)
        self.assertIn("Крок 1", self.window.console.toPlainText())

    def test_continue_enabled_after_save(self):
        self.start()
        self.window.save_game("a")
        self.assertTrue(self.window.continue_action.isEnabled())

    def test_loading_does_not_leave_old_timer_running(self):
        self.start()
        self.window.save_game("a")
        self.window.load_save("a")
        self.window.load_save("a")
        self.settle()
        self.assertFalse(self.window.timer.isActive())

    def test_user_character_can_be_picked(self):
        self.profiles.add(CharacterProfile("Лицар", 90, 12))
        team = [self.profiles.load_all()[0]]
        self.start(team)
        self.assertIn("Лицар", self.window.state_view.toPlainText())

    def test_clashing_team_shows_error_instead_of_crash(self):
        shown = []
        self.window.error = shown.append
        clash = CharacterProfile("Гоблін", 10, 1)  # таке ім'я вже є у ворогів
        self.window.start_new([clash])
        self.assertEqual(len(shown), 1)
        self.assertIsNone(self.window.game)


class FakeCatalog:
    """Каталог без мережі: тримає список у пам'яті, портрети лежать у папці."""

    def __init__(self, folder, entries):
        self.folder = Path(folder)
        self._entries = entries

    def entries(self):
        return list(self._entries)

    def refresh(self, progress=None):
        return list(self._entries)

    def cached_portrait(self, entry):
        path = self.folder / f"{entry.id}.png"
        return path if path.exists() else None

    def fetch_portrait(self, entry):
        return self.cached_portrait(entry)


@unittest.skipUnless(HAVE_QT, "PyQt6 не встановлено")
class CatalogWindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from core.catalog import CatalogEntry
        from gui.catalog_window import CatalogWindow
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        entries = [
            CatalogEntry("albedo", "Albedo", "Kreideprinz", "Geo", "Sword", "Mondstadt", 5, "Alchemist"),
            CatalogEntry("amber", "Amber", "Outrider", "Pyro", "Bow", "Mondstadt", 4, "Scout"),
        ]
        self.catalog = FakeCatalog(self.folder, entries)
        self.profiles = JsonProfileRepository(self.folder / "user.json")
        self.window = CatalogWindow(self.catalog, self.profiles, autostart=False)
        self.addCleanup(self.window.close)

    def test_one_card_per_character(self):
        self.assertEqual(sorted(self.window.cards), ["albedo", "amber"])

    def test_search_hides_other_cards(self):
        self.window.search.setText("alb")
        self.assertFalse(self.window.cards["albedo"].isHidden())
        self.assertTrue(self.window.cards["amber"].isHidden())
        self.window.search.setText("")
        self.assertFalse(self.window.cards["amber"].isHidden())

    def test_portrait_is_shown_on_card(self):
        from PyQt6.QtGui import QImage
        path = self.folder / "albedo.png"
        image = QImage(20, 30, QImage.Format.Format_RGB32)
        image.fill(0xFF0000)
        image.save(str(path))
        self.window.set_portrait("albedo", path)
        self.assertFalse(self.window.cards["albedo"].picture.pixmap().isNull())

    def test_add_to_game(self):
        self.window.add_to_game(self.catalog.entries()[1])
        self.assertEqual([p.name for p in self.profiles.load_all()], ["Amber"])

    def test_adding_twice_shows_error_instead_of_crash(self):
        from unittest import mock
        entry = self.catalog.entries()[1]
        self.window.add_to_game(entry)
        with mock.patch("gui.catalog_window.QMessageBox.warning") as warning:
            self.window.add_to_game(entry)
        self.assertEqual(warning.call_count, 1)
        self.assertEqual(len(self.profiles.load_all()), 1)


if __name__ == "__main__":
    unittest.main()
