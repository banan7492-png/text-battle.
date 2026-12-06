from dataclasses import dataclass, field, asdict
from typing import List

from .models import Item, Ability


@dataclass
class CharacterProfile:
    """Опис персонажа: те, що ми отримуємо із файлу (або з API)."""
    name: str
    health: float
    damage: float
    armor: float = 0
    resist: float = 0.0       # від 0 до 1, частка шкоди, що ігнорується
    speed: float = 100
    skill_bonus: float = 0.0  # пасивний відсотковий бонус від талантів
    items: List[Item] = field(default_factory=list)
    abilities: List[Ability] = field(default_factory=list)

    def __post_init__(self):
        if self.health <= 0:
            raise ValueError(f"{self.name}: здоров'я має бути більше нуля")
        if not 0 <= self.resist <= 1:
            raise ValueError(f"{self.name}: resist має бути від 0 до 1")
        if self.speed <= 0:
            raise ValueError(f"{self.name}: швидкість має бути більше нуля")

    def add_item(self, item):
        self.items.append(item)

    def add_ability(self, ability):
        self.abilities.append(ability)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        items = [Item(**i) for i in data.pop("items", [])]
        abilities = [Ability.from_dict(a) for a in data.pop("abilities", [])]
        return cls(items=items, abilities=abilities, **data)
