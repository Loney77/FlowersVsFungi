# Отчёт по лабораторной работе № 12

**Тема:** архитектурный паттерн MVC

## Цель работы

Реализовать решение задачи из предметной области в соответствии с вариантами (пп. 1.4) с использованием одного из паттернов из списка: MVC, MVP, MVVM, Clean Architecture.

## Вариант 16. Игра «Цветы против грибов»

Цель игры - не допустить прохода злых грибов, пытающихся захватить земли добрых растений, с помощью посадки защитных цветов.

**Технологии:** Python 3.13.15, Pygame 2.6.1.

## Ход работы

### Паттерн MVC

**Теория.** MVC делит приложение на модель, представление и контроллер. Модель хранит данные и выполняет правила. Представление показывает данные пользователю. Контроллер принимает ввод и превращает его в вызовы операций модели.

В игре `GameModel` хранит поле, растения, грибы, очки, солнце и текущую сложность. Она выполняет посадку и обновляет бой. `PygameGameView` рисует поле, сущности, панель показателей и меню сложности. `GameController` обрабатывает мышь и клавиатуру. Он определяет, какое действие запросил игрок, и передаёт его модели с учётом текущего состояния партии. Класс `Game` соединяет эти части с игровым циклом.

Например, при щелчке по кнопке «Сложная» контроллер определяет выбранный уровень по координатам кнопки. Модель переключает стратегию появления грибов и меняет интервал. В следующем кадре представление выделяет кнопку и показывает новый интервал. При щелчке по клетке контроллер передаёт запрос посадки модели, а представление выводит появившееся растение и новый запас солнца.

![Диаграмма классов MVC](../assets/mvc-class-diagram.png)

*Рисунок 1 - Диаграмма классов MVC.*

[Исходник диаграммы Mermaid](../assets/mvc-class-diagram.mmd)

**Листинг 1 - Игровые операции модели.**

```python
class GameModel:
    # ... Инициализация и остальные правила игры ...

    def try_plant_flower(self, pos):
        command = PlantFlowerCommand(
            self.planting_proxy, pos, self.selected_flower
        )
        return self.command_invoker.execute(command)

    def set_spawn_strategy(self, strategy):
        self.spawn_strategy = strategy
        self.spawn_interval = strategy.initial_interval

    def choose_difficulty(self, strategy_type):
        if type(self.spawn_strategy) is strategy_type:
            return
        self.set_spawn_strategy(strategy_type())
        self.last_spawn_time = time.time()
```

**Листинг 2 - Отрисовка и обработка ввода.**

```python
class PygameGameView:
    # ... Создание окна и элементов интерфейса ...

    def draw(self, model):
        # ... Отрисовка поля и сущностей ...
        self.difficulty_menu.draw(self.screen, model.spawn_strategy, model.spawn_interval)
        # ... Отрисовка остального интерфейса ...


class GameController:
    def __init__(self, model, view):
        self.model = model
        self.view = view

    def handle_event(self, event):
        model = self.model
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            strategy = self.view.difficulty_menu.strategy_at(event.pos)
            if strategy is None:
                model.state.plant(model, event.pos)
            else:
                model.state.choose_difficulty(model, strategy)
        elif event.type == pygame.KEYDOWN:
            self._handle_key(event.key)

    # ... Обработка клавиатуры ...
```

**Листинг 3 - Связывание частей MVC.**

```python
class Game(GameModel):
    def __init__(self):
        pygame.init()
        self.view = PygameGameView()
        super().__init__()
        self.statistics.attach(self.view.statistics_panel)
        self.controller = GameController(self, self.view)
        self.clock = pygame.time.Clock()

    # ... Совместимые свойства и сброс игры ...

    def handle_event(self, event):
        self.controller.handle_event(event)

    def draw(self):
        self.view.draw(self)
```

## Вывод

MVC разделил правила партии, отрисовку и обработку ввода между тремя компонентами.

