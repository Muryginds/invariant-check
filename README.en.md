# invariant-check

[Русский](README.md) · [Installation](INSTALL.md) · [Python guides in Russian](invariant-check/references/deep.md)

`invariant-check` helps you find a counterexample to a rule and test a fix. Use it with Hermes Agent or run the Python helpers directly.

## What happens if an event arrives twice?

A player earns one reward per distinct event ID. A simple counter gives two rewards for `AB`. That looks right. But it also gives two for `AA`, where the player should earn just one.

Download the source archive (**Code → Download ZIP**), extract it and run this from the repository root. You only need Python 3 and its standard library.

```sh
python3 -B invariant-check/scripts/demo.py
```

The first `FAIL` on `AA` is intentional. The corrected function counts distinct IDs and passes all 1,093 sequences of up to six events drawn from `A`, `B` and `C`. Look for `Demo OK` at the end.

What if you store only the last ID? That fixes `AA`, but `ABA` still earns three rewards instead of two. If the rule covers the entire history, add that case to your tests.

## In Hermes Agent

[Install the skill](INSTALL.md) and open a new chat in the same profile. Share the handler and the rule:

> /invariant-check Each new ID earns one reward. Repeated IDs earn nothing, even after a restart. Test both repeated and new IDs. If you find a failure, show a short example with expected and actual rewards. Don't edit the code.

## Test your own code

Start with [a few cases](invariant-check/references/probe.md). For a small domain, [check every input](invariant-check/references/grid.md). An exhaustive run only covers the inputs you supplied. To catch missing cases, specify the expected inputs independently of the generator.

For examples of rounding, resource limits, interrupted transactions and concurrent updates, run the [practical examples](examples/practical.py) with Python and SQLite:

```sh
python3 -I -B examples/practical.py
```

The [optional cache](invariant-check/references/replay.md) stores unencrypted numbers. Use only synthetic inputs or set `IC_NO_CACHE=1` to disable it.

[Tests and bug reports](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
