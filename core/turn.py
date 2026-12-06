class Turn:
    """Один крок бою: черга дій персонажів і журнал подій."""

    def __init__(self, number):
        self.number = number
        self.queue = []      # список персонажів у порядку ходу
        self.position = 0    # індекс наступної дії в черзі
        self.log = []        # текстова історія кроку

    def begin_turn(self, characters):
        """Знімає ефекти, що закінчились, і будує чергу дій за швидкістю."""
        alive = [c for c in characters if c.is_alive]
        for c in alive:
            c.tick_effects()

        slots = []
        for c in alive:
            # швидкість 100 - одна дія, 200 - дві, і т. д.
            count = max(1, int(c.profile.speed // 100))
            for n in range(count):
                # час дії всередині кроку; при рівному часі швидший ходить раніше
                slots.append((n / count, -c.profile.speed, c))
        slots.sort(key=lambda s: (s[0], s[1]))

        self.queue = [s[2] for s in slots]
        self.position = 0
        self.log.append(f"--- Крок {self.number} ---")

    def current(self):
        """Хто діє зараз. Мертвих пропускаємо. None - крок закінчився."""
        while self.position < len(self.queue) and not self.queue[self.position].is_alive:
            self.position += 1
        if self.position >= len(self.queue):
            return None
        return self.queue[self.position]

    @property
    def is_finished(self):
        return self.current() is None

    def act(self, action_id, actor, target):
        if actor is not self.current():
            raise ValueError(f"Зараз не хід {actor.name}")
        text = actor.action(action_id, target)
        self.log.append(text)
        self.position += 1
        return text

    # ---- збереження ----

    def to_dict(self):
        return {
            "number": self.number,
            "queue": [c.name for c in self.queue],
            "position": self.position,
            "log": list(self.log),
        }

    @classmethod
    def from_dict(cls, data, characters):
        by_name = {c.name: c for c in characters}
        turn = cls(data["number"])
        turn.queue = [by_name[n] for n in data["queue"]]
        turn.position = data["position"]
        turn.log = list(data["log"])
        return turn
