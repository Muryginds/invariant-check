"""Small, local checks on pure functions with immutable inputs. No eval or external I/O."""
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


def grid(axes, reference, candidate, *, limit=100000, declared_axes=None):
    """Exhaust supplied axes; optionally check them against an independent contract."""
    if declared_axes is None:
        axes = tuple(axes)
        result = dict(total=prod(map(len, axes)), count=0)
    else:
        result = dict(count=0, checked=0)
        try:
            axes = _checked_axes(tuple(axes), tuple(declared_axes), limit, result)
        except Exception as exc:
            return dict(result, status='ERROR', stage='coverage', reason=repr(exc))
        if 'status' in result:
            return result
    out = _compare_grid(axes, reference, candidate, limit, result)
    if declared_axes is not None:
        out['checked'] = out['count'] + int(out['status'] == 'FAIL')
    return out


def _compare_grid(axes, reference, candidate, limit, result):
    total = result['total']
    if not axes or not total:
        return dict(result, status='EMPTY')
    if total > limit:
        return dict(result, status='UNKNOWN', reason='grid exceeds limit')
    for args in product(*axes):
        stage = 'reference'
        try:
            expected = reference(*args)
            stage = 'candidate'
            actual = candidate(*args)
            stage = 'comparison'
            if type(actual) is not type(expected) or actual != expected:
                return dict(result, status='FAIL', input=args, expected=expected, actual=actual)
        except Exception as exc:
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
            if type(actual) is not type(expected) or actual != expected:
                return dict(result, status='FAIL', input=(case,), expected=expected, actual=actual)
            result['count'] += 1
    except Exception as exc:
        if stage != 'cases':
            result['input'] = (case,)
        return dict(result, status='ERROR', stage=stage, reason=repr(exc))
    return dict(result, status='SAMPLE' if result['count'] else 'EMPTY')


def prove(inputs, domain, claim, *, timeout_ms=5000):
    """Check satisfiability first, then seek a model of domain AND NOT claim."""
    import z3
    inputs = tuple(inputs)
    if not z3.is_bool(domain) or not z3.is_bool(claim):
        raise ValueError('domain and claim must be symbolic Z3 Boolean expressions')
    def named(x):
        return z3.is_const(x) and x.decl().kind() == z3.Z3_OP_UNINTERPRETED
    if not inputs or not all(named(x) for x in inputs) or len(set(map(str, inputs))) != len(inputs):
        raise ValueError('list distinct named input constants')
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
    solver = z3.Solver()
    solver.set(timeout=timeout_ms)
    solver.add(domain)
    result = dict(version=z3.get_version_string(), timeout_ms=timeout_ms)
    for phase in ('domain', 'counterexample'):
        status = solver.check()
        if status == z3.unknown:
            return dict(result, status='UNKNOWN', phase=phase, reason=solver.reason_unknown())
        if status == z3.unsat:
            return dict(result, status='EMPTY' if phase == 'domain' else 'PROVED_MODEL')
        model = solver.model()
        values = {str(x): str(model.eval(x, model_completion=True)) for x in inputs}
        if phase == 'counterexample':
            return dict(result, status='FAIL', input=values, model=str(model))
        result['witness'] = values
        # A true implication does not show that the guarded case can occur.
        if z3.is_implies(claim):
            guard = claim.arg(0)
            reachable = solver.check(guard)
            if reachable == z3.unknown:
                return dict(result, status='UNKNOWN', phase='guard', reason=solver.reason_unknown())
            if reachable == z3.unsat:
                return dict(result, status='UNREACHABLE', guard=str(guard))
            example = solver.model()
            result['guard_witness'] = {str(x): str(example.eval(x, model_completion=True)) for x in inputs}
        solver.add(z3.Not(claim))
