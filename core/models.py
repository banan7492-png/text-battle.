from dataclasses import dataclass
from typing import Optional

# типи здібностей
PHYSICAL = "physical"
MAGIC = "magic"
HEAL = "heal"


@dataclass
class Effect:
    """Тимчасовий ефект: підсилення (buff) або ослаблення (debuff)."""
    name: str
    bonus: float = 0.0   # 0.2 означає +20 % до сили атаки
    debuff: float = 0.0  # 0.2 означає -20 % до сили атаки
    turns: int = 1       # скільки кроків ефект ще діє


@dataclass
class Item:
    """Предмет, який дає постійні бонуси."""
    name: str
    damage: float = 0    # плоский бонус до шкоди
    armor: float = 0     # плоский бонус до броні
    bonus: float = 0.0   # відсотковий бонус до атаки


@dataclass
class Ability:
    """Здібність персонажа (фізична, магічна або лікування)."""
    name: str
    kind: str = PHYSICAL
    power: float = 0
    res_pen: float = 0.0              # пробивання резисту (тільки для магії)
    effect: Optional[Effect] = None   # ефект, який накладається разом зі здібністю
    on_self: bool = False             # True - ефект іде на того, хто б'є (бафф)

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        eff = data.pop("effect", None)
        return cls(effect=Effect(**eff) if eff else None, **data)
