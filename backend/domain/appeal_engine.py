"""Counterfactual search for disputed flags.

A player may contest a signed flag.  The referee offers candidate values for the
original items of that ply; the engine asks which combinations of those candidates
are able to move the ply out of the flagged category, keeping only the combinations
that touch the fewest items.  It always runs against the exact model version that
produced the flag.  When verified board readings arrive they become fixed inputs,
so a resumed run keeps using what has already been confirmed.

The module is deliberately free of database access: the service layer persists its
inputs and outputs, and the same function is used for the initial trial, for a
re-run after a reading, and for a run after an interruption.
"""

from itertools import product

from domain import learning

ITEMS = learning.FEATURES
MAX_COMBINATIONS = 4096

OPEN = 'open'
CLOSED = 'closed'
UNRECOMPUTABLE = 'unrecomputable'

TRIAL = 'trial'
ACTUAL_CHANGED = 'actual_changed'
NO_CANDIDATE_CHANGES = 'no_candidate_changes'
MISSING_BASIS = 'missing_basis'

DETAILS = {
    TRIAL: '待查项存在能改变分类的最小改动组合',
    ACTUAL_CHANGED: '实读值已能改变分类，结案',
    NO_CANDIDATE_CHANGES: '其余备选均无法改变分类，结案',
    MISSING_BASIS: '缺少当时的算分依据，无法复算',
}


class Rejected(ValueError):
    """The appeal request cannot be scored as supplied."""


def normalise(name, value):
    if name not in ITEMS:
        raise Rejected(f'未知的原件项：{name}')
    if name == 'repeat_move':
        if not isinstance(value, bool):
            raise Rejected('落点重复只能填 true 或 false')
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Rejected(f'{name} 只能填数字')
    if name == 'capture_claim':
        if int(value) != value:
            raise Rejected('提子数必须为整数')
        number = int(value)
        if not 0 <= number <= 50:
            raise Rejected('提子数须在 0 到 50 之间')
        return number
    number = float(value)
    if not 0 <= number <= 3600:
        raise Rejected('棋钟差秒须在 0 到 3600 之间')
    return number


def features(row):
    return {'gap': float(row['gap']), 'capture_claim': int(row['capture_claim']),
            'repeat_move': bool(row['repeat_move'])}


def prepare_items(items):
    if items is None:
        return None
    cleaned = []
    for name in items:
        if name not in ITEMS:
            raise Rejected(f'未知的原件项：{name}')
        if name not in cleaned:
            cleaned.append(name)
    return cleaned


def prepare_candidates(items, candidates):
    candidates = candidates or {}
    for name in candidates:
        if name not in ITEMS:
            raise Rejected(f'未知的原件项：{name}')
        if items is not None and name not in items:
            raise Rejected(f'{name} 不在待查项内')
    normalised = {}
    for name, values in candidates.items():
        if not isinstance(values, (list, tuple)):
            raise Rejected(f'{name} 的备选值须为数组')
        normalised[name] = [normalise(name, value) for value in values]
    return normalised


def prepare_verified(items, actual):
    verified = {}
    for name, value in (actual or {}).items():
        if items is not None and name not in items:
            raise Rejected(f'{name} 不在待查项内')
        verified[name] = normalise(name, value)
    return verified


def resolve_items(items, candidates):
    if items is None:
        return list(candidates) if candidates else list(ITEMS)
    return list(items)


def _same(left, right):
    return type(left) is type(right) and left == right


def _key(value):
    return type(value).__name__, value


def _choices(source, name, candidates):
    seen = set()
    result = []
    for value in [source[name]] + list(candidates.get(name) or []):
        key = _key(value)
        if key not in seen:
            seen.add(key)
            result.append(normalise(name, value))
    return result


def _fixed_vector(source, items, verified):
    fixed = dict(source)
    for name in items:
        if name in verified:
            fixed[name] = verified[name]
    return fixed


def _classify(version, source):
    try:
        labels, _ = learning.classify_with(version, [source])
    except learning.UnknownModel as exc:
        raise Rejected(f'当时的算分模型不可用：{exc}')
    return labels[0]


def _minimal_flips(source, label, version, items, candidates, verified):
    fixed = _fixed_vector(source, items, verified)
    variable = [name for name in items if name not in verified]
    choices = [_choices(source, name, candidates) for name in variable]
    total = 1
    for option in choices:
        total *= len(option)
    if total > MAX_COMBINATIONS:
        raise Rejected('备选组合过多，请缩小待查项或备选值范围')

    batch, changes = [], []
    for combo in (product(*choices) if variable else [()]):
        values = dict(fixed)
        for name, value in zip(variable, combo):
            values[name] = value
        changed = [name for name in variable if not _same(values[name], source[name])]
        batch.append(values)
        changes.append(changed)

    labels, _ = learning.classify_with(version, batch)
    best = None
    winners = []
    for values, changed, predicted in zip(batch, changes, labels):
        if not changed or predicted == label:
            continue
        size = len(changed)
        entry = {'values': {name: values[name] for name in items}, 'changed': changed,
                 'label': predicted}
        if best is None or size < best:
            best = size
            winners = [entry]
        elif size == best:
            winners.append(entry)
    return winners, best


def evaluate(source, label, version, items, candidates, verified):
    """Return the appeal state after scoring ``source`` with ``version``.

    ``verified`` values are fixed; the remaining ``items`` are varied over their
    candidates plus their original value.  Only items under investigation are
    reported, so a reader never sees the untouched originals.
    """
    items = resolve_items(items, candidates)
    if not learning.available(version) or label not in learning.LABELS:
        return {'status': UNRECOMPUTABLE, 'outcome': MISSING_BASIS, 'label': None,
                'min_changes': None, 'combinations': None}
    try:
        original = _classify(version, {name: source[name] for name in ITEMS})
    except Rejected:
        return {'status': UNRECOMPUTABLE, 'outcome': MISSING_BASIS, 'label': None,
                'min_changes': None, 'combinations': None}
    if original != label:
        # The recorded source no longer reproduces the signed label under the
        # recorded model, so the scoring basis for this flag is missing.
        return {'status': UNRECOMPUTABLE, 'outcome': MISSING_BASIS, 'label': None,
                'min_changes': None, 'combinations': None}
    if verified:
        current = _classify(version, _fixed_vector(source, items, verified))
        if current != label:
            return {'status': CLOSED, 'outcome': ACTUAL_CHANGED, 'label': current,
                    'min_changes': None, 'combinations': None}
    winners, minimum = _minimal_flips(source, label, version, items, candidates, verified)
    if not winners:
        current = _classify(version, _fixed_vector(source, items, verified))
        return {'status': CLOSED, 'outcome': NO_CANDIDATE_CHANGES, 'label': current,
                'min_changes': None, 'combinations': None}
    return {'status': OPEN, 'outcome': TRIAL, 'label': label,
            'min_changes': minimum, 'combinations': winners}
