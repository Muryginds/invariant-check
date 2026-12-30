"""One synthetic route and repeat. Input is post-reveal, externally judged data."""
from collections import defaultdict
from itertools import permutations
import re
from eval_pairs import digest
from trigger_protocol import _contrast


def freeze(plan, rows):
    return digest([plan, sorted(rows, key=lambda r: (r['task'], r['mode']))])


def _costs(attempts):
    keys = ('input', 'output', 'cache', 'run_ms', 'wait_ms', 'engine_ms', 'judge_tokens')
    samples = {k: [] for k in keys}
    for row in attempts:
        usage = row.get('usage', {})
        for k in keys:
            v = usage.get(k)
            if v is None:
                continue
            if type(v) is not int or v < 0:
                raise ValueError('bad reading')
            if k == 'input':
                flag = usage.get('included')
                cache = usage.get('cache')
                if type(flag) is not bool or cache is None:
                    continue
                if flag and cache > v:
                    raise ValueError('cache exceeds total')
                if not flag:
                    v += cache
            samples[k].append(v)
    return dict(known={k: sum(v) for k,v in samples.items()},
                usage={k: sum(v) if v and len(v) == len(attempts) else None for k,v in samples.items()},
                samples={k: sorted(v) for k,v in samples.items()}, attempts=len(attempts))


def _effects(triples):
    out = {}
    for i, label in enumerate(('AB', 'BC')):
        result = _contrast(triples, i)
        result['new'] = {k: t[i+1][2] for k,t in triples.items() if None not in t
                         and t[i+1][2] and t[i+1][2] != t[i][2]}
        out[label] = result
    return out


def report(plan, rows, pin):
    tasks = plan['tasks']
    if (freeze(plan, rows) != pin or not tasks or not plan['route']
            or type(plan['repeat']) is not int or plan['repeat'] < 1
            or not all(re.fullmatch('[a-f0-9]{64}', h) for h in [plan['rubric'], plan['version']])):
        raise ValueError('invalid series')
    stamps = digest(plan)
    index, pairs, missing, orders = {}, defaultdict(list), {}, defaultdict(dict)
    triples, alt = {}, {}
    for row in rows:
        k, m = row['task'], row['mode']
        if k not in tasks or m not in ('A','B','C') or row['plan'] != stamps or (k,m) in index:
            raise ValueError('foreign or duplicate attempt')
        index[k,m] = row
    for k,(sha,order,kind,pair) in sorted(tasks.items()):
        if (not re.fullmatch('[a-f0-9]{64}',sha) or tuple(order) not in permutations('ABC')
                or kind not in ('defect','control')):
            raise ValueError('bad condition')
        if pair:
            pairs[pair].append(k)
        triples[k], alt[k] = [], []
        for m in 'ABC':
            r = index.get((k,m))
            value = other = None
            if r is None or r['reason']:
                missing[k+m] = r['reason'] if r is not None else 'absent'
            else:
                value = other = (r['correct'], r['evidence'], r['error'])
                if (type(value[0]) is not bool or type(value[1]) is not bool
                        or not isinstance(value[2], str) or r['dispute'] not in ('','title')
                        or (value[0] and value[2] in ('miss','alarm'))
                        or (not value[0] and value[2] != {'defect':'miss','control':'alarm'}[kind])):
                    raise ValueError('invalid judgment')
                if r['dispute'] == 'title':
                    other = (value[0], True, value[2])
            triples[k].append(value)
            alt[k].append(other)
        orders[order][k] = triples[k]
    complete = {k:t for k,t in triples.items() if None not in t}
    incomplete = sorted(p for p, ks in pairs.items() if len(ks) != 2 or not set(ks) <= complete.keys()
                        or {tasks[k][2] for k in ks} != {'defect', 'control'})
    rates, components = {}, {}
    for i,m in enumerate('ABC'):
        components[m] = [sum(t[i][j] for t in complete.values()) for j in (0,1)]
        rates[m] = {}
        for error, kind in [('miss','defect'), ('alarm','control')]:
            group = [t[i] for k,t in complete.items() if tasks[k][2] == kind]
            rates[m][error] = (sum(x[2] == error for x in group),len(group)) if group else None
    def gated(data):
        summary = _effects(data)
        grouped = {o: _effects({k:data[k] for k in group}) for o,group in orders.items()}
        for label, result in summary.items():
            if incomplete:
                result['decision'] = 'blocked'
            elif result['decision'] == 'candidate' and any(
                    v[label]['decision'] == 'worse' for v in grouped.values()):
                result['decision'] = 'fragile'
        return summary, grouped

    summary, by_order = gated(triples)
    return dict(summary, **_costs(rows), by_mode={m:_costs([r for r in rows if r['mode']==m]) for m in 'ABC'},
                missing=missing, incomplete_pairs=incomplete, rates=rates, components=components,
                alternative=gated(alt)[0], by_order=by_order, pin=pin, scope='synthetic only')