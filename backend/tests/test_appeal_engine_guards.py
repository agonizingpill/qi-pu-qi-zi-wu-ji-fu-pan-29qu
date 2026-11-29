from domain import appeal_engine as engine

VERSION = 'sgd-hinge-441-44-v1'


def fake(labels):
    """Feed deterministic labels in order, ignoring features."""
    queue = list(labels)
    return lambda: queue.pop(0) if queue else None


def test_normalise_rejects_bool_for_numbers():
    import pytest
    with pytest.raises(engine.Rejected):
        engine.normalise('gap', True)


def test_prepare_candidates_requires_investigated_item():
    import pytest
    with pytest.raises(engine.Rejected):
        engine.prepare_candidates(['gap'], {'capture_claim': [0]})


def test_prepare_verified_requires_investigated_item():
    import pytest
    with pytest.raises(engine.Rejected):
        engine.prepare_verified(['gap'], {'capture_claim': 0})


def test_combination_guard():
    import pytest
    with pytest.raises(engine.Rejected):
        engine._minimal_flips({'gap': 8.0, 'capture_claim': 2, 'repeat_move': True},
                              '疑似重复落点', VERSION, ['gap', 'capture_claim', 'repeat_move'],
                              {'gap': [x / 2 for x in range(100)],
                               'capture_claim': list(range(50)),
                               'repeat_move': [False]}, {})
