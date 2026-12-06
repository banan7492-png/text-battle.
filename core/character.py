from dataclasses import replace

from .damage import physical_damage, magic_damage
from .models import Effect, PHYSICAL, MAGIC, HEAL


class Character:
    """Персонаж, який бере участь у грі (профіль + поточний стан)."""

    def __init__(self, profile, team):
        self.profile = profile
        self.team = team
        self.health = profile.health
        self.effects = []

    # ---- характеристики з урахуванням предметів і ефектів ----

    @property
    def name(self):
        return self.profile.name

    @property
    def max_health(self):
        return self.profile.health

    @property
    def is_alive(self):
        return self.health > 0

    @property
    def item_damage(self):
        return sum(i.damage for i in self.profile.items)

    @property
    def damage(self):
        return self.profile.damage + self.item_damage

    @property
    def armor(self):
        return self.profile.armor + sum(i.armor for i in self.profile.items)

    @property
    def resist(self):
        return self.profile.resist

    @property
    def bonus(self):
        # bonus = сума (предмети + навички + бафи)
        return (sum(i.bonus for i in self.profile.items)
                + self.profile.skill_bonus
                + sum(e.bonus for e in self.effects))

    @property
    def debuff(self):
        return sum(e.debuff for e in self.effects)

    @property
    def multiplier(self):
        return max(0, 1 + self.bonus - self.debuff)

    # ---- дії ----

    def take_damage(self, amount):
        amount = round(amount)
        self.health -= amount
        self.check_status()
        return amount

    def restore(self, amount):
        before = self.health
        self.health = min(self.max_health, self.health + round(amount))
        return self.health - before

    def attack(self, target):
        """Базова фізична атака. Повертає завдану шкоду."""
        dmg = physical_damage(self.damage * self.multiplier, target.armor, target.resist)
        return target.take_damage(dmg)

    def heal(self, target, amount=None):
        """Лікування. Без вказаної кількості лікує 15 % від максимуму."""
        if amount is None:
            amount = self.max_health * 0.15
        return target.restore(amount)

    def can_target(self, action_id, target):
        """Перевіряє, чи можна цю дію застосувати до цілі."""
        if not target.is_alive:
            return False
        if action_id == 0:
            return target.team != self.team
        kind = self.profile.abilities[action_id - 1].kind
        if kind == HEAL:
            return target.team == self.team
        return target.team != self.team

    def action(self, action_id, target):
        """Виконує дію: 0 - звичайна атака, 1..N - здібності за порядком."""
        if action_id < 0 or action_id > len(self.profile.abilities):
            raise ValueError(f"У {self.name} немає дії {action_id}")
        if not self.can_target(action_id, target):
            raise ValueError(f"{self.name} не може так діяти на {target.name}")

        if action_id == 0:
            dealt = self.attack(target)
            return f"{self.name} б'є {target.name}: {dealt} шкоди"

        ability = self.profile.abilities[action_id - 1]
        if ability.kind == PHYSICAL:
            dmg = physical_damage((self.damage + ability.power) * self.multiplier,
                                  target.armor, target.resist)
            text = f"{self.name} застосовує «{ability.name}» на {target.name}: {target.take_damage(dmg)} шкоди"
        elif ability.kind == MAGIC:
            dmg = magic_damage(ability.power, target.resist, ability.res_pen,
                               self.item_damage, self.bonus, self.debuff)
            text = f"{self.name} кастує «{ability.name}» на {target.name}: {target.take_damage(dmg)} магічної шкоди"
        else:
            healed = target.restore(ability.power * self.multiplier)
            text = f"{self.name} лікує {target.name} («{ability.name}»): +{healed} HP"

        if ability.effect is not None and target.is_alive:
            receiver = self if ability.on_self else target
            receiver.add_effect(ability.effect)
            text += f" [{receiver.name}: {ability.effect.name}]"
        if not target.is_alive:
            text += f" — {target.name} загинув"
        return text

    def add_effect(self, effect):
        # копіюємо, щоб лічильник кроків не зачіпав сам опис здібності
        self.effects.append(replace(effect))

    def tick_effects(self):
        """Викликається на початку кроку: ефекти слабшають і зникають."""
        for e in self.effects:
            e.turns -= 1
        self.effects = [e for e in self.effects if e.turns > 0]

    def check_status(self):
        """Підтримує стан у допустимих межах. Повертає True, якщо живий."""
        if self.health < 0:
            self.health = 0
        if self.health > self.max_health:
            self.health = self.max_health
        if self.health == 0:
            self.effects.clear()
        return self.is_alive

    # ---- збереження ----

    def to_dict(self):
        return {
            "team": self.team,
            "health": self.health,
            "effects": [vars(e).copy() for e in self.effects],
            "profile": self.profile.to_dict(),
        }

    @classmethod
    def from_dict(cls, data):
        from .profile import CharacterProfile
        ch = cls(CharacterProfile.from_dict(data["profile"]), data["team"])
        ch.health = data["health"]
        ch.effects = [Effect(**e) for e in data["effects"]]
        return ch
