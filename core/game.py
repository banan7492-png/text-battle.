import copy
import random

from .character import Character
from .models import HEAL
from .turn import Turn


class Game:
    """Головний клас: запускає гру, веде кроки й зберігає історію."""

    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.setup_game()

    def setup_game(self):
        """Очищає стан гри."""
        self.characters = []
        self.turn = None
        self.finished_turns = []

    def start_game(self, config):
        config.validate()
        self.setup_game()
        for profile in config.heroes:
            self.characters.append(Character(copy.deepcopy(profile), "heroes"))
        for profile in config.enemies:
            self.characters.append(Character(copy.deepcopy(profile), "enemies"))
        self._begin_next_turn()

    def _begin_next_turn(self):
        number = len(self.finished_turns) + 1
        self.turn = Turn(number)
        self.turn.begin_turn(self.characters)

    # ---- стан гри ----

    def team(self, name):
        return [c for c in self.characters if c.team == name]

    @property
    def winner(self):
        if not self.characters:
            return None
        heroes_alive = any(c.is_alive for c in self.team("heroes"))
        enemies_alive = any(c.is_alive for c in self.team("enemies"))
        if heroes_alive and not enemies_alive:
            return "heroes"
        if enemies_alive and not heroes_alive:
            return "enemies"
        return None

    @property
    def current_actor(self):
        if self.turn is None or self.winner:
            return None
        return self.turn.current()

    def find(self, name):
        for c in self.characters:
            if c.name == name:
                return c
        raise ValueError(f"Персонажа «{name}» не знайдено")

    @property
    def history(self):
        lines = []
        for t in self.finished_turns:
            lines.extend(t.log)
        if self.turn:
            lines.extend(self.turn.log)
        return lines

    # ---- дії ----

    def do_action(self, action_id, target_name):
        """Виконує дію поточного персонажа. Повертає текст події."""
        actor = self.current_actor
        if actor is None:
            raise ValueError("Гра закінчена")
        target = self.find(target_name)
        text = self.turn.act(action_id, actor, target)

        if self.winner:
            who = "Герої" if self.winner == "heroes" else "Вороги"
            self.turn.log.append(f"{who} перемогли!")
        elif self.turn.is_finished:
            self.finished_turns.append(self.turn)
            self._begin_next_turn()
        return text

    def auto_action(self):
        """Хід за комп'ютер: випадкова дія по відповідній цілі."""
        actor = self.current_actor
        if actor is None:
            raise ValueError("Гра закінчена")
        action_id = self.rng.randint(0, len(actor.profile.abilities))
        target = self._pick_target(actor, action_id)
        if target is None:  # немає кого лікувати - просто б'ємо
            action_id = 0
            target = self._pick_target(actor, 0)
        return self.do_action(action_id, target.name)

    def _pick_target(self, actor, action_id):
        candidates = [c for c in self.characters if actor.can_target(action_id, c)]
        if action_id > 0 and actor.profile.abilities[action_id - 1].kind == HEAL:
            candidates = [c for c in candidates if c.health < c.max_health]
            if not candidates:
                return None
            return min(candidates, key=lambda c: c.health / c.max_health)
        return self.rng.choice(candidates)

    # ---- збереження ----

    def to_dict(self):
        return {
            "characters": [c.to_dict() for c in self.characters],
            "finished_turns": [t.to_dict() for t in self.finished_turns],
            "turn": self.turn.to_dict() if self.turn else None,
        }

    @classmethod
    def from_dict(cls, data):
        game = cls()
        game.characters = [Character.from_dict(c) for c in data["characters"]]
        game.finished_turns = [Turn.from_dict(t, game.characters)
                               for t in data["finished_turns"]]
        if data["turn"]:
            game.turn = Turn.from_dict(data["turn"], game.characters)
        return game
