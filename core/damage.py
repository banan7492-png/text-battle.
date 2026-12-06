"""Формули шкоди. Усі вони описані в docs/DESIGN.md."""


def physical_damage(attack, armor, resist):
    """Фізична атака: спочатку віднімаємо броню, потім застосовуємо резист.

    dmg = max(0, attack - armor) * (1 - resist)
    """
    after_armor = attack - armor
    if after_armor <= 0:
        return 0  # броня повністю заблокувала удар
    return after_armor * (1 - resist)


def magic_damage(power, res_target, res_pen, bonus_flat, bonus, debuff):
    """Магічна атака: броню ігнорує, але працює резист цілі.

    base = power * max(0, 1 - res_target + res_pen) + bonus_flat
    dmg  = base * max(0, 1 + bonus - debuff)
    """
    base = power * max(0, 1 - res_target + res_pen) + bonus_flat
    return base * max(0, 1 + bonus - debuff)
