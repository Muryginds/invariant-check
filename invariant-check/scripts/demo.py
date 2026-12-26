"""Run as a script. Fail if a deliberate bug escapes. Optional --z3 is fail-closed."""
import argparse
from itertools import product
from invariants import grid, prove


def check(label, result, status):
    print(label, result)
    if result['status'] != status:
        raise RuntimeError(f'{label}: expected {status}')


def events():
    histories = [''.join(seq) for n in range(7) for seq in product('ABC', repeat=n)]
    def rule(log):
        return len(set(log))
    def once(log):
        seen = set()
        balance = 0
        for token in log:
            if token not in seen:
                balance += 1
                seen.add(token)
        return balance
    # Independent specification: grow each level from the previous one.
    layer = ['']
    required = layer.copy()
    for _ in range(6):
        layer = [prefix + letter for prefix in layer for letter in ('A', 'B', 'C')]
        required.extend(layer)
    bad = grid([histories], rule, len, declared_axes=[required])
    if bad['status'] != 'FAIL':
        raise RuntimeError(f"coverage or negative control failed: {bad['status']}")
    check('duplicate', bad, 'FAIL')
    out = grid([histories], rule, once, declared_axes=[required])
    check('deduplicated', out, 'EXHAUSTIVE')
    if not out['checked'] == out['declared_total'] == sum(3**i for i in range(7)):
        raise RuntimeError('missing traces')
    check('empty grid', grid([[]], rule, once), 'EMPTY')
    check('wrong alphabet', grid(['ABD'], rule, once, declared_axes=['ABC']),
          'COVERAGE_MISMATCH')


def booking():
    import z3 as z
    a, b, c, d, t = z.Ints('a b c d t')
    args = [a, b, c, d]
    valid = z.And(0 <= a, a < b, b <= 1440, 0 <= c, c < d, d <= 1440)
    shared = z.Exists(t, z.And(a <= t, t < b, c <= t, t < d))
    out = prove(args, valid, z.And(a <= d, c <= b) == shared)
    check('touching endpoints', out, 'FAIL')
    i, j, k, l = [int(out['input'][name]) for name in 'abcd']
    if not (0 <= i < j <= 1440 and 0 <= k < l <= 1440 and (j == k or i == l)):
        raise RuntimeError('witness does not replay')
    check('half-open intervals', prove(args, valid, z.And(a < d, c < b) == shared), 'PROVED_MODEL')
    check('impossible domain', prove(args, z.And(valid, a == b), shared), 'EMPTY')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--z3', action='store_true')
    parser.add_argument('--require-z3', action='store_true',
                        help='fail unless --z3 was given: a run without the solver is not complete')
    options = parser.parse_args()
    if options.require_z3 and not options.z3:
        parser.error('--require-z3 needs --z3: a run without the solver is not complete')
    events()
    if options.z3:
        booking()
    else:
        print('Z3: NOT RUN (pass --z3 to enable)')
    print('Demo OK: intentional failures were detected.')
