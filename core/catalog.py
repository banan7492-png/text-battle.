"""Каталог персонажів: розбір відповіді API у наш формат і перетворення в ігрового героя."""
from dataclasses import dataclass, asdict

from .models import Ability, MAGIC
from .profile import CharacterProfile

UNKNOWN = "-"


@dataclass
class CatalogEntry:
    """Один персонаж із каталогу (те, що показуємо в списку й на картці)."""
    id: str
    name: str
    title: str = UNKNOWN
    vision: str = UNKNOWN     # стихія
    weapon: str = UNKNOWN
    nation: str = UNKNOWN
    rarity: int = 4
    description: str = ""
    image_url: str = ""       # посилання на портрет

    def short_info(self):
        return f"{self.vision} · {self.weapon} · {self.rarity}★"

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


def _text(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else UNKNOWN


def parse_character(char_id, data, image_url=""):
    """
    Розбирає JSON одного персонажа (відповідь /characters/<id>).
    Зайві поля ігноруються, відсутні замінюються на «-».
    Кидає ValueError, якщо відповідь узагалі не схожа на персонажа.
    """
    if isinstance(data, list):  # у мандрівника API віддає список варіантів
        data = data[0] if data else None
    if not isinstance(data, dict):
        raise ValueError(f"{char_id}: очікували об'єкт, прийшло {type(data).__name__}")

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{char_id}: у відповіді немає імені")

    rarity = data.get("rarity")
    if not isinstance(rarity, int) or isinstance(rarity, bool) or not 1 <= rarity <= 5:
        rarity = 4

    return CatalogEntry(
        id=char_id,
        name=name.strip(),
        title=_text(data, "title"),
        vision=_text(data, "vision"),
        weapon=_text(data, "weapon"),
        nation=_text(data, "nation"),
        rarity=rarity,
        description=(data.get("description") or "").strip(),
        image_url=image_url,
    )


# Характеристики героя з каталогу рахуємо з рідкості та зброї.
# Швидкість: легка зброя б'є частіше. Броня: важка зброя міцніша. Resist: у магів вищий.
WEAPON_STATS = {
    #            speed, armor, resist
    "Bow":       (150, 0, 0.05),
    "Catalyst":  (120, 0, 0.25),
    "Sword":     (110, 2, 0.10),
    "Polearm":   (100, 4, 0.10),
    "Claymore":  (90, 6, 0.10),
}
DEFAULT_WEAPON_STATS = (100, 2, 0.10)


def profile_from_entry(entry):
    """Робить із персонажа каталогу ігрового героя. Результат залежить тільки від полів entry."""
    speed, armor, resist = WEAPON_STATS.get(entry.weapon, DEFAULT_WEAPON_STATS)
    health = 40 + 16 * entry.rarity
    damage = 5 + 4 * entry.rarity

    profile = CharacterProfile(
        name=entry.name, health=health, damage=damage,
        armor=armor, resist=resist, speed=speed,
    )
    if entry.vision != UNKNOWN:
        profile.add_ability(Ability(
            name=f"Сила стихії ({entry.vision})", kind=MAGIC,
            power=round(damage * 1.5), res_pen=0.1))
    return profile
