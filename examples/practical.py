"""Executable contracts on synthetic data. Run with python3 -I -B examples/practical.py."""
from contextlib import closing, contextmanager
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations
import sqlite3
from tempfile import TemporaryDirectory
import json
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[1] / 'invariant-check' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import invariants as ic

if Path(ic.__file__).resolve() != SCRIPTS / 'invariants.py':
    raise RuntimeError('wrong engine')


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def exhaustive(axes, required, reference, candidate):
    result = ic.grid(axes, reference, candidate, declared_axes=required)
    require(result['status'] == 'EXHAUSTIVE' and
            result['checked'] == result['declared_total'], result)
    return result


def counterexample(args, reference, faulty):
    result = ic.probe([args], lambda x: reference(*x), lambda x: faulty(*x))
    require(result['status'] == 'FAIL' and result['input'] == (args,), result)
    return [*args, result['expected'], result['actual']]


def rounding():
    # Inputs: nonnegative thousandths. Output: hundredths, round once.
    required = (range(100), range(100))

    def reference(a, b):
        total = Decimal(a) / 1000 + Decimal(b) / 1000
        return int(total.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP) * 100)

    def invoice(a, b):
        return (a + b + 5) // 10

    def per_line(a, b):
        return invoice(a, 0) + invoice(b, 0)

    amounts = tuple(10 * i + j for i in range(10) for j in range(10))
    report = exhaustive((amounts, amounts), required, reference, invoice)
    report['controls'] = [counterexample((n, n), reference, per_line) for n in (4, 5)]
    return report


