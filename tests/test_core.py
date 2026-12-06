import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import Game, GameConfig
from core.character import Character
from core.damage import physical_damage, magic_damage
from core.profile import CharacterProfile
from data import load_config

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "characters.json")


class DamageTest(unittest.TestCase):
    def test_armor_blocks_everything(self):
        self.assertEqual(physical_damage(10, 15, 0.5), 0)

    def test_physical_with_resist(self):
        self.assertEqual(physical_damage(30, 10, 0.25), 15)

    def test_magic_ignores_armor_and_uses_resist(self):
        self.assertEqual(magic_damage(40, 0.5, 0, 0, 0, 0), 20)

    def test_magic_resist_penetration_and_bonus(self):
        # 40 * (1 - 0.5 + 0.1) = 24, +6 плоского = 30, множник 1 + 0.2 - 0.1 = 1.1
        self.assertAlmostEqual(magic_damage(40, 0.5, 0.1, 6, 0.2, 0.1), 33)


class TurnOrderTest(unittest.TestCase):
    def test_speed_order(self):
        config = GameConfig(
            heroes=[CharacterProfile("A", 50, 5, speed=100),
                    CharacterProfile("B", 50, 5, speed=200)],
            enemies=[CharacterProfile("C", 50, 5, speed=150)])
        game = Game(seed=1)
        game.start_game(config)
        names = [c.name for c in game.turn.queue]
        # B ходить першим, потім C і A, а B ще раз всередині кроку... перевіряємо склад
        self.assertEqual(names, ["B", "C", "A", "B"])


class GameTest(unittest.TestCase):
    def setUp(self):
        self.config = load_config(DATA)

    def test_full_game_finishes(self):
        game = Game(seed=7)
        game.start_game(self.config)
        for _ in range(1000):
            if game.winner:
                break
            game.auto_action()
        self.assertIsNotNone(game.winner)
        self.assertTrue(any("Крок" in line for line in game.history))

    def test_dead_cannot_be_target(self):
        game = Game(seed=1)
        game.start_game(self.config)
        actor = game.current_actor
        enemy = game.team("enemies")[0] if actor.team == "heroes" else game.team("heroes")[0]
        enemy.take_damage(10 ** 6)
        with self.assertRaises(ValueError):
            actor.action(0, enemy)

    def test_effects_expire(self):
        c = Character(CharacterProfile("X", 10, 1), "heroes")
        from core.models import Effect
        c.add_effect(Effect("Бафф", bonus=0.5, turns=2))
        c.tick_effects()
        self.assertEqual(len(c.effects), 1)
        c.tick_effects()
        self.assertEqual(len(c.effects), 0)


if __name__ == "__main__":
    unittest.main()
