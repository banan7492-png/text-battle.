from dataclasses import dataclass, field
from typing import List

from .profile import CharacterProfile


@dataclass
class GameConfig:
    """Налаштування партії: які персонажі грають за кого."""
    heroes: List[CharacterProfile] = field(default_factory=list)
    enemies: List[CharacterProfile] = field(default_factory=list)

    def validate(self):
        if not self.heroes or not self.enemies:
            raise ValueError("Потрібен хоча б один герой і один ворог")
        names = [p.name for p in self.heroes + self.enemies]
        if len(names) != len(set(names)):
            raise ValueError("Імена персонажів мають бути унікальними")

    @classmethod
    def from_dict(cls, data):
        config = cls(
            heroes=[CharacterProfile.from_dict(p) for p in data.get("heroes", [])],
            enemies=[CharacterProfile.from_dict(p) for p in data.get("enemies", [])],
        )
        config.validate()
        return config
