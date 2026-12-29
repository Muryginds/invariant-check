"""Offline helpers for normalized review records, not an authorization check."""


def readings(rows):
    """Use immutable event identity to remove storage copies, not repeat reads."""
    seen, previous, roles = {}, {}, set()
    for row in rows:
        process, event, role, window, topic, digest, visible = row
        identity = process, event
        if identity in seen:
            if seen[identity] != row:
                raise ValueError('conflicting copies')
            continue
        seen[identity] = row
        key = process, role, topic
        last = previous.get(key)
        if not digest or window is None or visible is not True:
            kind = 'unknown'
        elif last is None:
            kind = 'new process' if (role, topic) in roles else 'first'
        elif last[0] != digest:
            kind = 'changed'
        elif last[1] != window:
            kind = 'restore'
        else:
            kind = 'repeat'
        if kind != 'unknown':
            previous[key] = digest, window
            roles.add((role, topic))
        yield role, kind


def complete(required, current, previous):
    """Necessary coverage only. Supply prior evidence only for an authorized delta."""
    return bool(required) and all(
        digest and current.get(path, previous.get(path)) == digest
        for path, digest in required.items())
