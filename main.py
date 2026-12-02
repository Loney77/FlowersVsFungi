import pygame
import random
import time
import copy
import sqlite3
import logging
from contextlib import closing
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Thread
from uuid import uuid4
from typing import NamedTuple

# Константы
WIDTH, HEIGHT = 800, 600
FPS = 60
GRID_ROWS, GRID_COLS = 5, 9
CELL_SIZE = 60
GRID_OFFSET_X, GRID_OFFSET_Y = 50, 80

# Цвета
BCKGRND = (10, 70, 10)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
GREEN = (34, 150, 34)
BROWN = (139, 69, 19)
RED = (220, 20, 60)
YELLOW = (255, 215, 0)

GRAY = (169, 169, 169)

PROJECT_DIR = Path(__file__).resolve().parent
TEXTURES_DIR = PROJECT_DIR / "textures"
UI_FONT_PATH = PROJECT_DIR / "fonts" / "DejaVuSans.ttf"
RESULTS_DB_PATH = PROJECT_DIR / "game-results.sqlite3"


class TextureLoader:
    """Целевой интерфейс загрузки текстур для игровых объектов."""
    def load_texture(self, filename, size):
        raise NotImplementedError


class PygameTextureAdapter(TextureLoader):
    """Адаптирует API загрузки и масштабирования изображений Pygame."""
    def __init__(self, assets_dir):
        self.assets_dir = assets_dir

    def load_texture(self, filename, size):
        image = pygame.image.load(self.assets_dir / filename).convert_alpha()
        return pygame.transform.scale(image, size)


TEXTURE_LOADER = PygameTextureAdapter(TEXTURES_DIR)


class TextureFlyweightFactory:
    """Кэширует общие текстуры и переиспользует их между сущностями."""
    def __init__(self, loader):
        self.loader = loader
        self._textures = {}

    def get_texture(self, filename, size):
        key = (filename, tuple(size))
        if key not in self._textures:
            self._textures[key] = self.loader.load_texture(filename, size)
        return self._textures[key]


TEXTURE_FLYWEIGHTS = TextureFlyweightFactory(TEXTURE_LOADER)


class Renderer:
    """Реализация отрисовки, отделённая от игровых сущностей."""
    def draw_entity(self, screen, entity):
        raise NotImplementedError


class PygameRenderer(Renderer):
    """Рисует игровые сущности средствами Pygame."""
    def draw_entity(self, screen, entity):
        if entity.texture is not None:
            screen.blit(entity.texture, entity.get_rect())
        else:
            pygame.draw.rect(screen, entity.color, entity.get_rect())
            pygame.draw.rect(screen, BLACK, entity.get_rect(), 2)


# БАЗОВЫЕ СУЩНОСТИ

class EntityComponent:
    """Общий интерфейс для одиночных сущностей и групп сущностей."""
    def draw(self, screen):
        raise NotImplementedError


class Entity(EntityComponent):
    """Базовый класс для всех объектов в игре."""
    def __init__(self, x, y, width, height, color, health=100, renderer=None):
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.color = color
        self.health = health
        self.is_alive = True
        self.texture = None
        self.renderer = renderer or PygameRenderer()

    def get_rect(self):
        return pygame.Rect(self.x, self.y, self.width, self.height)

    def take_damage(self, amount):
        self.health -= amount
        if self.health <= 0:
            self.is_alive = False

    def update(self):
        pass # Переопределяется в наследниках

    def draw(self, screen):
        self.renderer.draw_entity(screen, self)


class EntityIterator:
    """Обходит дерево групп в глубину и возвращает отдельные сущности."""
    def __init__(self, group):
        self._stack = [iter(group.children)]

    def __iter__(self):
        return self

    def __next__(self):
        while self._stack:
            try:
                child = next(self._stack[-1])
            except StopIteration:
                self._stack.pop()
                continue

            if isinstance(child, EntityGroup):
                self._stack.append(iter(child.children))
            else:
                return child
        raise StopIteration


class EntityGroup(EntityComponent):
    """Компоновщик: объединяет сущности и другие группы в одно дерево."""
    def __init__(self):
        self.children = []

    def add(self, component):
        self.children.append(component)

    def __iter__(self):
        return EntityIterator(self)

    def draw(self, screen):
        for child in self.children:
            child.draw(screen)

    def remove_dead(self):
        remaining = []
        for child in self.children:
            if isinstance(child, EntityGroup):
                child.remove_dead()
                remaining.append(child)
            elif child.is_alive:
                remaining.append(child)
        self.children = remaining



# ЦВЕТЫ (Защитники)

