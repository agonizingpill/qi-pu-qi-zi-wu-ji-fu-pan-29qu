def test_worker_run_dispatches_appeal_job():
    from core import worker
    payload = {'operation': 'appeal_trial', 'appeal': 'AP-1', 'revision': 1,
               'model_version': 'sgd-hinge-441-44-v1', 'label': '疑似重复落点',
               'source': {'gap': 8.0, 'capture_claim': 2, 'repeat_move': True},
               'items': ['repeat_move'], 'candidates': {'repeat_move': [False]},
               'verified': {}}
    verdict = worker.run(payload)
    assert verdict['status'] == 'open'
    assert verdict['min_changes'] == 1


def test_worker_run_falls_back_to_legacy_calculate():
    from core import worker
    result = worker.run({'source': {'gap': 8, 'capture_claim': 2, 'repeat_move': True}})
    assert result['label'] == '疑似重复落点'
    assert result['model_version'] == 'sgd-hinge-441-44-v1'
