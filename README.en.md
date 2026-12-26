# invariant-check

[Русский](README.md) · [Python examples](invariant-check/references/deep.md) · [Replay and privacy](invariant-check/references/replay.md) · [Contributing](CONTRIBUTING.md)

Find a counterexample to a rule before you rely on it. Use the skill with Hermes Agent or run the Python helpers directly. The detailed guides are in Russian.

**Example:** award one point for each distinct event. Counting all events works for `AB` but gives two points for `AA` instead of one. A function that always returns zero avoids duplicates but fails to reward a new event. Test both outcomes.

## Run the demo

Download and extract the source archive (**Code → Download ZIP**). Run this from the repository root with only the Python standard library:

```sh
python3 -B invariant-check/scripts/demo.py
```

The first `FAIL` is intentional. The corrected function passes all 1,093 sequences of up to six events from `A`, `B`, and `C`. Look for `Demo OK` at the end. No agent, account, cache, or solver is required.

## Practical examples

From the repository root, run `python3 -I -B examples/practical.py` with Python and its standard SQLite module. The [examples](examples/practical.py) cover rounding, limited resources, interrupted transactions and stale reads by two handlers. They use synthetic inputs and disposable databases. See the [walkthrough in Russian](examples/README.md).

## Inspect a copy

Run `python3 -I -B invariant-check/scripts/doctor.py` from the repository root or `python3 -I -B scripts/doctor.py` inside the installed skill. Append `--expect` and the **package** SHA-256 from the release notes, not the ZIP digest. Exit codes: 0 for a report or match, 1 for a mismatch, 2 for invalid arguments or package layout. Only run trusted copies.

The report lists the version, source fingerprint (excluding `scripts/__pycache__`), function declarations, Z3 module discovery in the isolated interpreter and cache mode. It does not open the cache or verify agent loading, solver behavior or write access. `local_supported` indicates platform support. For a detailed check result use `decision_card(result, detailed=True)` to get a verdict, coverage counters, warnings and a next action without the original inputs.

## Install in Hermes Agent

### Manual installation

Review the [skill files](invariant-check/) first. For a fresh install, set `HERMES_HOME` to the absolute path of your existing target profile. Run this in a POSIX shell from the repository root. It stops before copying if the destination already exists. Save local edits before updating.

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

The commands compare the copies and run the installed demo. Look for `Demo OK`. This checks the copy, not its security. If installation stops early, inspect the new directory before retrying.

### Skills Hub

Alternatively, run `hermes skills install OWNER/REPOSITORY/invariant-check`, replacing `OWNER/REPOSITORY` with the owner and name of a trusted repository. Do not mix installation methods.

For a Hub installation, run `hermes skills audit invariant-check --deep`. Confirm the report names this skill and review any warnings before use. To update, run `hermes skills update invariant-check`.

### First request

In a new chat using the same profile, try:

> /invariant-check Check whether replaying an event after a restart awards points twice. Test a new event separately. Show the failing input, expected and actual effects, and what remains untested. Do not edit the code.

No code yet? Ask whether remembering only the last ID is enough. If IDs must be unique across the full history, `ABA` shows why it is not.

For optional [automatic loading](https://hermes-agent.nousresearch.com/docs/user-guide/features/skills), add `invariant-check` to `skills.auto_load` without replacing existing entries.

## Check the test inputs first

Run this in Python from `invariant-check/scripts`. The generator repeated `2` instead of supplying `3`. The independent requirement catches the omission before either function runs.

```python
from ic_replay import check

result = check([0], abs, abs, domain=(0, 1, 2, 2), declared_domain=range(4))
assert result["status"] == "COVERAGE_MISMATCH"
assert result["checks"] == 0
```

Use `probe` for a sample, `grid` with independent `declared_axes` for a finite product, and `challenge` to test the rule against a known defect. `reduce_trace` removes events while preserving the failure ID. `decision_card` keeps the status and coverage without copying raw inputs. `prove` requires `z3-solver` and only proves claims about the model. Empty domains, errors and timeouts are not passes.

To try the [Z3](https://microsoft.github.io/z3guide/docs/logic/basiccommands/) example, install `z3-solver` in an isolated Python environment. Run `python3 -B invariant-check/scripts/demo.py --z3` from the repository root. The solver finds a case where two adjacent bookings are incorrectly flagged as overlapping, then checks the corrected formula.

**Privacy:** replay is optional. Only store synthetic integer inputs. They are not encrypted. Set `IC_NO_CACHE=1` to disable cache access. Keep regression tests in the project, not in the cache.

**Platforms:** the core checks (`probe`, `grid`, `challenge`, `prove`) run wherever Python does. [Replay](invariant-check/references/replay.md) needs `fcntl` file locks; without them the cache is disabled and checks run without hints. The install commands and `tests/exchange.py` assume POSIX and `sh`; they are not tested on Windows.
