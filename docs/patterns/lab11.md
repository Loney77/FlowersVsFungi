# Отчёт по лабораторной работе № 11

**Тема:** поведенческие паттерны «Стратегия» и «Шаблонный метод»

## Цель работы

Реализовать решение задачи из предметной области в соответствии с вариантами (пп. 1.4) с использованием паттернов из списка: «Стратегия», «Шаблонный метод».

## Вариант 16. Игра «Цветы против грибов»

Цель игры - не допустить прохода злых грибов, пытающихся захватить земли добрых растений, с помощью посадки защитных цветов.

**Технологии:** Python 3.13.15, Pygame 2.6.1.

## Ход работы

### Паттерн «Стратегия»

**Теория.** Стратегия выносит разные варианты алгоритма в отдельные классы с общим интерфейсом. Объект вызывает выбранный алгоритм через этот интерфейс и может поменять его во время работы программы.

В игре сложность определяет, как часто появляются грибы. Игровой цикл вызывает выбранную стратегию через общий метод `next_interval()`. На лёгкой сложности гриб появляется раз в 5 секунд. На обычной интервал начинается с 3 секунд и после каждого гриба уменьшается на 0,05 секунды до 1 секунды. На сложной грибы появляются каждые 0,75 секунды.

Во время партии сложность выбирается кнопками внизу справа. Выбранная кнопка выделяется, а под кнопками показан текущий интервал появления грибов. Те же уровни доступны по клавишам F2, F3 и F4. Снимок игры сохраняет активную стратегию и текущий интервал.

![Диаграмма классов паттерна «Стратегия»](../assets/strategy-class-diagram.png)

*Рисунок 1 - Диаграмма классов паттерна «Стратегия».*

[Исходник диаграммы Mermaid](../assets/strategy-class-diagram.mmd)

**Листинг 1 - Стратегии появления грибов и их вызов в игровом цикле.**

```python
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


class Game:
    # ... Инициализация и остальные методы игры ...

    def set_spawn_strategy(self, strategy):
        self.spawn_strategy = strategy
        self.spawn_interval = strategy.initial_interval

    def choose_difficulty(self, strategy_type):
        if type(self.spawn_strategy) is strategy_type:
            return
        self.set_spawn_strategy(strategy_type())
        self.last_spawn_time = time.time()

    def update_playing(self):
        current_time = time.time()
        
        # Спавн грибов
        if current_time - self.last_spawn_time >= self.spawn_interval:
            self.spawn_mushroom()
            self.last_spawn_time = current_time
            self.spawn_interval = self.spawn_strategy.next_interval(self.spawn_interval)
        # ... Обновление боя и очистка поля ...
```

### Паттерн «Шаблонный метод»

**Теория.** Шаблонный метод задаёт общую последовательность действий в базовом классе. Подклассы могут переопределять отдельные шаги и при этом использовать ту же последовательность.

Метод `Flower.update()` проверяет готовность растения, запускает его действие и запоминает время только после успешного выполнения. Роза использует базовые шаги и просит посредника выполнить выстрел. Если цели в её ряду нет, время последнего выстрела не меняется. Подсолнух переопределяет шаги: выдерживает свой интервал, вырабатывает 25 единиц солнца и запоминает время выработки. Усиленная роза использует тот же шаблон со своим удвоенным уроном.

Роза выпускает снаряд, когда справа в её ряду есть гриб. Когда подсолнух вырабатывает солнце, над ним на короткое время появляется жёлтый кружок, а запас солнца увеличивается.

![Диаграмма классов паттерна «Шаблонный метод»](../assets/template-method-class-diagram.png)

*Рисунок 2 - Диаграмма классов паттерна «Шаблонный метод».*

[Исходник диаграммы Mermaid](../assets/template-method-class-diagram.mmd)

**Листинг 2 - Шаблон действия растения и переопределённые шаги подсолнуха.**

```python
class Flower(Entity):
    # ... Инициализация и проверка времени между выстрелами ...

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


class SunFlower(Flower):
    # ... Инициализация подсолнуха ...

    def _action_ready(self, current_time):
        return current_time - self.resource_gen_time >= 6.0

    def _perform_action(self, mediator):
        mediator.produce_sun()
        return True

    def _record_action_time(self, current_time):
        self.resource_gen_time = current_time

    # ... Отрисовка подсолнуха и индикатора солнца ...
```

### Результат работы программы

![Результат работы игры](../assets/game-result3.png)

*Рисунок 3 - Игровое поле*

## Вывод

«Стратегия» позволяет менять темп появления грибов, а «Шаблонный метод» задаёт общий порядок действий растений.
