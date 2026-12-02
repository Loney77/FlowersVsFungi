# Отчёт по лабораторной работе № 15

**Тема:** идиоматический паттерн Producer–Consumer

## Цель работы

Реализовать решение задачи из предметной области в соответствии с вариантами (пп. 1.4) с использованием одного из паттернов из списка: Producer–Consumer, Thread Pool, Future / Promise.

## Вариант 16. Игра «Цветы против грибов»

Цель игры - не допустить прохода злых грибов, пытающихся захватить земли добрых растений, с помощью посадки защитных цветов.

**Технологии:** Python 3.13.15, Pygame 2.6.1, SQLite.

## Ход работы

### Паттерн Producer–Consumer

**Теория.** Producer–Consumer разделяет создание задач и их выполнение. Производитель помещает задачи в потокобезопасную очередь, а потребитель забирает их в порядке поступления. Если очередь пуста, потребитель ждёт. Производитель может продолжать работу, пока задача выполняется.

В игре производитель - игровой поток. Когда партия заканчивается, `GameModel` помещает в очередь объект `GameResult` с идентификатором партии и итоговыми очками. Потребитель - рабочий поток `ResultSaveQueue`. Он сохраняет результат через репозиторий SQLite, получает актуальный рекорд и отправляет итог в отдельную очередь.

Игровой поток проверяет очередь ответов на каждом кадре без ожидания. После получения ответа модель обновляет рекорд и статус записи. Если запись завершилась успешно, под сообщением о проигрыше появляется надпись «Результат сохранён». Пока запись выполняется, отображается текущее состояние сохранения. При закрытии игры потребитель завершает задания, которые уже находятся в очереди, и останавливается.

![Диаграмма классов Producer–Consumer](../assets/producer-consumer-class-diagram.png)

*Рисунок 1 - Диаграмма классов Producer–Consumer.*

[Исходник диаграммы Mermaid](../assets/producer-consumer-class-diagram.mmd)

**Листинг 1 - Приём заданий, запись в рабочем потоке и передача ответов.**

```python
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
```

**Листинг 2 - Отправка результата и обработка ответа в игровом потоке.**

```python
class GameModel:
    # ... Инициализация и остальные игровые операции ...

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
        # ... Появление грибов, обновление боя и очистка поля ...
        if self.game_over:
            result = GameResult(self.run_id, self.score)
            self.result_saver.submit(result)
            self._latest_result = result
            self._save_status = "pending"
```

### Результат работы программы

![Завершённое сохранение результата партии](../assets/game-result15.png)

*Рисунок 2 - После записи результата в обновился рекорд и появилось сообщение «Результат сохранён».*

## Вывод

Producer–Consumer вынес запись результатов в рабочий поток. Игровой цикл получает результат записи через очередь ответов.