def supply():
    # Recipe: 2 of A and 3 of B. Doing nothing is safe but not maximal.
    required = (range(31), range(31))

    def reference(a, b):
        return max(n for n in range(31) if 2 * n <= a and 3 * n <= b)

    def batches(a, b):
        return min(a // 2, b // 3)

    stocks = tuple(range(30, -1, -1))
    report = exhaustive((stocks, stocks), required, reference, batches)
    report['controls'] = [counterexample((2, 3), reference, lambda a, b: 0),
                          counterexample((1, 3), reference, lambda a, b: min(a, b))]
    return report


@contextmanager
def ledger():
    with TemporaryDirectory() as folder:
        path = Path(folder) / 'ledger.db'
        with connection(path) as db:
            db.executescript('CREATE TABLE seen(id TEXT NOT NULL PRIMARY KEY);'
                             'CREATE TABLE credit(id TEXT NOT NULL);')
        yield path


def connection(path):
    # Explicit BEGIN below. Closing an unfinished transaction rolls it back.
    return closing(sqlite3.connect(str(path), isolation_level=None, timeout=1))


def balance(db, event):
    return db.execute('SELECT count(*) FROM credit WHERE id=?', (event,)).fetchone()[0]


def known(db, event):
    return db.execute('SELECT 1 FROM seen WHERE id=?', (event,)).fetchone() is not None


MARK = 'INSERT INTO seen VALUES (?) ON CONFLICT(id) DO NOTHING'
CREDIT = 'INSERT INTO credit VALUES (?)'


def deliver(db, event, mode='atomic', cut='after'):
    if cut == 'before':
        return
    if mode == 'atomic':
        db.execute('BEGIN IMMEDIATE')
        claimed = db.execute(MARK, (event,)).rowcount
        if cut == 'between':
            return
        if claimed:
            db.execute(CREDIT, (event,))
        if cut != 'before_commit':
            db.commit()
    elif not known(db, event):
        # Deliberately broken: each statement commits separately.
        first, second = (MARK, CREDIT) if mode == 'mark_first' else (CREDIT, MARK)
        db.execute(first, (event,))
        if cut != 'between':
            db.execute(second, (event,))


def trace(history):
    increments = []
    delivered = set()
    with ledger() as path:
        for segment in history.split('|'):
            with connection(path) as db:
                for event in segment:
                    before = balance(db, event)
                    deliver(db, event)
                    increments.append(balance(db, event) - before)
                    delivered.add(event)
                    for key in ('A', 'B'):
                        require(balance(db, key) == int(key in delivered), history)
    return increments


def recover(mode, cut):
    with ledger() as path:
        with connection(path) as first:
            deliver(first, 'A', mode, cut)
            if mode == 'atomic' and cut in ('between', 'before_commit'):
                require(first.in_transaction and known(first, 'A') and
                        balance(first, 'A') == int(cut == 'before_commit'), cut)
        with connection(path) as second:
            if mode == 'atomic':
                require(known(second, 'A') == (cut == 'after') and
                        balance(second, 'A') == int(cut == 'after'), cut)
            deliver(second, 'A', mode)
            amount = balance(second, 'A')
            deliver(second, 'B', mode)
            require(balance(second, 'A') == amount and balance(second, 'B') == 1,
                    (mode, cut, 'new ID'))
            return amount


def delivery():
    expected = {'AA': [1, 0], 'AB': [1, 1], 'A|A': [1, 0], 'A|B': [1, 1]}
    increments = {h: trace(h) for h in expected}
    require(increments == expected, increments)
    recovery = {}
    for mode in ('mark_first', 'effect_first', 'atomic'):
        cuts = ['before', 'between', 'after']
        if mode == 'atomic':
            cuts.insert(2, 'before_commit')
        recovery[mode] = [recover(mode, cut) for cut in cuts]
    require(recovery == {'mark_first': [1, 0, 1], 'effect_first': [1, 2, 1],
                         'atomic': [1, 1, 1, 1]}, recovery)
    return dict(increments=increments, recovery=recovery)


def interleave(schedule, ids, unsafe=False):
    # First turn: read. Second turn: act. No threads, sleeps or random timing.
    with ledger() as path, connection(path) as one, connection(path) as two:
        reads = {}
        timeline = []
        for worker in schedule:
            index = int(worker) - 1
            db, event = (one, two)[index], ids[index]
            if worker not in reads:
                reads[worker] = known(db, event)
            elif unsafe:
                if not reads[worker]:  # stale decision: ignores whether MARK won
                    db.execute(MARK, (event,))
                    db.execute(CREDIT, (event,))
            else:
                deliver(db, event)
            timeline.append((balance(one, 'A'), balance(one, 'B')))
        return tuple(timeline)


def expected_timeline(schedule, ids):
    def step(prefix):
        completed = {ids[i] for i, worker in enumerate('12') if prefix.count(worker) == 2}
        return (int('A' in completed), int('B' in completed))
    return tuple(step(schedule[:n]) for n in range(1, 5))


def race():
    required = (('1122', '1212', '1221', '2112', '2121', '2211'), ('AA', 'AB'))
    schedules = tuple(''.join('1' if i in pos else '2' for i in range(4))
                      for pos in combinations(range(4), 2))
    pairs = tuple('A' + letter for letter in 'AB')
    # Keep SQLite outside grid; pass only immutable observations to the comparison.
    observed = {(s, ids): interleave(s, ids) for s in schedules for ids in pairs}
    report = exhaustive((schedules, pairs), required, expected_timeline,
                        lambda s, ids: observed[s, ids])
    duplicates = []
    for schedule in schedules:
        for ids in pairs:
            trace_bad = interleave(schedule, ids, unsafe=True)
            correct = expected_timeline(schedule, ids)
            if trace_bad != correct:
                require(ids == 'AA' and trace_bad[:-1] == correct[:-1] and
                        trace_bad[-1] == (2, 0), (schedule, ids, trace_bad))
                duplicates.append(schedule)
    require(sorted(duplicates) == ['1212', '1221', '2112', '2121'], duplicates)
    return dict(report, duplicates=sorted(duplicates))


def main():
    report = {'rounding': rounding()}
    report['supply'] = supply()
    report['delivery'] = delivery()
    report['race'] = race()
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
