"""Те, що ядро вимагає від шару постійності. Реалізації лежать у data/."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from .catalog import CatalogEntry
from .game import Game
from .profile import CharacterProfile


@dataclass
class SaveInfo:
    """Короткий опис сейву для списку (щоб не відновлювати всю гру)."""
    name: str
    saved_at: str   # час у форматі ISO, його можна порівнювати як рядок
    turn: int       # номер кроку, на якому зберіглися


class SaveRepository(ABC):
    @abstractmethod
    def save(self, name: str, game: Game) -> SaveInfo:
        ...

    @abstractmethod
    def load(self, name: str) -> Game:
        ...

    @abstractmethod
    def list(self) -> List[SaveInfo]:
        """Всі сейви, найновіший першим."""

    @abstractmethod
    def delete(self, name: str) -> None:
        ...

    def last(self) -> Optional[SaveInfo]:
        saves = self.list()
        return saves[0] if saves else None


class ProfileRepository(ABC):
    """Персонажі, яких створив користувач."""

    @abstractmethod
    def load_all(self) -> List[CharacterProfile]:
        ...

    @abstractmethod
    def add(self, profile: CharacterProfile) -> None:
        ...

    @abstractmethod
    def delete(self, name: str) -> None:
        ...


class CatalogRepository(ABC):
    """Каталог персонажів із сервера й локальний кеш (дані та портрети)."""

    @abstractmethod
    def entries(self) -> List[CatalogEntry]:
        """Що є в кеші. Без мережі, тому швидко; порожній список, якщо кеш ще не заповнювали."""

    @abstractmethod
    def refresh(self, progress: Optional[Callable[[int, int], None]] = None) -> List[CatalogEntry]:
        """Завантажує список із сервера й оновлює кеш. progress(зроблено, всього)."""

    @abstractmethod
    def cached_portrait(self, entry: CatalogEntry) -> Optional[Path]:
        """Файл портрета, якщо він уже на диску, інакше None. Мережі не торкається."""

    @abstractmethod
    def fetch_portrait(self, entry: CatalogEntry) -> Path:
        """Файл портрета: з кешу або, якщо його немає, завантажений із сервера."""
