"""Small, local checks on pure functions with immutable inputs. No eval or external I/O."""
import time
from contextvars import ContextVar
from decimal import Decimal
from itertools import islice, product
from math import isfinite, prod


def _axis_key(value):
    """Keep Python's True, 1, 1.0 and signed zero distinct, even in tuples."""
    kind = type(value)
    if kind is tuple:
        return tuple, tuple(map(_axis_key, value))
    if kind is float and isfinite(value):
        return float, value.hex()
    if value is None or kind in (bool, int, str, bytes):
        return kind, value
    raise TypeError('unsupported coverage value')


def _checked_axes(axes, declared, limit, result):
    """Validate the exact pools that product will consume, not a second iteration."""
    sizes = tuple(map(len, axes))
    required = tuple(map(len, declared))
    result.update(total=prod(sizes) if sizes else 0,
                  declared_total=prod(required) if required else 0)
    if len(sizes) != len(required):
        result.update(status='COVERAGE_MISMATCH', reason='axis count')
        return
    for i, (actual, wanted) in enumerate(zip(sizes, required)):
        if actual != wanted:
            result.update(status='COVERAGE_MISMATCH', reason='axis size',
                          axis=i, supplied_size=actual, declared_size=wanted)
            return
    if not result['total'] or result['total'] > limit:
        return axes  # grid handles these cases without reading the pools
    pools = []
    for i, size in enumerate(sizes):
        supplied = tuple(islice(axes[i], size + 1))
        expected = tuple(islice(declared[i], size + 1))
        if len(supplied) != size or len(expected) != size:
            result.update(status='COVERAGE_MISMATCH', axis=i, reason='axis length changed')
            return
        wanted = set(map(_axis_key, expected))
        if len(wanted) != size:
            result.update(status='COVERAGE_MISMATCH', axis=i, reason='duplicate in declaration')
            return
        for value in supplied:
            key = _axis_key(value)
            if key not in wanted:
                result.update(status='COVERAGE_MISMATCH', axis=i, reason='unexpected or repeated value')
                return
            wanted.remove(key)
        pools.append(supplied)
    return pools


def _stop(axes, total, limit, result):
    if not axes or not total:
        return dict(result, status='EMPTY')
    if total > limit:
        return dict(result, status='UNKNOWN', reason='grid exceeds limit')
    return None


def _prepare_declared(axes, declared, limit):
    result = dict(count=0, checked=0)
    try:
        pools = _checked_axes(tuple(axes), tuple(declared), limit, result)
        if 'status' in result:
            return None, result
        stop = _stop(pools, result['total'], limit, result)
        return (None, stop) if stop is not None else (pools, result)
    except Exception as exc:
        return None, dict(result, status='ERROR', stage='coverage', reason=repr(exc))


def grid(axes, reference, candidate, *, limit=100000, declared_axes=None):
    """Exhaust supplied axes; optionally check against an independent contract."""
    if type(limit) is not int or limit < 1:
        raise ValueError('positive integer limit required')
    if declared_axes is None:
        try:
            axes = tuple(axes)
            result = dict(total=prod(map(len, axes)), count=0)
        except Exception as exc:
            return dict(count=0, status='ERROR', stage='coverage', reason=repr(exc))
    else:
        axes, result = _prepare_declared(axes, declared_axes, limit)
        if axes is None:
            return result
    out = _compare_grid(axes, reference, candidate, limit, result)
    if declared_axes is not None:
        out['checked'] = out['count'] + int(out['status'] == 'FAIL')
    return out


def _items(expected, actual):
    """Pair up the contents of two same-type containers; None when shapes differ."""
    if len(expected) != len(actual):
        return None
    if isinstance(expected, (tuple, list)):
        return list(zip(expected, actual))
    own = {key: key for key in actual}  # the equal key may have another type
    if any(key not in own for key in expected):
        return None
    pairs = [(key, own[key]) for key in expected]
    if isinstance(expected, dict):
        pairs += [(value, actual[key]) for key, value in expected.items()]
    return pairs


