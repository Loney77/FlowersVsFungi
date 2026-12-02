"""Лабораторная №5. Изолированные проверки методов игровых классов."""

import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import main


class UnitTests(unittest.TestCase):
    def test_damage_changes_health_and_alive_flag(self):
        for damage, health, alive in [(99, 1, True), (100, 0, False), (101, -1, False)]:
            with self.subTest(damage=damage):
                entity = main.Entity(0, 0, 10, 10, main.GREEN, health=100)
                entity.take_damage(damage)
                self.assertEqual(entity.health, health)
                self.assertEqual(entity.is_alive, alive)

    def test_shoot_cooldown_boundary(self):
        flower = main.Flower(0, 0, shoot_cooldown=1.2)
        self.assertFalse(flower.can_shoot(1.199))
        self.assertTrue(flower.can_shoot(1.2))
        self.assertTrue(flower.can_shoot(1.201))

    def test_projectile_leaves_screen(self):
        projectile = main.Projectile(795, 90, 0, damage=25, speed=5)
        projectile.update()
        self.assertEqual(projectile.x, 800)
        self.assertTrue(projectile.is_alive)
        projectile.update()
        self.assertEqual(projectile.x, 805)
        self.assertFalse(projectile.is_alive)

    def test_texture_cache_reuses_matching_size(self):
        loader = Mock(spec=main.TextureLoader)
        small, large = object(), object()
        loader.load_texture.side_effect = [small, large]
        factory = main.TextureFlyweightFactory(loader)
        self.assertIs(factory.get_texture("rose.png", (50, 50)), small)
        self.assertIs(factory.get_texture("rose.png", (50, 50)), small)
        self.assertIs(factory.get_texture("rose.png", (60, 60)), large)
        self.assertEqual(loader.load_texture.call_args_list, [
            call("rose.png", (50, 50)), call("rose.png", (60, 60)),
        ])

    def test_sun_balance_checks_cost(self):
        game = SimpleNamespace(sun=49)
        handler = main.SunBalanceHandler(game, {"rose": 50})
        request = main.PlantingRequest((50, 80), "rose")
        self.assertFalse(handler.check(request))
        self.assertEqual(request.cost, 0)
        game.sun = 50
        self.assertTrue(handler.check(request))
        self.assertEqual(request.cost, 50)
        self.assertFalse(handler.check(main.PlantingRequest((50, 80), "unknown")))
        self.assertEqual(game.sun, 50)

    def test_statistics_notifies_only_on_changes(self):
        statistics = main.GameStatistics()
        observer = Mock(spec=main.StatisticsObserver)
        statistics.attach(observer)
        observer.update.assert_called_once_with(0, 100)
        observer.reset_mock()
        statistics.set_score(10)
        statistics.set_sun(75)
        statistics.set_score(10)
        statistics.set_sun(75)
        self.assertEqual(observer.update.call_args_list, [call(10, 100), call(10, 75)])
        statistics.detach(observer)
        statistics.set_score(20)
        self.assertEqual(observer.update.call_count, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
