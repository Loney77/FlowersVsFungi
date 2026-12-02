"""Лабораторная №6. Проверки десктоп-приложения в Windows."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import pygame
import main


@unittest.skipUnless(sys.platform == "win32", "Проверки рассчитаны на Windows")
class DesktopTests(unittest.TestCase):
    def setUp(self):
        environment_patch = patch.dict(os.environ, {
            "SDL_VIDEODRIVER": "windows", "SDL_AUDIODRIVER": "dummy",
        })
        environment_patch.start()
        self.addCleanup(environment_patch.stop)
        self.addCleanup(pygame.quit)
        self.game = main.Game()

    def run_events(self, *events):
        for event in events:
            pygame.event.post(event)
        pygame.time.set_timer(pygame.QUIT, 120, loops=1)
        main.GameFacade(self.game).run()

    def test_window_and_resources(self):
        self.assertEqual(pygame.display.get_driver(), "windows")
        self.assertEqual(self.game.screen.get_size(), (800, 600))
        self.assertEqual(pygame.display.get_caption()[0], "Цветы против Грибов")
        for kind, col in [("rose", 0), ("sunflower", 1), ("empowered_rose", 2)]:
            self.game.sun = 100
            self.game.selected_flower = kind
            self.assertTrue(self.game.try_plant_flower((50 + col * 60, 80)))
            self.assertIsInstance(self.game.grid[0][col].texture, pygame.Surface)
        self.game.draw()
        self.assertIsNotNone(pygame.display.get_surface())

    def test_keyboard_and_mouse_in_game_loop(self):
        self.run_events(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_3),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(50, 80)),
        )
        self.assertIsInstance(self.game.grid[0][0], main.EmpoweredFlowerDecorator)
        self.assertEqual(self.game.sun, 25)

    def test_snapshot_hotkeys(self):
        self.run_events(
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(50, 80)),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F5),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_2),
            pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(110, 80)),
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F9),
        )
        self.assertIsInstance(self.game.grid[0][0], main.RoseShooter)
        self.assertIsNone(self.game.grid[0][1])
        self.assertEqual(self.game.sun, 50)
        self.assertEqual(self.game.selected_flower, "rose")
        self.assertEqual(self.game.snapshot_message, "Снимок восстановлен")

    def test_restart_hotkey(self):
        self.game.try_plant_flower((50, 80))
        self.game.score = 30
        self.game.game_over = True
        self.game.draw()
        self.run_events(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r))
        self.assertFalse(self.game.game_over)
        self.assertEqual((self.game.sun, self.game.score), (100, 0))
        self.assertEqual(list(self.game.entities), [])
        self.assertTrue(all(cell is None for row in self.game.grid for cell in row))

    def test_launch_from_another_directory(self):
        code = """
import sys
sys.path.insert(0, sys.argv[1])
import pygame
import main
game = main.Game()
game.try_plant_flower((50, 80))
game.draw()
assert pygame.display.get_driver() == 'windows'
assert isinstance(game.grid[0][0].texture, pygame.Surface)
pygame.event.post(pygame.event.Event(pygame.QUIT))
main.GameFacade(game).run()
assert not pygame.get_init()
print('DESKTOP_OK')
"""
        with TemporaryDirectory() as directory:
            result = subprocess.run(
                [sys.executable, "-c", code, str(PROJECT_DIR)],
                cwd=directory, capture_output=True, text=True, encoding="utf-8", timeout=15,
            )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("DESKTOP_OK", result.stdout)

    def test_close_event_releases_pygame(self):
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        main.GameFacade(self.game).run()
        self.assertFalse(pygame.get_init())
        self.assertFalse(pygame.display.get_init())


if __name__ == "__main__":
    unittest.main(verbosity=2)
