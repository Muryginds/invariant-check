"""Finite worksheet, not a runtime dispatcher."""


scenarios = {
    'engine:Q': (True, True, True, True, set()),
    'engine:D': (True, False, True, True, {'repeat'}, 'journal'),
    'engine:N': (False, False, True, True, {'money'}, 'amount'),
    'engine:R': (True, False, True, True, {'repeat'}, 'requirements'),
    'engine:U': (True, False, True, False, set()),
}
for ids, feature, risk in [('01 09','amount',{'money'}), ('02 07','manifest',set()),
                           ('03 08','journal',{'repeat'}), ('04 12','interface',set()),
                           ('05 10','replay',set()), ('06 11','steps',set())]:
    for n in ids.split():
        scenarios['V'+n] = (feature=='steps', True, True, True, risk, feature)


def obligations(universal, small, visible, budget, risks, feature=None):
    checks = {'witness'} | risks
    checks.update({'amount': {'rounding'}, 'manifest': {'inventory'}, 'journal': {'restart'},
                   'requirements': {'no-code','restart'}, 'interface': {'observed'},
                   'replay': {'identity'}}.get(feature, set()))
    if risks:
        checks.add('no sampling alone')
    if universal and small:
        checks.add('cover')
    if universal and not small:
        checks.add('proof or limits')
    if not (visible and budget):
        checks.add('incomplete')
    return checks


def universal(domain, values, cap, predicate):
    allowed = {(type(n), n) for n in domain}
    if not allowed or len(allowed) != len(domain) or cap < 0:
        return 'unknown'
    seen = set()
    valid = True
    for n in values[:cap]:
        item = (type(n), n)
        if item not in allowed or item in seen:
            valid = False
            continue
        seen.add(item)
        outcome = predicate(n)
        if outcome is False:
            return 'refuted'
        valid = valid and outcome is True
    return 'full' if valid and seen == allowed else 'unknown'
