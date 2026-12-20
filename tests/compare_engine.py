from inspect import signature
from pathlib import Path
from statistics import median
from timeit import repeat
import tracemalloc
import ic_replay as m
import invariants as ic

root = Path.cwd() / 'invariant-check' / 'scripts'
assert __debug__ and all(Path(x.__file__).resolve().parent == root for x in (m, ic))
strict = 'declared_domain' in signature(m.check).parameters
spec = {'declared_domain': range(4)} if strict else {}
for values in [(0, 1, 2, 2), (0, 1, 2, 3)]:
    r = m.check([0, 1], int, lambda n: n if n != 3 else 0, domain=values, **spec)
    print(values, r)
    assert r['status'] == ('FAIL' if values[-1] == 3 else
                           'COVERAGE_MISMATCH' if strict else 'EXHAUSTIVE')
for mode in (['legacy', 'strict'] if strict else ['legacy']):
    args = {'declared_domain': range(40000)} if mode == 'strict' else {}
    def bench():
        r = m.check([0, 1], abs, abs, domain=range(40000), **args)
        assert r['status'] == 'EXHAUSTIVE' and r['checks'] == 40002
    bench()
    times = repeat(bench, number=1, repeat=25)
    tracemalloc.start()
    bench()
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    print(mode, 'median_ms', round(median(times)*1000, 3), 'peak_bytes', peak)