class Flower(Entity):
    """Базовый класс для цветов."""
    def __init__(self, row, col, damage=20, shoot_cooldown=1.5, renderer=None):
        x = GRID_OFFSET_X + col * CELL_SIZE + 5
        y = GRID_OFFSET_Y + row * CELL_SIZE + 5
        super().__init__(x, y, CELL_SIZE - 10, CELL_SIZE - 10, GREEN, health=150, renderer=renderer)
        self.row = row
        self.col = col
        self.damage = damage
        self.shoot_cooldown = shoot_cooldown
        self.last_shot_time = 0

    def can_shoot(self, current_time):
        return current_time - self.last_shot_time >= self.shoot_cooldown

    def update(self, current_time, mediator):
        """Шаблонный метод для одного действия растения."""
        if self._action_ready(current_time) and self._perform_action(mediator):
            self._record_action_time(current_time)

    def _action_ready(self, current_time):
        return self.damage > 0 and self.can_shoot(current_time)

    def _perform_action(self, mediator):
        return mediator.try_shoot(self)

    def _record_action_time(self, current_time):
        self.last_shot_time = current_time


class RoseShooter(Flower):
    """Базовый атакующий цветок."""
    def __init__(self, row, col, renderer=None):
        super().__init__(row, col, damage=25, shoot_cooldown=1.2, renderer=renderer)
        self.color = (255, 105, 180) # Розовый
        self.texture = TEXTURE_FLYWEIGHTS.get_texture("rose.png", (self.width, self.height))


class SunFlower(Flower):
    """Цветок для генерации ресурсов (очков/солнца)."""
    def __init__(self, row, col, renderer=None):
        super().__init__(row, col, damage=0, shoot_cooldown=5.0, renderer=renderer)
        self.color = YELLOW
        self.resource_gen_time = 0
        self.texture = TEXTURE_FLYWEIGHTS.get_texture("sunflower.png", (self.width, self.height))

    def _action_ready(self, current_time):
        return current_time - self.resource_gen_time >= 6.0

    def _perform_action(self, mediator):
        mediator.produce_sun()
        return True

    def _record_action_time(self, current_time):
        self.resource_gen_time = current_time

    def draw(self, screen):
        super().draw(screen)
        elapsed = time.time() - self.resource_gen_time
        if 0 <= elapsed < 0.6:
            center = self.get_rect().midtop
            pygame.draw.circle(screen, YELLOW, center, 6)



# ГРИБЫ (Атакующие)

class Mushroom(Entity):
    """Базовый класс для грибов."""
    def __init__(self, row, speed=1.0, health=100, renderer=None):
        x = WIDTH
        y = GRID_OFFSET_Y + row * CELL_SIZE + 5
        super().__init__(x, y, CELL_SIZE - 10, CELL_SIZE - 10, BROWN, health, renderer=renderer)
        self.row = row
        self.speed = speed
        self.damage = 10
        self.is_eating = False
        self.texture = TEXTURE_FLYWEIGHTS.get_texture("shroom.png", (self.width, self.height))

    def update(self):
        self.x -= self.speed

    def clone(self, row):
        """Создаёт нового гриба на основе настроенного экземпляра-прототипа."""
        mushroom = copy.copy(self)
        mushroom.row = row
        mushroom.x = WIDTH
        mushroom.y = GRID_OFFSET_Y + row * CELL_SIZE + 5
        mushroom.health = self.health
        mushroom.is_alive = True
        mushroom.is_eating = False
        return mushroom

class BasicMushroom(Mushroom):
    def __init__(self, row):
        super().__init__(row, speed=0.8, health=100)

class FastMushroom(Mushroom):
    def __init__(self, row):
        super().__init__(row, speed=1.8, health=60)
        self.color = (100, 50, 20)


class MushroomBuilder:
    """Строитель, который пошагово настраивает характеристики гриба."""
    def __init__(self, row, renderer=None):
        self.row = row
        self.speed = 0.8
        self.health = 100
        self.color = BROWN
        self.renderer = renderer

    def fast(self):
        self.speed = 1.8
        self.health = 60
        self.color = (100, 50, 20)
        return self

    def build(self):
        mushroom = Mushroom(
            self.row,
            speed=self.speed,
            health=self.health,
            renderer=self.renderer,
        )
        mushroom.color = self.color
        return mushroom


class PlantFactory:
    """Абстрактная фабрика для создания семейства игровых растений."""
    def create_attacker(self, row, col):
        raise NotImplementedError

    def create_resource_generator(self, row, col):
        raise NotImplementedError


class GardenPlantFactory(PlantFactory):
    """Конкретная фабрика стандартных растений сада."""
    def __init__(self, renderer):
        self.renderer = renderer

    def create_attacker(self, row, col):
        return RoseShooter(row, col, renderer=self.renderer)

    def create_resource_generator(self, row, col):
        return SunFlower(row, col, renderer=self.renderer)


class PlantingService:
    """Общий интерфейс для выполнения посадки растения."""
    def place(self, pos, plant_type):
        raise NotImplementedError


