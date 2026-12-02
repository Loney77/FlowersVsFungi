# Отчёт по лабораторной работе № 14

**Тема:** системный паттерн Repository

## Цель работы

Реализовать решение задачи из предметной области в соответствии с вариантами (пп. 1.4) с использованием одного из паттернов из списка: Repository, Data Mapper, Active Record, Unit of Work.

## Вариант 16. Игра «Цветы против грибов»

Цель игры - не допустить прохода злых грибов, пытающихся захватить земли добрых растений, с помощью посадки защитных цветов.

**Технологии:** Python 3.13.15, Pygame 2.6.1, SQLite.

## Ход работы

### Паттерн Repository

**Теория.** Репозиторий предоставляет приложению операции для сохранения и получения данных. Игровая логика передаёт репозиторию объекты предметной области, а конкретная реализация выполняет работу с хранилищем. Например, запрос максимального результата можно выполнить в базе данных через метод `best_score()`.

`GameModel` получает репозиторий при создании и загружает текущий рекорд. Когда гриб прорывается через левую границу поля, модель передаёт итоговые очки и идентификатор партии в объекте `GameResult`. `SQLiteResultRepository` сохраняет результат в таблице `game_results` файла `game-results.sqlite3`. SQL для записи и поиска рекорда находится в репозитории.

У каждой новой партии свой идентификатор. Снимок партии сохраняет этот идентификатор, поэтому повторное завершение после восстановления снимка обновляет существующую запись только при улучшении результата. Рекорд учитывает результаты партий на всех уровнях сложности.

Если итоговый счёт превысит сохранённый максимум, значение «Рекорд» вверху слева обновится после завершения партии. После перезапуска программы отображается рекорд из базы. До первого завершения партии вместо числа выводится прочерк.

![Диаграмма классов паттерна Repository](../assets/repository-class-diagram.png)

*Рисунок 1 - Диаграмма классов паттерна Repository.*

[Исходник диаграммы Mermaid](../assets/repository-class-diagram.mmd)

**Листинг 1 - Интерфейс репозитория и реализация для SQLite.**

```python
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
```

**Листинг 2 - Подключение репозитория и сохранение результата партии.**

```python
class GameModel:
    def __init__(self, result_repository):
        self.result_repository = result_repository
        self.best_score = result_repository.best_score()
        # ... Инициализация игровой модели ...

    def update_playing(self):
        # ... Появление грибов, обновление боя и очистка поля ...
        if self.game_over:
            self.result_repository.save(GameResult(self.run_id, self.score))
            self.best_score = self.result_repository.best_score()


class Game(GameModel):
    def __init__(self, result_repository=None):
        pygame.init()
        self.view = PygameGameView()
        if result_repository is None:
            result_repository = SQLiteResultRepository(RESULTS_DB_PATH)
        super().__init__(result_repository)
        self.statistics.attach(self.view.statistics_panel)
        # ... Подключение представления и контроллера ...
```

### Результат работы программы

![Игровое поле и рекорд из предыдущей партии](../assets/game-result14.png)

*Рисунок 2 - Рекорд в 20 очков загружен из SQLite при новом запуске.*

## Вывод

Репозиторий отделил сохранение результатов в SQLite от игровых правил и позволил сохранять рекорд между запусками.