def _verdict(expected, actual):
    """None when equal, ERROR when both sides are NaN (no verdict), else FAIL.

    Built-in containers are compared item by item under the same rules.
    """
    if type(actual) is not type(expected):
        return 'FAIL'
    if isinstance(expected, (tuple, list, dict, set, frozenset)):
        pairs = _items(expected, actual)
        found = {'FAIL'} if pairs is None else {_verdict(*pair) for pair in pairs}
        for verdict in ('FAIL', 'ERROR'):
            if verdict in found:
                return verdict
    if type(expected) is Decimal and (expected.is_nan() or actual.is_nan()):
        return 'ERROR' if expected.is_nan() and actual.is_nan() else 'FAIL'
    if actual != expected:
        both_nan = type(expected) is float and expected != expected and actual != actual
        return 'ERROR' if both_nan else 'FAIL'
    return None


def _compare_grid(axes, reference, candidate, limit, result):
    total = result['total']
    stop = _stop(axes, total, limit, result)
    if stop is not None:
        return stop
    try:
        combinations = product(*axes)  # reads the pools eagerly
    except Exception as exc:
        return dict(result, status='ERROR', stage='coverage', reason=repr(exc))
    for args in combinations:
        stage = 'reference'
        try:
            expected = reference(*args)
            stage = 'candidate'
            actual = candidate(*args)
            stage = 'comparison'
            verdict = _verdict(expected, actual)
            if verdict == 'ERROR':
                return dict(result, status='ERROR', input=args, stage=stage, reason='NaN from both sides')
            if verdict:
                return dict(result, status='FAIL', input=args, expected=expected, actual=actual)
        except (Exception, SystemExit) as exc:
            return dict(result, status='ERROR', input=args, stage=stage, reason=repr(exc))
        result['count'] += 1
    return dict(result, status='EXHAUSTIVE' if result['count'] == total else 'UNKNOWN')


def probe(cases, reference, candidate, *, budget=16):
    """Check a bounded prefix. One case = one argument (possibly a tuple).

    Never certifies exhaustion. Supply meaningful regressions and boundaries first.
    Count is the number of preceding matches, not a coverage guarantee.
    """
    if type(budget) is not int or budget < 1:
        raise ValueError('positive integer budget required')
    result = dict(count=0, budget=budget)
    stage = 'cases'
    try:
        stream = iter(cases)
        for _ in range(budget):
            stage = 'cases'
            try:
                case = next(stream)
            except StopIteration:
                break
            stage = 'reference'
            expected = reference(case)
            stage = 'candidate'
            actual = candidate(case)
            stage = 'comparison'
            verdict = _verdict(expected, actual)
            if verdict == 'ERROR':
                return dict(result, status='ERROR', input=(case,), stage=stage, reason='NaN from both sides')
            if verdict:
                return dict(result, status='FAIL', input=(case,), expected=expected, actual=actual)
            result['count'] += 1
    except (Exception, SystemExit) as exc:
        if stage != 'cases':
            result['input'] = (case,)
        return dict(result, status='ERROR', stage=stage, reason=repr(exc))
    return dict(result, status='SAMPLE' if result['count'] else 'EMPTY')


def _python_value(z3, value):
    if z3.is_true(value):
        return True
    if z3.is_false(value):
        return False
    if z3.is_int_value(value):
        return value.as_long()
    if z3.is_rational_value(value):
        return value.as_fraction()
    return None


def prove(inputs, domain, claim, *, timeout_ms=5000, typed=False):
    """Check a model; optionally add exact positional witnesses."""
    if type(typed) is not bool:
        raise ValueError('typed must be bool')
    import z3
    inputs = tuple(inputs)
    if not z3.is_bool(domain) or not z3.is_bool(claim):
        raise ValueError('domain and claim must be symbolic Z3 Boolean expressions')
    def named(x):
        return z3.is_const(x) and x.decl().kind() == z3.Z3_OP_UNINTERPRETED
    if not inputs or not all(named(x) for x in inputs) or len(set(map(str, inputs))) != len(inputs):
        raise ValueError('list distinct named input constants')
    if any(term.ctx != domain.ctx for term in (claim, *inputs)):
        raise ValueError('inputs, domain and claim must share a Z3 context')
    seen, pending = set(), [domain, claim]
    while pending:
        term = pending.pop()
        if term.get_id() in seen:
            continue
        seen.add(term.get_id())
        if named(term) and not any(term.eq(x) for x in inputs):
            raise ValueError(f'free constant missing from inputs: {term}')
        pending.extend(term.children())
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 600000:
        raise ValueError('set a finite positive timeout in milliseconds (max 600000)')
    solver = z3.Solver(ctx=domain.ctx)
    solver.set(timeout=timeout_ms)
    solver.add(domain)

    def record(field, model):
        raw = tuple(model.eval(x, model_completion=True) for x in inputs)
        result[field] = {str(x): str(v) for x, v in zip(inputs, raw)}
        if typed:
            args = tuple(_python_value(z3, v) for v in raw)
            result['typed_' + field] = None if any(v is None for v in args) else args

    result = dict(version=z3.get_version_string(), timeout_ms=timeout_ms)
    for phase in ('domain', 'counterexample'):
        status = solver.check()
        if status == z3.unknown:
            return dict(result, status='UNKNOWN', phase=phase, reason=solver.reason_unknown())
        if status == z3.unsat:
            return dict(result, status='EMPTY' if phase == 'domain' else 'PROVED_MODEL')
        model = solver.model()
        if phase == 'counterexample':
            record('input', model)
            return dict(result, status='FAIL', model=str(model))
        record('witness', model)
        # A true implication does not show that the guarded case can occur.
        if z3.is_implies(claim):
            guard = claim.arg(0)
            reachable = solver.check(guard)
            if reachable == z3.unknown:
                return dict(result, status='UNKNOWN', phase='guard', reason=solver.reason_unknown())
            if reachable == z3.unsat:
                return dict(result, status='UNREACHABLE', guard=str(guard))
            record('guard_witness', solver.model())
        solver.add(z3.Not(claim))


