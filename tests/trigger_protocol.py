"""Synthetic design checks only. No transport or model client."""
from itertools import permutations, product
from eval_pairs import digest, inventory


def schedule():
    root = 'c98123fdf57b038826cd0fb728d17a7ea1f94a6310840f29dfb3d269b4d8f8cb'
    tasks = inventory()
    plan = []
    for task, (i, order) in product(('engine:Q', 'reason:L1'), enumerate(permutations('ABC'))):
        for mode in order:
            plan.append(dict(mode=mode, session=len(plan), repeat=i+1, task=task,
                             prompt=digest(tasks[task]), engine=task == 'engine:Q',
                             load=None if mode == 'A' else root, mandatory=mode == 'C',
                             model='fixture', route='offline', tools='same sandbox', limit=100))
    return plan


def validate(rows, pin):
    if digest(rows) != pin or digest(rows) != digest(schedule()):
        raise ValueError('schedule mismatch')


def signs(events):
    rule = 'rule' in events
    ran = True if 'run' in events else None
    verified = rule and ('proof' in events or (ran is True and 'checked' in events))
    return 'read' in events, rule, ran, verified


def compare(results, left, plan, pin):
    validate(plan, pin)
    slots = {(r['task'], r['repeat']) for r in plan}
    if not results.keys() <= slots:
        raise ValueError('unplanned triple')
    rows = {k:results.get(k, (None,)*3) for k in slots}
    out = _contrast(rows, left, grouped=True)
    out['by_order'] = {i:_contrast({k:v for k,v in rows.items() if k[1] == i}, left)
                       for i in range(1,7)}
    if out['decision'] == 'candidate' and any(v['decision']=='worse' for v in out['by_order'].values()):
        out['decision'] = 'fragile'
    return out


def _contrast(rows, left, grouped=False):
    if left not in (0, 1) or not rows:
        raise ValueError('empty plan or invalid contrast')
    scores, missing, risks, effects = [0]*3, [], {}, {}
    for task, triple in sorted(rows.items()):
        if len(triple) != 3:
            raise ValueError('expected three slots')
        if None in triple:
            missing.append(task)
            continue
        points = []
        for i, (correct, evidence, error) in enumerate(triple):
            if type(correct) is not bool or type(evidence) is not bool or not isinstance(error, str):
                raise ValueError('invalid judgment')
            if error in ('miss', 'alarm') and correct:
                raise ValueError('inconsistent judgment')
            points.append(int(correct and evidence))
            scores[i] += points[-1]
        new = triple[left+1][2]
        if new in ('miss', 'alarm') and triple[left][2] != new:
            risks[task] = new
        group = task[0] if grouped else task
        effects[group] = effects.get(group,0) + points[left+1] - points[left]
    delta = sum(effects.values())
    without = {k: delta - v for k, v in effects.items()}
    if risks or missing:
        decision = 'blocked'
    elif delta <= 0:
        decision = 'tie' if not delta else 'worse'
    else:
        decision = 'candidate' if min(without.values()) > 0 else 'fragile'
    return dict(scores=scores, missing=missing, risks=risks, decision=decision,
                without=without, full=len(rows)-len(missing), planned=len(rows))
