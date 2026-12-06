from core.config import GameConfig
from core.errors import StorageError
from .files import read_json


def load_config(path) -> GameConfig:
    """Читає стандартних героїв і ворогів з файлу, що йде разом із грою."""
    try:
        return GameConfig.from_dict(read_json(path))
    except FileNotFoundError:
        raise StorageError(f"Немає файлу з персонажами: {path}")
    except (KeyError, TypeError, ValueError) as e:
        raise StorageError(f"Файл {path} має неправильний формат: {e}")
