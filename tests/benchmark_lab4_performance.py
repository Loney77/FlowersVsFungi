"""Лабораторная №4. Замер update + draw при фиксированной нагрузке.

Запуск из корня проекта: python tests/benchmark_lab4_performance.py
"""

import hashlib
import math
import os
from pathlib import Path
import platform
import random
import statistics
import sys
from datetime import datetime, timedelta, timezone
from time import perf_counter
from unittest.mock import patch

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

import pygame
import main

WARMUP_FRAMES = 30
MEASURED_FRAMES = 200
FRAME_BUDGET_MS = 1000 / main.FPS
SCENARIOS = [(0, 0, 0), (5, 5, 5), (15, 20, 20), (45, 50, 50), (45, 200, 200)]


def prepare_scene(game, plants, mushrooms, projectiles):
    game.reset_game()
    game.sun = plants * 50
    for index in range(plants):
        row = index % main.GRID_ROWS
        col = index // main.GRID_ROWS
        pos = (main.GRID_OFFSET_X + col * main.CELL_SIZE,
               main.GRID_OFFSET_Y + row * main.CELL_SIZE)
        if not game.try_plant_flower(pos):
            raise RuntimeError("Не удалось подготовить посадку розы")

    for index in range(mushrooms):
        mushroom = main.Mushroom(index % main.GRID_ROWS, speed=0.8)
        mushroom.x = 620 + (index // main.GRID_ROWS % 3) * 50
        game.mushroom_group.add(mushroom)

    for index in range(projectiles):
        row = index % main.GRID_ROWS
        x = 110 + (index // main.GRID_ROWS % 20) * 25
        y = main.GRID_OFFSET_Y + row * main.CELL_SIZE + 30
        game.projectiles.append(main.Projectile(x, y, row, damage=25))
    return game.create_snapshot()


def measure_scene(game, snapshot):
    samples = []
    for frame in range(WARMUP_FRAMES + MEASURED_FRAMES):
        game.restore_snapshot(snapshot)
        pygame.event.pump()
        start = perf_counter()
        game.update()
        game.draw()
        elapsed_ms = (perf_counter() - start) * 1000
        if game.game_over:
            raise RuntimeError("Игра завершилась, замер активной сцены недействителен")
        if frame >= WARMUP_FRAMES:
            samples.append(elapsed_ms)
    ordered = sorted(samples)
    return (
        statistics.mean(samples),
        ordered[math.ceil(0.95 * len(ordered)) - 1],
        max(samples),
        sum(value > FRAME_BUDGET_MS for value in samples),
    )


def run_benchmark():
    random.seed(16)
    timestamp = datetime.now(timezone(timedelta(hours=3))).isoformat(timespec="seconds")
    lines = [
        "Лабораторная работа №4. Вариант 16. Производительность",
        f"Время запуска {timestamp}",
        f"ОС {platform.platform()}",
        f"Процессор {platform.processor()}, логических CPU {os.cpu_count()}",
        f"Python {platform.python_version()}, Pygame {pygame.version.ver}, SDL {pygame.get_sdl_version()}",
        f"Интерпретатор {sys.executable}",
        f"Проект {PROJECT_DIR}",
        f"SHA256 main.py {hashlib.sha256((PROJECT_DIR / 'main.py').read_bytes()).hexdigest()}",
        "Команда python tests/benchmark_lab4_performance.py",
        "Окно 800x600, SDL_VIDEODRIVER=dummy, SDL_AUDIODRIVER=dummy, seed=16",
        f"Прогрев {WARMUP_FRAMES} кадров, измерение {MEASURED_FRAMES} кадров на сцену",
        "Замер Game.update() + Game.draw(), perf_counter, время игры зафиксировано на 1000 с",
        "Снимок восстанавливается перед каждым кадром вне замера; clock.tick не вызывается",
        "Количество объектов указано до update; розы выпускают дополнительные снаряды",
        f"Критерий эксперимента P95 <= {FRAME_BUDGET_MS:.3f} мс ({main.FPS} кадров/с)",
        "",
        "Розы/Грибы/Снаряды | Среднее, мс | P95, мс | Максимум, мс | Кадры сверх бюджета | Критерий",
    ]
    try:
        with patch("main.time.time", return_value=1000.0):
            game = main.Game()
            for plants, mushrooms, projectiles in SCENARIOS:
                snapshot = prepare_scene(game, plants, mushrooms, projectiles)
                mean, p95, maximum, overruns = measure_scene(game, snapshot)
                status = "PASS" if p95 <= FRAME_BUDGET_MS else "FAIL"
                lines.append(
                    f"{plants}/{mushrooms}/{projectiles} | {mean:.3f} | {p95:.3f} | "
                    f"{maximum:.3f} | {overruns}/{MEASURED_FRAMES} | {status}"
                )
    finally:
        pygame.quit()
    lines.extend(["", "Замеры характеризуют выполнение кода с SDL dummy на указанной машине.",
                  "Показ реального окна и задержки устройств ввода требуют отдельного измерения."])
    protocol = "\n".join(lines) + "\n"
    (PROJECT_DIR / "tests/lab4-protocol.txt").write_text(protocol, encoding="utf-8")
    print(protocol)


if __name__ == "__main__":
    run_benchmark()
