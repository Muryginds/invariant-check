# invariant-check

[Русский](README.md) · [Installation](INSTALL.md) · [Reference (in Russian)](invariant-check/references/deep.md)

**invariant-check** is a Hermes Agent skill for testing algorithms and program logic. Use it to check a design before writing code, track down a bug in an implementation, or verify a fix.

The agent turns requirements into **invariants**: rules that must hold for every valid input or remain true at each step. It then looks for a **counterexample**: an input or sequence of actions that breaks a rule.

## What you can check

| Task | Example requirement |
| --- | --- |
| Sorting | The output is in order, with no elements lost or added. |
| Arithmetic and rounding | The allocated shares add up to the original amount. |
| Optimization | No feasible alternative yields a better result. |
| State transitions | A cancelled operation cannot complete, even after a restart. |
| Concurrency | Two requests cannot reserve the same seat. |

## Using the skill

[Install the skill](INSTALL.md), open a new chat in Hermes, and share the code or describe the algorithm. Specify what it should do and which inputs are valid.

> /invariant-check Identify the invariants and look for counterexamples. Test boundary cases. If a rule fails, show how to reproduce the failure and compare the expected and actual results. What remains untested?

One counterexample disproves an “always” claim. Passing a sample of tests does not establish correctness for all inputs.

## Without Hermes

Use the [Python tools](invariant-check/references/deep.md) to test a sample, enumerate a finite input domain, or shorten a failing sequence. [Z3](invariant-check/references/prove.md) checks a mathematical model, not the implementation.

Run these commands from the repository root. The demo needs only Python 3:

```sh
python3 -B invariant-check/scripts/demo.py
```

`FAIL` is expected: the demo caught a deliberate bug. Look for `Demo OK` at the end.

The [practical examples](examples/practical.py) cover calculations, failures and race conditions. They require Python with SQLite:

```sh
python3 -I -B examples/practical.py
```

The [optional cache](invariant-check/references/replay.md) stores unencrypted numbers. Use only synthetic inputs or set `IC_NO_CACHE=1` to disable it.

Version 0.8.0 added [exact Z3 arguments and function replay](invariant-check/references/prove.md) and [integer argument reduction](invariant-check/references/challenge-reduce.md). The default `prove` format is unchanged.

[Tests](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
