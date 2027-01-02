# Установка и диагностика · Installation and diagnostics

[Русский](README.md) · [English](README.en.md)

Linux и macOS, Python 3.9–3.13 в CI. Windows не проверяли. Для демо Hermes не нужен. Выберите **один** способ установки. Сначала проверьте источник и сохраните свою копию с локальными правками. Не переносите кеш.

CI covers Python 3.9–3.13 on Linux and macOS. Windows is untested. You can run the demo without Hermes. Choose **one** installation method. Review the source and back up any local edits first. Do not copy the cache.

## Skills Hub

В нужном профиле установите опубликованную версию. Убедитесь, что аудит проверил именно `invariant-check`. Разберите предупреждения до запуска. Для обновления используйте `hermes skills update invariant-check`.

Install the published version in the intended profile. Check that the audit names `invariant-check` and review any warnings before use. To update, run `hermes skills update invariant-check`.

```sh
set -e
hermes skills install Muryginds/invariant-check/invariant-check
hermes skills audit invariant-check --deep
```

`--deep` может отметить `find_spec` в `doctor.py`: скрипт ищет модули Z3 и `fcntl`, не импортируя их. Это подсказка для проверки, а не итог аудита.

`--deep` may flag `find_spec` in `doctor.py`. It checks for Z3 and `fcntl` without importing them. This is a review hint, not the audit verdict.

## Из исходников · From source

Для первой установки из этой копии задайте `HERMES_HOME` — абсолютный путь к существующему профилю. Блок для `sh` запускается из корня репозитория и останавливается, если папка навыка уже есть. Устанавливается только [внутренний каталог](invariant-check/).

For a fresh install from this checkout, set `HERMES_HOME` to the absolute path of an existing profile. Run this in `sh` from the repository root. It stops before copying if the destination already exists. Only the inner `invariant-check/` directory belongs in the profile.

```sh
(
  set -eu
  : "${HERMES_HOME:?Set HERMES_HOME to the absolute path of the intended profile}"
  case "$HERMES_HOME" in /*) ;; *) exit 1 ;; esac
  test -d "$HERMES_HOME"
  test -f invariant-check/SKILL.md
  target="$HERMES_HOME/skills/software-development/invariant-check"
  mkdir -p "$(dirname "$target")"
  mkdir "$target"
  cp -R invariant-check/SKILL.md invariant-check/references invariant-check/scripts "$target/"
  cmp invariant-check/SKILL.md "$target/SKILL.md"
  diff -r invariant-check/references "$target/references"
  diff -r invariant-check/scripts "$target/scripts"
  python3 -B "$target/scripts/demo.py"
)
```

Ожидайте `Demo OK`. Это проверка копии, не аудит. При сбое проверьте содержимое новой папки. Для обновления вручную уберите сохранённую старую копию за пределы папки навыков и установите новую целиком. Для отката восстановите резервную копию.

Expect `Demo OK`. This checks the copy, not its security. Inspect the new directory if the process stops. For a manual update, move the backed-up copy outside the skills directory and install a complete replacement. Restore the backup to roll back.

## Проверка · Verification

Из корня репозитория / From the repository root:

```sh
python3 -I -B invariant-check/scripts/doctor.py
```

Из каталога установленного навыка / From the installed skill directory:

```sh
python3 -I -B scripts/doctor.py
```

Сравнивайте `sha256` с отпечатком **пакета** в описании соответствующего релиза, не с хешем ZIP. Параметр `--expect` принимает этот отпечаток. Код выхода: 0 — отчёт готов или есть совпадение, 1 — несовпадение, 2 — неверная команда или состав пакета. Поля `missing` и `unexpected` называют недостающие и лишние файлы, например `.DS_Store`. Диагностика не открывает кеш. Она не доказывает, что агент загрузил навык или что решатель работает. `local_supported` означает поддержку платформы, а не проверку прав записи.

Use `--expect` with the **package** SHA-256 from the matching release, not the ZIP digest. Exit codes: 0 for a report or match, 1 for a mismatch, 2 for invalid arguments or layout. The `missing` and `unexpected` fields name the files that differ, such as `.DS_Store`. The report does not open the cache or verify agent loading, solver execution or write access. `local_supported` only indicates platform support.

## Первый запуск · First use

Откройте новый чат в том же профиле и вызовите `/invariant-check`. Для автоматической загрузки добавьте `invariant-check` в список `skills.auto_load`, сохранив остальные элементы.

Open a new chat in the same profile and invoke `/invariant-check`. For automatic loading, add `invariant-check` to `skills.auto_load` without removing the other entries.

Для [формул](invariant-check/references/prove.md) нужен `z3-solver`, для локального [кеша](invariant-check/references/replay.md) — `fcntl`. Без него проверки идут без локальных подсказок.

`prove` requires `z3-solver`. The local cache needs `fcntl`; without it, checks run without local hints.