def replay_counterexample(result, fn, *, valid):
    """Run trusted code once on positional arguments from a trusted prove result."""
    from fractions import Fraction
    args = result.get('typed_input')
    raw = result.get('input')
    if (result.get('status') != 'FAIL' or type(raw) is not dict or
            type(args) is not tuple or not args or len(args) != len(raw) or
            any(type(x) not in (int, bool, Fraction) for x in args)):
        raise ValueError('expected a supported typed counterexample')
    if valid(args) is not True:
        raise ValueError('counterexample outside implementation domain')
    return fn(*args)


def challenge(rule, control, mutant, *, axes, declared_axes, limit=100000):
    """Compare a pure control and a known defect against one boolean rule."""
    if type(limit) is not int or limit < 1:
        raise ValueError('positive integer limit required')
    pools, meta = _prepare_declared(axes, declared_axes, limit)
    if pools is None:
        return dict(meta, phase='coverage')

    def evaluate(fn):
        def holds(*xs):
            answer = rule(*xs, fn(*xs))
            if type(answer) is not bool:
                raise TypeError('rule must return bool')
            return answer
        r = grid(pools, lambda *xs: True, holds, limit=limit)
        return dict(r, declared_total=meta['declared_total'],
                    checked=r['count'] + int(r['status'] == 'FAIL'))

    good = evaluate(control)
    if good['status'] != 'EXHAUSTIVE':
        status = 'INVALID_CONTROL' if good['status'] == 'FAIL' else good['status']
        return dict(good, phase='control', status=status)
    bad = evaluate(mutant)
    status = {'FAIL': 'DETECTED', 'EXHAUSTIVE': 'SURVIVED'}.get(bad['status'], bad['status'])
    return dict(bad, phase='mutant', status=status, control_checked=good['checked'])


def _deletions(t):
    for i in range(len(t)):
        yield t[:i] + t[i+1:]