class GardenPlantingService(PlantingService):
    """Создаёт растение и размещает его на игровом поле."""
    def __init__(self, game):
        self.game = game

    def place(self, pos, plant_type):
        mx, my = pos
        col = (mx - GRID_OFFSET_X) // CELL_SIZE
        row = (my - GRID_OFFSET_Y) // CELL_SIZE
        if plant_type == "rose":
            plant = self.game.plant_factory.create_attacker(row, col)
        elif plant_type == "sunflower":
            plant = self.game.plant_factory.create_resource_generator(row, col)
        elif plant_type == "empowered_rose":
            rose = self.game.plant_factory.create_attacker(row, col)
            plant = EmpoweredFlowerDecorator(rose)
        else:
            return False

        self.game.grid[row][col] = plant
        self.game.plant_group.add(plant)
        return True


class PlantingRequest:
    """Данные одной попытки посадки, передаваемые по цепочке проверок."""
    def __init__(self, pos, plant_type):
        self.pos = tuple(pos)
        self.plant_type = plant_type
        self.col = (self.pos[0] - GRID_OFFSET_X) // CELL_SIZE
        self.row = (self.pos[1] - GRID_OFFSET_Y) // CELL_SIZE
        self.cost = 0


class PlantingHandler:
    """Проверяет своё условие и передаёт допустимый запрос дальше."""
    def __init__(self, game):
        self.game = game
        self._next = None

    def set_next(self, handler):
        self._next = handler
        return handler

    def handle(self, request):
        if not self.check(request):
            return False
        if self._next is not None:
            return self._next.handle(request)
        return True

    def check(self, request):
        raise NotImplementedError


class GameStateHandler(PlantingHandler):
    def check(self, request):
        return not self.game.game_over


class BoundsHandler(PlantingHandler):
    def check(self, request):
        return (0 <= request.row < GRID_ROWS
                and 0 <= request.col < GRID_COLS)


class EmptyCellHandler(PlantingHandler):
    def check(self, request):
        return self.game.grid[request.row][request.col] is None


class SunBalanceHandler(PlantingHandler):
    def __init__(self, game, costs):
        super().__init__(game)
        self.costs = costs

    def check(self, request):
        cost = self.costs.get(request.plant_type)
        if cost is None or self.game.sun < cost:
            return False
        request.cost = cost
        return True


class PlantingProxy(PlantingService):
    """Контролирует доступ к посадке через цепочку игровых проверок."""
    COSTS = {"rose": 50, "sunflower": 25, "empowered_rose": 75}

    def __init__(self, game, service):
        self.game = game
        self.service = service
        self.validation_chain = GameStateHandler(game)
        self.validation_chain.set_next(BoundsHandler(game)).set_next(
            EmptyCellHandler(game)
        ).set_next(SunBalanceHandler(game, self.COSTS))

    def place(self, pos, plant_type):
        request = PlantingRequest(pos, plant_type)
        if not self.validation_chain.handle(request):
            return False
        if not self.service.place(request.pos, request.plant_type):
            return False
        self.game.sun -= request.cost
        return True


class Command:
    """Общий интерфейс игровых команд."""
    def execute(self):
        raise NotImplementedError


class PlantFlowerCommand(Command):
    """Хранит получателя и параметры одного запроса посадки."""
    def __init__(self, planting_service, pos, plant_type):
        self.planting_service = planting_service
        self.pos = tuple(pos)
        self.plant_type = plant_type

    def execute(self):
        return self.planting_service.place(self.pos, self.plant_type)


class CommandInvoker:
    """Запускает игровые действия через общий интерфейс команд."""
    def execute(self, command):
        return command.execute()


class FlowerDecorator(Flower):
    """Базовая обёртка, сохраняющая интерфейс цветка."""
    def __init__(self, flower):
        object.__setattr__(self, "_flower", flower)

    def __getattr__(self, name):
        return getattr(self._flower, name)

    def __setattr__(self, name, value):
        if name == "_flower":
            object.__setattr__(self, name, value)
        else:
            setattr(self._flower, name, value)

    def draw(self, screen):
        self._flower.draw(screen)


class EmpoweredFlowerDecorator(FlowerDecorator):
    """Увеличивает урон розы, не меняя класс исходного растения."""
    @property
    def damage(self):
        return self._flower.damage * 2

    def draw(self, screen):
        self._flower.draw(screen)
        rect = self._flower.get_rect()
        pygame.draw.rect(
            screen,
            (255, 215, 0),
            rect.inflate(8, 8),
            width=3,
            border_radius=9,
        )



# СНАРЯДЫ
class Projectile(Entity):
    def __init__(self, x, y, row, damage, speed=5, renderer=None):
        super().__init__(x, y, 15, 15, RED, health=1, renderer=renderer)
        self.row = row
        self.damage = damage
        self.speed = speed

    def update(self):
        self.x += self.speed
        if self.x > WIDTH:
            self.is_alive = False


class CombatMediator:
    """Интерфейс координации взаимодействий участников боя."""
    def update(self, current_time):
        raise NotImplementedError

    def try_shoot(self, flower):
        raise NotImplementedError

    def produce_sun(self):
        raise NotImplementedError


