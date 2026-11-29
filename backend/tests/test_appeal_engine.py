from domain import appeal_engine as engine


def _f(**kw):
    base = {'gap': 8.0, 'capture_claim': 2, 'repeat_move': True}
    base.update(kw)
    return base


def test_trial_finds_minimal_single_item_flip():
    # Base source is 疑似重复落点.  Only the repeat flag can move it in one item
    # (true -> false turns it into 核对提子); gap must not be needed.
    verdict = engine.evaluate(_f(), '疑似重复落点', 'sgd-hinge-441-44-v1',
                              ['gap', 'capture_claim', 'repeat_move'],
                              {'gap': [12, 20], 'capture_claim': [4, 5],
                               'repeat_move': [False]}, {})
    assert verdict['status'] == 'open'
    assert verdict['min_changes'] == 1
    assert {c['changed'][0] for c in verdict['combinations']} == {'repeat_move'}
    assert all(c['values']['repeat_move'] is False for c in verdict['combinations'])


def test_ties_are_all_kept():
    # Both capture 0 and repeat false reach 正常 in one change from 疑似重复落点?
    # repeat false -> 核对提子; capture 0 keeps repeat true -> 正常.  Both single changes.
    verdict = engine.evaluate(_f(), '疑似重复落点', 'sgd-hinge-441-44-v1',
                              ['capture_claim', 'repeat_move'],
                              {'capture_claim': [0], 'repeat_move': [False]}, {})
    assert verdict['min_changes'] == 1
    changed = sorted(c['changed'][0] for c in verdict['combinations'])
    assert changed == ['capture_claim', 'repeat_move']


def test_only_pending_items_are_searched():
    # Item not under investigation is untouched even though other values would flip it.
    verdict = engine.evaluate(_f(), '疑似重复落点', 'sgd-hinge-441-44-v1',
                              ['gap'], {'gap': [12, 20]}, {})
    assert verdict['status'] == 'closed'
    assert verdict['outcome'] == engine.NO_CANDIDATE_CHANGES


def test_verified_value_that_flips_closes_immediately():
    verdict = engine.evaluate(_f(), '疑似重复落点', 'sgd-hinge-441-44-v1',
                              ['capture_claim', 'repeat_move'], {},
                              {'repeat_move': False})
    assert verdict['status'] == 'closed'
    assert verdict['outcome'] == engine.ACTUAL_CHANGED
    assert verdict['label'] == '核对提子'


def test_verified_values_are_fixed_and_rest_still_searched():
    verdict = engine.evaluate(_f(), '疑似重复落点', 'sgd-hinge-441-44-v1',
                              ['capture_claim', 'repeat_move'],
                              {'capture_claim': [0]},
                              {'repeat_move': True})
    assert verdict['status'] == 'open'
    assert verdict['min_changes'] == 1
    assert all(c['changed'] == ['capture_claim'] for c in verdict['combinations'])


def test_no_remaining_candidates_closes():
    verdict = engine.evaluate(_f(), '疑似重复落点', 'sgd-hinge-441-44-v1',
                              ['capture_claim', 'repeat_move'],
                              {'capture_claim': [5]},
                              {'repeat_move': True})
    assert verdict['status'] == 'closed'
    assert verdict['outcome'] == engine.NO_CANDIDATE_CHANGES


def test_unknown_model_is_unrecomputable():
    verdict = engine.evaluate(_f(), '疑似重复落点', 'other-model',
                              ['repeat_move'], {'repeat_move': [False]}, {})
    assert verdict['status'] == 'unrecomputable'
    assert verdict['outcome'] == engine.MISSING_BASIS


def test_unknown_label_is_unrecomputable():
    verdict = engine.evaluate(_f(), '历史上的标签', 'sgd-hinge-441-44-v1',
                              ['repeat_move'], {'repeat_move': [False]}, {})
    assert verdict['status'] == 'unrecomputable'


def test_label_not_reproduced_from_source_is_unrecomputable():
    # Source classifies as 疑似重复落点; a signed label of 正常 cannot be reproduced,
    # so the scoring basis is missing rather than silently recomputed.
    verdict = engine.evaluate(_f(), '正常', 'sgd-hinge-441-44-v1',
                              ['repeat_move'], {'repeat_move': [False]}, {})
    assert verdict['status'] == 'unrecomputable'
    assert verdict['outcome'] == engine.MISSING_BASIS


def test_values_are_normalised_and_typed():
    assert engine.normalise('gap', 12) == 12.0
    assert isinstance(engine.normalise('gap', 12), float)
    assert engine.normalise('capture_claim', 3.0) == 3
    assert engine.normalise('repeat_move', False) is False
    for bad in [('gap', True), ('capture_claim', 2.5), ('repeat_move', 1), ('unknown', 1)]:
        try:
            engine.normalise(*bad)
        except engine.Rejected:
            continue
        raise AssertionError(bad)
