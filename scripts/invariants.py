"""Small, local checks on pure functions with immutable inputs. No eval or external I/O."""
from itertools import product
from math import prod


def grid(axes, reference, candidate, *, limit=100000):
    """Exhaust only the supplied finite indexable axes. Compare scalar results strictly."""
    axes = tuple(axes)
    total = prod(map(len, axes))
    result = dict(total=total, count=0)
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