class GardenCombatMediator(CombatMediator):
    """Согласует стрельбу, генерацию солнца, поедание и попадания."""
    def __init__(self, game):
        self.game = game

    def try_shoot(self, flower):
        has_target = any(
            isinstance(entity, Mushroom) and entity.row == flower.row and entity.x > flower.x
            for entity in self.game.entities
        )
        if not has_target:
            return False
        self.game.projectiles.append(Projectile(
            flower.x + flower.width,
            flower.y + flower.height // 2,
            flower.row,
            flower.damage,
            renderer=self.game.renderer,
        ))
        return True

    def produce_sun(self):
        self.game.sun += 25

    def update(self, current_time):
        # Обновление сущностей
        for entity in self.game.entities:
            if isinstance(entity, Flower):
                entity.update(current_time, self)
            elif not isinstance(entity, Mushroom):
                entity.update()

            # Движение и поедание грибов
            if isinstance(entity, Mushroom):
                # Проверка столкновения с цветком
                current_col = int((entity.x - GRID_OFFSET_X) // CELL_SIZE)
                flower_in_cell = self.game.grid[entity.row][current_col] if 0 <= current_col < GRID_COLS else None
                if flower_in_cell and entity.get_rect().colliderect(flower_in_cell.get_rect()):
                    entity.is_eating = True
                    flower_in_cell.take_damage(0.5) # Гриб ест цветок
                    if not flower_in_cell.is_alive:
                        self.game.grid[entity.row][current_col] = None
                else:
                    entity.is_eating = False
                    entity.update()

                # Проверка проигрыша
                if entity.x < GRID_OFFSET_X:
                    self.game.set_state(GameOverState())

        # Обновление снарядов
        for proj in self.game.projectiles:
            proj.update()

        # Коллизии снарядов и грибов
        for proj in self.game.projectiles:
            if not proj.is_alive: continue
            for entity in self.game.entities:
                if isinstance(entity, Mushroom) and entity.row == proj.row:
                    if proj.get_rect().colliderect(entity.get_rect()):
                        entity.take_damage(proj.damage)
                        proj.is_alive = False
                        if not entity.is_alive:
                            self.game.score += 10
                        break


class GameSnapshot:
    """Хранит независимую копию игрового состояния в памяти."""
    def __init__(self, state):
        self.__state = self._copy_state(state)

    @staticmethod
    def _copy_entity(entity):
        if isinstance(entity, FlowerDecorator):
            return type(entity)(GameSnapshot._copy_entity(entity._flower))
        # Координаты и характеристики копируются, текстура и renderer общие.
        return copy.copy(entity)

    @classmethod
    def _copy_state(cls, state):
        result = dict(state)
        for key in ("plants", "mushrooms", "projectiles", "prototypes"):
            result[key] = [cls._copy_entity(e) for e in state[key]]
        return result

    def get_state(self):
        # Каждое восстановление получает новые экземпляры сущностей.
        return self._copy_state(self.__state)


class GameHistory:
    """Хранитель одного снимка; не разбирает его содержимое."""
    def __init__(self, game):
        self.game = game
        self._snapshot = None

    def save(self):
        self._snapshot = self.game.create_snapshot()

    def restore(self):
        if self._snapshot is None:
            return False
        self.game.restore_snapshot(self._snapshot)
        return True


class StatisticsObserver:
    """Интерфейс подписчика на изменения игровых показателей."""
    def update(self, score, sun):
        raise NotImplementedError


class GameStatistics:
    """Издатель: хранит показатели и уведомляет подписчиков об изменениях."""
    def __init__(self):
        self.score = 0
        self.sun = 100
        self._observers = []

    def attach(self, observer):
        if observer not in self._observers:
            self._observers.append(observer)
            observer.update(self.score, self.sun)

    def detach(self, observer):
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self):
        for observer in tuple(self._observers):
            observer.update(self.score, self.sun)

    def set_score(self, value):
        if self.score != value:
            self.score = value
            self.notify()

    def set_sun(self, value):
        if self.sun != value:
            self.sun = value
            self.notify()

    def reset(self, score=0, sun=100):
        self.score = score
        self.sun = sun
        self.notify()


class StatisticsPanel(StatisticsObserver):
    """Обновляет изображения надписей после уведомления издателя."""
    def __init__(self, font):
        self.font = font
        self.score_text = None
        self.sun_text = None

    def update(self, score, sun):
        self.score_text = self.font.render(f"Очки: {score}", True, BLACK)
        self.sun_text = self.font.render(f"Солнце: {sun}", True, BLACK)

    def draw(self, screen):
        screen.blit(self.score_text, (GRID_OFFSET_X + 14, 18))
        sun_x = GRID_OFFSET_X + 32 + self.score_text.get_width()
        screen.blit(self.sun_text, (sun_x, 18))


