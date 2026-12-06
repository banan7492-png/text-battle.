"""Дві дрібні функції для JSON-файлів, спільні для всіх сховищ."""
import json
from pathlib import Path

from core.errors import StorageError


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise
    except (OSError, ValueError) as e:
        raise StorageError(f"Не вдалося прочитати {path}: {e}")


def write_json(path, data):
    """Пише через тимчасовий файл, щоб збій посеред запису не зіпсував старий файл."""
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(path)
    except OSError as e:
        raise StorageError(f"Не вдалося записати {path}: {e.strerror or e}")
