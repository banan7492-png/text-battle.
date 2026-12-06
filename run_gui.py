"""Запуск графічного вікна гри:  python run_gui.py  (потрібен PyQt6)."""
import sys

from PyQt6.QtWidgets import QApplication, QMessageBox

from core import StorageError
from data import (GenshinApi, JsonCatalogRepository, JsonProfileRepository, JsonSaveRepository,
                  app_dir, load_config, resource_path)
from gui import MainWindow

DEFAULT_CONFIG = resource_path("data", "characters.json")


def main():
    app = QApplication(sys.argv)

    folder = app_dir()
    saves = JsonSaveRepository(folder / "saves")
    profiles = JsonProfileRepository(folder / "user_characters.json")
    catalog = JsonCatalogRepository(folder / "catalog", GenshinApi())
    try:
        config = load_config(DEFAULT_CONFIG)
    except StorageError as e:
        QMessageBox.critical(None, "Помилка", str(e))
        return 1

    window = MainWindow(config, saves, profiles, catalog=catalog)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