class SpawnStrategy:
    """Определяет, как меняется интервал появления грибов."""
    def next_interval(self, current_interval):
        raise NotImplementedError


class EasySpawnStrategy(SpawnStrategy):
    label = "Лёгкая"
    initial_interval = 5.0

    def next_interval(self, current_interval):
        return self.initial_interval


class GradualSpawnStrategy(SpawnStrategy):
    label = "Обычная"
    initial_interval = 3.0

    def next_interval(self, current_interval):
        return max(1.0, current_interval - 0.05)


class RushSpawnStrategy(SpawnStrategy):
    label = "Сложная"
    initial_interval = 0.75

    def next_interval(self, current_interval):
        return self.initial_interval


DIFFICULTY_KEYS = {
    pygame.K_F2: EasySpawnStrategy,
    pygame.K_F3: GradualSpawnStrategy,
    pygame.K_F4: RushSpawnStrategy,
}


PLANT_OPTIONS = {
    pygame.K_1: ("rose", "Роза"),
    pygame.K_2: ("sunflower", "Подсолнух"),
    pygame.K_3: ("empowered_rose", "Усиленная роза"),
}

CONTROLS_Y = GRID_OFFSET_Y + GRID_ROWS * CELL_SIZE + 26


class PlantMenu:
    def __init__(self, font, small_font):
        self.font = font
        self.small_font = small_font
        self.buttons = [
            (plant_type, label, pygame.Rect(GRID_OFFSET_X + index * 149, CONTROLS_Y + 32, 141, 54))
            for index, (plant_type, label) in enumerate(PLANT_OPTIONS.values())
        ]

    def plant_at(self, pos):
        for plant_type, _, rect in self.buttons:
            if rect.collidepoint(pos):
                return plant_type
        return None

    def draw(self, screen, selected_plant):
        heading = self.font.render("Растения", True, WHITE)
        screen.blit(heading, (GRID_OFFSET_X, CONTROLS_Y))
        for index, (plant_type, label, rect) in enumerate(self.buttons, start=1):
            marker = "> " if plant_type == selected_plant else ""
            cost = PlantingProxy.COSTS[plant_type]
            name = self.small_font.render(f"{marker}{index} - {label}", True, BLACK)
            detail = self.small_font.render(f"{cost} солнца", True, BLACK)
            screen.blit(name, (rect.x, rect.y + 7))
            screen.blit(detail, (rect.x, rect.y + 27))


class DifficultyMenu:
    """Выбор сложности в правом нижнем углу окна."""
    def __init__(self, font, small_font):
        self.font = font
        self.small_font = small_font
        self.left = WIDTH - GRID_OFFSET_X - 242
        self.buttons = [
            (strategy, pygame.Rect(self.left + index * 82, CONTROLS_Y + 32, 78, 32))
            for index, strategy in enumerate(DIFFICULTY_KEYS.values())
        ]

    def strategy_at(self, pos):
        for strategy, rect in self.buttons:
            if rect.collidepoint(pos):
                return strategy
        return None

    def draw(self, screen, selected_strategy, interval):
        title = self.font.render("Сложность", True, WHITE)
        screen.blit(title, (self.left, CONTROLS_Y))
        mouse_pos = pygame.mouse.get_pos()
        for strategy, rect in self.buttons:
            active = type(selected_strategy) is strategy
            if active:
                color = (46, 113, 62)
            elif rect.collidepoint(mouse_pos):
                color = (34, 91, 48)
            else:
                color = (24, 76, 39)
            pygame.draw.rect(screen, color, rect, border_radius=6)
            if active:
                pygame.draw.rect(screen, YELLOW, rect, width=2, border_radius=6)
            label = self.small_font.render(strategy.label, True, WHITE)
            screen.blit(label, label.get_rect(center=rect.center))

        caption = self.small_font.render(f"Гриб каждые {interval:.2f} с", True, WHITE)
        screen.blit(caption, (self.left, self.buttons[-1][1].bottom + 7))


class GameState:
    """Режим партии определяет, какие игровые действия доступны."""
    is_game_over = False

    def plant(self, model, pos):
        pass

    def select_flower(self, model, plant_type):
        pass

    def choose_difficulty(self, model, strategy):
        pass

    def restart(self, model):
        return False

    def update(self, model):
        raise NotImplementedError


class PlayingState(GameState):
    def plant(self, model, pos):
        model.try_plant_flower(pos)

    def select_flower(self, model, plant_type):
        model.selected_flower = plant_type

    def choose_difficulty(self, model, strategy):
        model.choose_difficulty(strategy)

    def update(self, model):
        model.update_playing()


class GameOverState(GameState):
    is_game_over = True

    def restart(self, model):
        model.reset_game()
        return True

    def update(self, model):
        pass


class PlantingSummary(NamedTuple):
    rose: int = 0
    sunflower: int = 0
    empowered_rose: int = 0


