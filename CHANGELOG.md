# Changelog

Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/), версии — SemVer. Даты в UTC.

## [Unreleased]

## [0.6.0] - 2026-12-26

### Added
- `doctor.py` — диагностика состава и версии без записи, сравнение с известным отпечатком пакета.
- `decision_card(..., detailed=True)` — вывод, счётчики, предупреждения и следующее действие. Проверка мутаций в CI.
- `reduce_trace` — сокращение сценария с сохранением идентификатора сбоя; `challenge` — проверка самого правила на заведомо известном дефекте; `review_chain` — ограничитель синхронных повторных проверок.
- Сверка `domain` с независимым `declared_domain` в `check` (строгий режим) и `decision_card` — статус и счётчики без исходных данных.
- Шаг триажа в `SKILL.md`: проверяемые и непроверяемые вопросы разделяются до запуска инструментов.
- `demo.py --require-z3`: запуск без решателя завершается ошибкой — для CI.
- `LICENSE` (MIT), CI для Linux и macOS (Python 3.9–3.13, с решателем и без), `requirements-dev.txt`.

### Changed
- `grid`: `limit` должен быть положительным целым (`ValueError`, как `budget` у `probe`); нечитаемая длина оси даёт `ERROR` со `stage='coverage'` вместо исключения.
- `prove` поддерживает явно созданный общий контекст Z3. Демо сверяет состав последовательностей независимо от генератора. Ошибки чтения оси в `grid` возвращают `ERROR/coverage`.
- `grid` и `probe`: пара `NaN` одного типа (`float` или `Decimal`) даёт `ERROR` со `stage='comparison'`, а не ложный `FAIL`.
- `ic_replay.check`: `ERROR` при повторе подсказки не скрывает следующую подсказку или свежую проверку. Первая ошибка остаётся в `replay_error`; ранний возврат остаётся только для `FAIL`.
- README: оговорка о платформах — повторный запуск требует `fcntl`, установка и `tests/exchange.py` рассчитаны на POSIX.

## [0.5.0] - 2026-12-20

### Added
- Сверка покрытия `grid` с независимыми `declared_axes`: пропуск, повтор вместо пропущенного значения и перестановка осей дают `COVERAGE_MISMATCH` до вызова функций.
- Приёмка обмена между копиями на Desktop — `tests/exchange.py`, независимая от порядка запуска.

## [0.4.0] - 2026-12-19

### Added
- Опциональный повторный запуск через локальный кеш (`ic_replay`, `ic_bridge`) с одним владельцем и офлайн-проверками.
- Устанавливаемый пакет навыка отделён от тестов.
- Объяснение доказательств на Z3 для смежных бронирований и границ такого доказательства.

[Unreleased]: https://github.com/Muryginds/invariant-check/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/Muryginds/invariant-check/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/Muryginds/invariant-check/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/Muryginds/invariant-check/releases/tag/v0.4.0
