import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from core.errors import StorageError
from core.game import Game
from core.repository import SaveInfo, SaveRepository
from .files import read_json, write_json

FORMAT_VERSION = 1
NAME_PATTERN = re.compile(r"^[\w\-]{1,40}$")


def clean_name(name: str) -> str:
    """Назва сейву стає назвою файлу, тому пускаємо тільки літери, цифри, - і _."""
    name = name.strip().replace(" ", "_")
    if not NAME_PATTERN.match(name):
        raise StorageError("Назва сейву: до 40 символів, літери, цифри, - і _")
    return name


class JsonSaveRepository(SaveRepository):
    """Кожен сейв - окремий файл saves/<назва>.json."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def _path(self, name):
        return self.folder / f"{clean_name(name)}.json"

    def save(self, name: str, game: Game) -> SaveInfo:
        name = clean_name(name)
        info = SaveInfo(
            name=name,
            saved_at=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            turn=game.turn.number if game.turn else 0,
        )
        write_json(self._path(name), {
            "version": FORMAT_VERSION,
            "saved_at": info.saved_at,
            "turn": info.turn,
            "game": game.to_dict(),
        })
        return info

    def load(self, name: str) -> Game:
        path = self._path(name)
        try:
            data = read_json(path)
        except FileNotFoundError:
            raise StorageError(f"Сейв «{name}» не знайдено")

        if not isinstance(data, dict) or data.get("version") != FORMAT_VERSION:
            raise StorageError(f"Сейв «{name}» має невідомий формат")
        try:
            return Game.from_dict(data["game"])
        except (KeyError, TypeError, ValueError, IndexError) as e:
            raise StorageError(f"Сейв «{name}» пошкоджено: {e!r}")

    def list(self) -> List[SaveInfo]:
        if not self.folder.exists():
            return []
        found = []
        for path in self.folder.glob("*.json"):
            try:
                data = read_json(path)
                found.append(SaveInfo(path.stem, data["saved_at"], data["turn"]))
            except (StorageError, FileNotFoundError, KeyError, TypeError):
                continue  # пошкоджений файл не повинен ламати весь список
        found.sort(key=lambda s: s.saved_at, reverse=True)
        return found

    def delete(self, name: str) -> None:
        try:
            self._path(name).unlink()
        except FileNotFoundError:
            raise StorageError(f"Сейв «{name}» не знайдено")
        except OSError as e:
            raise StorageError(f"Не вдалося видалити сейв: {e.strerror or e}")