class PlantingReadModel:
    """Хранит сводку успешных посадок за партию."""
    def __init__(self):
        self._counts = PlantingSummary()._asdict()

    def record(self, plant_type):
        self._counts[plant_type] += 1

    def get_summary(self):
        return PlantingSummary(**self._counts)

    def restore(self, summary):
        self._counts = summary._asdict()


class GameResult(NamedTuple):
    run_id: str
    score: int


class ResultRepository:
    """Интерфейс хранения результатов партий."""
    def save(self, result):
        raise NotImplementedError

    def best_score(self):
        raise NotImplementedError


class SQLiteResultRepository(ResultRepository):
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS game_results (
                    run_id TEXT PRIMARY KEY NOT NULL,
                    score INTEGER NOT NULL
                )
            """)

    def save(self, result):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""
                INSERT INTO game_results (run_id, score) VALUES (?, ?)
                ON CONFLICT(run_id) DO UPDATE SET score = excluded.score
                WHERE excluded.score > game_results.score
            """, (result.run_id, result.score))

    def best_score(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT MAX(score) FROM game_results").fetchone()[0]


class ResultSaveOutcome(NamedTuple):
    result: GameResult
    best_score: int | None
    saved: bool


class ResultSaveQueue:
    """Передаёт результаты из игрового потока в поток записи."""
    def __init__(self, repository):
        self.repository = repository
        self._jobs = SimpleQueue()
        self._outcomes = SimpleQueue()
        self._worker = None
        self._closed = False

    def submit(self, result):
        if self._closed:
            raise RuntimeError("Result save queue is closed")
        if self._worker is None:
            self._worker = Thread(target=self._consume, name="result-saver", daemon=True)
            self._worker.start()
        self._jobs.put(result)

    def _consume(self):
        while True:
            result = self._jobs.get()
            if result is None:
                return
            try:
                self.repository.save(result)
                best_score = self.repository.best_score()
            except Exception:
                logging.getLogger(__name__).exception("Failed to save or read game results")
                self._outcomes.put(ResultSaveOutcome(result, None, False))
            else:
                self._outcomes.put(ResultSaveOutcome(result, best_score, True))

    def outcomes(self):
        while True:
            try:
                yield self._outcomes.get_nowait()
            except Empty:
                return

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._worker is not None:
            # Маркер завершения обрабатывается после всех результатов в очереди.
            self._jobs.put(None)
            self._worker.join()


class GameModel:
    """Хранит состояние партии и выполняет игровые правила."""
    def __init__(self, result_repository):
        self.result_repository = result_repository
        self.best_score = result_repository.best_score()
        self.result_saver = ResultSaveQueue(result_repository)
        self._latest_result = None
        self._save_status = None
        self.statistics = GameStatistics()
        self.planting_read_model = PlantingReadModel()
        self.renderer = PygameRenderer()
        self.plant_factory = GardenPlantFactory(self.renderer)
        self.planting_service = GardenPlantingService(self)
        self.planting_proxy = PlantingProxy(self, self.planting_service)
        self.command_invoker = CommandInvoker()
        self.combat_mediator = GardenCombatMediator(self)
        self.history = GameHistory(self)

        self.reset_game()

    @property
    def score(self):
        return self.statistics.score

    @score.setter
    def score(self, value):
        self.statistics.set_score(value)

    @property
    def sun(self):
        return self.statistics.sun

    @sun.setter
    def sun(self, value):
        self.statistics.set_sun(value)

    @property
    def game_over(self):
        return self.state.is_game_over

    @game_over.setter
    def game_over(self, value):
        self.set_state(GameOverState() if value else PlayingState())

    def set_state(self, state):
        self.state = state

    def reset_game(self):
        self.run_id = uuid4().hex
        self.grid = [[None for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
        self.entities = EntityGroup()
        self.plant_group = EntityGroup()
        self.mushroom_group = EntityGroup()
        self.entities.add(self.plant_group)
        self.entities.add(self.mushroom_group)
        self.projectiles = []
        self.statistics.reset()
        self.planting_read_model.restore(PlantingSummary())
        self.selected_flower = "rose"
        self.set_state(PlayingState())
        self.last_spawn_time = time.time()
        self.set_spawn_strategy(GradualSpawnStrategy())
        # Прототипы хранят настройки обычного и быстрого грибов.
        self.mushroom_prototypes = [
            MushroomBuilder(0, renderer=self.renderer).build(),
            MushroomBuilder(0, renderer=self.renderer).fast().build(),
        ]

    def create_snapshot(self):
        return GameSnapshot({
            "run_id": self.run_id,
            "plants": list(self.plant_group),
            "mushrooms": list(self.mushroom_group),
            "projectiles": self.projectiles,
            "prototypes": self.mushroom_prototypes,
            "planting_summary": self.planting_read_model.get_summary(),
            "score": self.score,
            "sun": self.sun,
            "selected_flower": self.selected_flower,
            "game_over": self.game_over,
            "last_spawn_time": self.last_spawn_time,
            "spawn_interval": self.spawn_interval,
            "spawn_strategy": type(self.spawn_strategy),
            "saved_at": time.time(),
            "random_state": random.getstate(),
        })

    def restore_snapshot(self, snapshot):
        state = snapshot.get_state()
        self.run_id = state.get("run_id", self.run_id)
        time_shift = time.time() - state["saved_at"]
        self.grid = [[None for _ in range(GRID_COLS)] for _ in range(GRID_ROWS)]
        self.entities = EntityGroup()
        self.plant_group = EntityGroup()
        self.mushroom_group = EntityGroup()
        self.entities.add(self.plant_group)
        self.entities.add(self.mushroom_group)
        for plant in state["plants"]:
            plant.last_shot_time += time_shift
            if isinstance(plant, SunFlower):
                plant.resource_gen_time += time_shift
            self.plant_group.add(plant)
            self.grid[plant.row][plant.col] = plant
        for mushroom in state["mushrooms"]:
            self.mushroom_group.add(mushroom)
        self.projectiles = state["projectiles"]
        self.mushroom_prototypes = state["prototypes"]
        self.statistics.reset(state["score"], state["sun"])
        self.planting_read_model.restore(state.get("planting_summary", PlantingSummary()))
        self.selected_flower = state["selected_flower"]
        self.set_state(GameOverState() if state["game_over"] else PlayingState())
        self.last_spawn_time = state["last_spawn_time"] + time_shift
        self.spawn_interval = state["spawn_interval"]
        self.spawn_strategy = state.get("spawn_strategy", GradualSpawnStrategy)()
        random.setstate(state["random_state"])

    def try_plant_flower(self, pos):
        command = PlantFlowerCommand(
            self.planting_proxy, pos, self.selected_flower
        )
        if not self.command_invoker.execute(command):
            return False
        self.planting_read_model.record(command.plant_type)
        return True

    def set_spawn_strategy(self, strategy):
        self.spawn_strategy = strategy
        self.spawn_interval = strategy.initial_interval

    def choose_difficulty(self, strategy_type):
        if type(self.spawn_strategy) is strategy_type:
            return
        self.set_spawn_strategy(strategy_type())
        self.last_spawn_time = time.time()

    def spawn_mushroom(self):
        row = random.randint(0, GRID_ROWS - 1)
        prototype = random.choice(self.mushroom_prototypes)
        self.mushroom_group.add(prototype.clone(row))

    @property
    def result_save_status(self):
        if self._latest_result is not None and self._latest_result.run_id == self.run_id:
            return self._save_status
        return None

    def _apply_saved_results(self):
        for outcome in self.result_saver.outcomes():
            if outcome.saved:
                self.best_score = outcome.best_score
            if outcome.result is self._latest_result:
                self._save_status = "saved" if outcome.saved else "failed"

    def update(self):
        self._apply_saved_results()
        self.state.update(self)

    def close(self):
        self.result_saver.close()
        self._apply_saved_results()

    def update_playing(self):
        current_time = time.time()
        
        # Спавн грибов
        if current_time - self.last_spawn_time >= self.spawn_interval:
            self.spawn_mushroom()
            self.last_spawn_time = current_time
            self.spawn_interval = self.spawn_strategy.next_interval(self.spawn_interval)

        self.combat_mediator.update(current_time)

        # Очистка мертвых
        self.entities.remove_dead()
        self.projectiles = [p for p in self.projectiles if p.is_alive]

        if self.game_over:
            result = GameResult(self.run_id, self.score)
            self.result_saver.submit(result)
            self._latest_result = result
            self._save_status = "pending"


class PygameGameView:
    """Рисует поле и интерфейс по данным модели."""
    def __init__(self):
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption("Цветы против Грибов")
        self.font = pygame.font.Font(str(UI_FONT_PATH), 24)
        self.ui_font = pygame.font.Font(str(UI_FONT_PATH), 19)
        self.small_font = pygame.font.Font(str(UI_FONT_PATH), 15)
        self.statistics_panel = StatisticsPanel(self.ui_font)
        self.plant_menu = PlantMenu(self.ui_font, self.small_font)
        self.difficulty_menu = DifficultyMenu(self.ui_font, self.small_font)
        self.snapshot_message = ""

    def draw_planting_summary(self, summary):
        title = self.small_font.render("Посадки за партию", True, WHITE)
        counts = self.small_font.render(
            f"Розы {summary.rose}, Подсолнухи {summary.sunflower}, Усиленные {summary.empowered_rose}",
            True, WHITE,
        )
        right = WIDTH - GRID_OFFSET_X - 14
        self.screen.blit(title, title.get_rect(topright=(right, 21)))
        self.screen.blit(counts, counts.get_rect(topright=(right, 41)))

    def draw(self, model):
        self.screen.fill(BCKGRND)

        # Сетка
        for r in range(GRID_ROWS):
            for c in range(GRID_COLS):
                rect = pygame.Rect(GRID_OFFSET_X + c * CELL_SIZE, GRID_OFFSET_Y + r * CELL_SIZE, CELL_SIZE, CELL_SIZE)
                pygame.draw.rect(self.screen, GRAY, rect, 1)

        # Сущности
        model.entities.draw(self.screen)
        for proj in model.projectiles:
            proj.draw(self.screen)

        self.draw_hud(model)
        self.draw_controls(model)
        if model.game_over:
            self.draw_game_over(model.result_save_status)

        pygame.display.flip()

    def draw_hud(self, model):
        self.statistics_panel.draw(self.screen)
        record = "-" if model.best_score is None else str(model.best_score)
        record_text = self.small_font.render(f"Рекорд: {record}", True, WHITE)
        self.screen.blit(record_text, (GRID_OFFSET_X + 14, 41))
        self.draw_planting_summary(model.planting_read_model.get_summary())

    def draw_controls(self, model):
        self.plant_menu.draw(self.screen, model.selected_flower)
        self.difficulty_menu.draw(self.screen, model.spawn_strategy, model.spawn_interval)
        footer_y = CONTROLS_Y + 112
        shortcuts = self.small_font.render("F5 - сохранить, F9 - восстановить", True, WHITE)
        self.screen.blit(shortcuts, (GRID_OFFSET_X, footer_y + 12))
        if self.snapshot_message:
            message = self.small_font.render(self.snapshot_message, True, YELLOW)
            self.screen.blit(message, message.get_rect(topright=(WIDTH - GRID_OFFSET_X, footer_y + 12)))

    def draw_game_over(self, save_status):
        text = self.font.render(
            "GAME OVER! Грибы прорвались. Нажмите R для рестарта.", True, RED
        )
        self.screen.blit(text, text.get_rect(midtop=(WIDTH // 2, HEIGHT // 2)))
        messages = {
            "pending": "Сохранение результата...",
            "saved": "Результат сохранён",
            "failed": "Не удалось обновить данные о результате",
        }
        if save_status in messages:
            status = self.small_font.render(messages[save_status], True, WHITE)
            self.screen.blit(status, status.get_rect(midtop=(WIDTH // 2, HEIGHT // 2 + 32)))



class GameController:
    """Переводит события Pygame в игровые действия."""
    def __init__(self, model, view):
        self.model = model
        self.view = view

    def handle_event(self, event):
        model = self.model
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            plant_type = self.view.plant_menu.plant_at(event.pos)
            strategy = self.view.difficulty_menu.strategy_at(event.pos)
            if plant_type is not None:
                model.state.select_flower(model, plant_type)
            elif strategy is not None:
                model.state.choose_difficulty(model, strategy)
            else:
                model.state.plant(model, event.pos)
        elif event.type == pygame.KEYDOWN:
            self._handle_key(event.key)

    def _handle_key(self, key):
        model = self.model
        if key == pygame.K_F5:
            model.history.save()
            self.view.snapshot_message = "Снимок сохранён"
        elif key == pygame.K_F9:
            restored = model.history.restore()
            self.view.snapshot_message = (
                "Снимок восстановлен" if restored else "Сначала сохраните снимок (F5)"
            )
        elif key in PLANT_OPTIONS:
            plant_type, _ = PLANT_OPTIONS[key]
            model.state.select_flower(model, plant_type)
        elif key in DIFFICULTY_KEYS:
            model.state.choose_difficulty(model, DIFFICULTY_KEYS[key])
        elif key == pygame.K_r and model.state.restart(model):
            self.view.snapshot_message = ""


class Game(GameModel):
    """Собирает MVC и сохраняет интерфейс запуска игры."""
    def __init__(self, result_repository=None):
        pygame.init()
        self.view = PygameGameView()
        if result_repository is None:
            result_repository = SQLiteResultRepository(RESULTS_DB_PATH)
        super().__init__(result_repository)
        self.statistics.attach(self.view.statistics_panel)
        self.controller = GameController(self, self.view)
        self.clock = pygame.time.Clock()

    @property
    def screen(self):
        return self.view.screen

    @property
    def snapshot_message(self):
        return self.view.snapshot_message

    def reset_game(self):
        super().reset_game()
        self.view.snapshot_message = ""

    def handle_event(self, event):
        self.controller.handle_event(event)

    def draw(self):
        self.view.draw(self)


class GameFacade:
    """Упрощённый интерфейс запуска игрового цикла."""
    def __init__(self, game=None):
        self.game = game or Game()

    def run(self):
        try:
            running = True
            while running:
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                        break
                    self.game.handle_event(event)

                if not running:
                    break

                self.game.update()
                self.game.draw()
                self.game.clock.tick(FPS)
        finally:
            self.game.close()
            pygame.quit()


if __name__ == "__main__":
    GameFacade().run()
