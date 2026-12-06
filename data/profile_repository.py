from pathlib import Path
from typing import List

from core.errors import StorageError
from core.profile import CharacterProfile
from core.repository import ProfileRepository
from .files import read_json, write_json


class JsonProfileRepository(ProfileRepository):
    """Персонажі користувача лежать в одному файлі - списком."""

    def __init__(self, path):
        self.path = Path(path)

    def load_all(self) -> List[CharacterProfile]:
        try:
            raw = read_json(self.path)
        except FileNotFoundError:
            return []
        try:
            return [CharacterProfile.from_dict(item) for item in raw]
        except (KeyError, TypeError, ValueError) as e:
            raise StorageError(f"Файл {self.path} має неправильний формат: {e}")

    def add(self, profile: CharacterProfile) -> None:
        profiles = self.load_all()
        if any(p.name.casefold() == profile.name.casefold() for p in profiles):
            raise StorageError(f"Персонаж «{profile.name}» уже є")
        profiles.append(profile)
        self._write(profiles)

    def delete(self, name: str) -> None:
        profiles = self.load_all()
        left = [p for p in profiles if p.name.casefold() != name.casefold()]
        if len(left) == len(profiles):
            raise StorageError(f"Персонажа «{name}» не знайдено")
        self._write(left)

    def _write(self, profiles):
        write_json(self.path, [p.to_dict() for p in profiles])