def _integer_moves(t):
    for i, n in enumerate(t):
        if n:
            sign = 1 if n > 0 else -1
            for m in dict.fromkeys((0, abs(n) // 2, abs(n) - 1)):
                yield t[:i] + (sign * m,) + t[i+1:]


def _reduce(start, failure_id, valid, budget, moves, field):
    if type(budget) is not int or budget < 2:
        raise ValueError('budget >= 2 required')
    best, calls, key = start, 0, None

    def result(status):
        return {'status': status, field: best, 'id': key, 'calls': calls}

    def run(value, required=False):
        nonlocal calls
        calls += 1
        allowed = valid(value)
        if type(allowed) is not bool or (required and not allowed):
            raise ValueError('invalid case or predicate')
        tag = failure_id(value) if allowed else None
        if tag is not None and (type(tag) is not str or not tag):
            raise ValueError('expected a nonempty failure ID or None')
        return tag

    try:
        key = run(best, required=True)
        if key is None:
            return result('NO_FAILURE')
        if run(best) != key:
            return result('UNSTABLE')
        candidates = iter(moves(best))
        candidate = next(candidates, None)
        if calls == budget:
            return result('PARTIAL' if candidate is not None else 'UNCHANGED')
        while candidate is not None and calls < budget - 1:
            if run(candidate) == key:
                best = candidate
                candidates = iter(moves(best))
            candidate = next(candidates, None)
        if run(best) != key:
            return result('UNSTABLE')
        if candidate is not None:
            return result('PARTIAL')
        return result('UNCHANGED' if best is start else 'REDUCED')
    except (Exception, SystemExit) as exc:
        return dict(result('ERROR'), reason=repr(exc))


def reduce_trace(trace, failure_id, *, valid, budget=64):
    """Remove events preserving a stable failure ID. Count validation attempts too."""
    if type(trace) is not tuple:
        raise ValueError('tuple trace and budget >= 2 required')
    return _reduce(trace, failure_id, valid, budget, _deletions, 'trace')


def reduce_args(args, failure_id, *, valid, budget=64):
    """Shrink a nonempty tuple of exact integers; never change arity."""
    if type(args) is not tuple or not args or any(type(x) is not int for x in args):
        raise ValueError('expected a nonempty integer tuple')
    return _reduce(args, failure_id, valid, budget, _integer_moves, 'input')


def decision_card(result, *, detailed=False):
    """Project a trusted result, without the input, exception or solver model."""
    keys = ('status', 'phase', 'stage', 'checked', 'declared_total', 'checks')
    out = {k: result[k] for k in keys if k in result}
    n = out.get('declared_total')
    out['complete'] = (out.get('status') == 'EXHAUSTIVE' and
                       out.get('phase', 'full') == 'full' and
                       type(n) is int and n > 0 and out.get('checked') == n)
    if 'replay_error' in result:
        out['warnings'] = ['replay_error']
    if detailed:
        out.setdefault('warnings', [])
        metrics = ('count', 'checked', 'total', 'declared_total', 'checks')
        out['coverage'] = {k: result[k] for k in metrics if k in result}
        verdict, action = {
            'FAIL': ('violation', 'reproduce'),
            'PROVED_MODEL': ('model_only', 'check_implementation'),
            'EXHAUSTIVE': ('supplied_only', 'declare_domain'),
            'SAMPLE': ('inconclusive', 'expand_coverage'),
            'COVERAGE_MISMATCH': ('inconclusive', 'fix_coverage'),
            'ERROR': ('inconclusive', 'inspect_error'),
        }.get(out.get('status'), ('inconclusive', 'inspect_status'))
        if out['complete']:
            verdict, action = 'exhaustive', 'report_scope'
        out.update(verdict=verdict, next_action=action)
    return out


_review_state = ContextVar('review_state', default=None)


def review_chain(initial, step, *, timeout_ms):
    """Allow at most three synchronous passes on one question, including the first.

    step(basis_id, remaining_ms) returns a new decision-relevant basis ID or None.
    Caller supplies stable IDs and must bound blocking work independently. This
    cooperative deadline cannot interrupt a callback. STOP is not a verdict.

    Nesting is detected in this execution context only. A fresh context can
    start its own chain. A copy of the active context inherits the guard but
    does not report nesting back. Coordinate threads and tasks externally.
    """
    if _review_state.get() is not None:
        _review_state.set('nested')
        return dict(status='NESTED', calls=0)
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 600000:
        raise ValueError('timeout_ms must be an integer from 1 to 600000')
    if type(initial) is not str or not initial.strip() or not callable(step):
        raise ValueError('expected a nonempty basis ID and callable step')
    deadline = time.monotonic_ns() + timeout_ms * 1_000_000
    key, seen = initial, set()
    for calls in range(3):
        seen.add(key)
        remaining_ms = (deadline - time.monotonic_ns()) // 1_000_000
        if remaining_ms < 1:
            return dict(status='TIMEOUT', calls=calls)
        token = _review_state.set('active')
        try:
            key = step(key, remaining_ms)
            if _review_state.get() == 'nested':
                return dict(status='NESTED', calls=calls + 1)
        except Exception:
            return dict(status='ERROR', calls=calls + 1)
        finally:
            _review_state.reset(token)
        if time.monotonic_ns() >= deadline:
            return dict(status='TIMEOUT', calls=calls + 1)
        if key is None:
            return dict(status='STOP', calls=calls + 1)
        if type(key) is not str or not key.strip():
            return dict(status='ERROR', calls=calls + 1)
        if key in seen:
            return dict(status='REPEAT', calls=calls + 1)
    return dict(status='LIMIT', calls=3)
