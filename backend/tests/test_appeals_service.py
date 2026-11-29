import os

os.environ.setdefault('DATABASE_URL', 'sqlite+pysqlite:///:memory:')
os.environ.setdefault('REDIS_URL', 'redis://localhost:6379/0')
os.environ.setdefault('JWT_SECRET', 'test')

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from core.db import metadata
from domain import appeals_service as service
from domain import demo  # noqa: F401  registers tables
from domain.matches_model import matches
from domain.plies_model import plies
from domain.referee_flags_model import referee_flags

VERSION = 'sgd-hinge-441-44-v1'
REVIEWER = {'sub': 'reviewer@demo.test', 'role': 'reviewer'}


@pytest.fixture()
def engine():
    engine = create_engine('sqlite+pysqlite://', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(matches.insert().values(code='G-41', white='澄泉', black='青石',
                                             round_no=4, open=True))
        conn.execute(plies.insert().values(code='MV-32', game='G-41', number=32, gap=8.0,
                                           capture_claim=2, replayed=0, repeat_move=True,
                                           witness=True, adjudicated=False))
    yield engine
    engine.dispose()


@pytest.fixture()
def queue(monkeypatch):
    from domain import appeal_engine
    store = {}

    def submit(user, payload):
        token = f'token-{len(store) + 1}'
        store[token] = payload
        return {'token': token, 'status': 'queued'}

    def result(user, token):
        if token not in store:
            raise HTTPException(404, detail='计算任务不存在或已过期')
        payload = store[token]
        return {'input': payload,
                'result': appeal_engine.evaluate(payload['source'], payload['label'],
                                                 payload['model_version'], payload['items'],
                                                 payload['candidates'], payload['verified'])}

    monkeypatch.setattr(service, 'submit', submit)
    monkeypatch.setattr(service, 'result', result)
    return store


def _transaction(engine):
    from contextlib import contextmanager
    @contextmanager
    def open_tx():
        with engine.begin() as conn:
            yield conn
    return open_tx()


def seed_flag(engine, code='FLAG-44', reason='疑似重复落点', version=VERSION):
    with engine.begin() as conn:
        conn.execute(referee_flags.insert().values(code=code, ply='MV-32', reason=reason,
                                                   holdout=1.0, token=f't-{code}',
                                                   model_version=version))


def open_request(code='AP-44', flag='FLAG-44'):
    from domain.appeals_schemas import OpenAppeal
    return OpenAppeal(code=code, flag=flag, items=['gap', 'capture_claim', 'repeat_move'],
                      candidates={'gap': [12, 20], 'capture_claim': [0, 4],
                                  'repeat_move': [False]})


def test_full_appeal_lifecycle(engine, queue):
    seed_flag(engine)
    with _transaction(engine) as conn:
        opened = service.open_appeal(conn, REVIEWER, open_request())
    assert opened['status'] == 'open'
    assert opened['outcome'] == 'trial'
    first = opened['token']

    with _transaction(engine) as conn:
        applied = service.adopt(conn, REVIEWER, _apply('AP-44', first))
    assert applied['status'] == 'open'
    assert applied['min_changes'] == 1
    # capture 2->0 (repeat stays true) and repeat true->false tie at one changed item;
    # both must be kept.
    assert sorted(c['changed'][0] for c in applied['combinations']) == ['capture_claim',
                                                                       'repeat_move']

    # A reading arrives, superseding the outstanding trial.
    from domain.appeals_schemas import RecordReading
    with _transaction(engine) as conn:
        reading = service.record_reading(conn, REVIEWER, RecordReading(
            code='AP-44', values={'repeat_move': False}, token=first))
    second = reading['token']
    assert reading['revision'] == 2
    assert reading['verified'] == {'repeat_move': False}

    # The stale trial can no longer install its combinations.
    with pytest.raises(HTTPException) as stale:
        with _transaction(engine) as conn:
            service.adopt(conn, REVIEWER, _apply('AP-44', first))
    assert stale.value.status_code == 409

    with _transaction(engine) as conn:
        closed = service.adopt(conn, REVIEWER, _apply('AP-44', second))
    assert closed['status'] == 'closed'
    assert closed['outcome'] == 'actual_changed'
    assert closed['combinations'] is None


def test_verified_value_reaches_closed_on_first_adopt(engine, queue):
    seed_flag(engine)
    with _transaction(engine) as conn:
        service.open_appeal(conn, REVIEWER, open_request())
    from domain.appeals_schemas import RecordReading
    with _transaction(engine) as conn:
        reading = service.record_reading(conn, REVIEWER, RecordReading(
            code='AP-44', values={'repeat_move': False}))
    with _transaction(engine) as conn:
        closed = service.adopt(conn, REVIEWER, _apply('AP-44', reading['token']))
    assert closed['outcome'] == 'actual_changed'


def test_resume_keeps_verified_values(engine, queue):
    seed_flag(engine)
    with _transaction(engine) as conn:
        service.open_appeal(conn, REVIEWER, open_request())
    from domain.appeals_schemas import RecordReading, ResumeAppeal
    with _transaction(engine) as conn:
        service.record_reading(conn, REVIEWER, RecordReading(
            code='AP-44', values={'gap': 12.0}))
    with _transaction(engine) as conn:
        resumed = service.resume(conn, REVIEWER, ResumeAppeal(code='AP-44'))
    assert resumed['verified'] == {'gap': 12.0}
    payload = queue[resumed['token']]
    assert payload['verified'] == {'gap': 12.0}
    assert payload['revision'] == 3


def test_missing_basis_marks_unrecomputable(engine, queue):
    seed_flag(engine, version=None)
    with _transaction(engine) as conn:
        opened = service.open_appeal(conn, REVIEWER, open_request())
    assert opened['status'] == 'unrecomputable'
    assert opened['outcome'] == 'missing_basis'
    assert opened['token'] is None


def test_unknown_version_marks_unrecomputable(engine, queue):
    seed_flag(engine, version='retired-model')
    with _transaction(engine) as conn:
        opened = service.open_appeal(conn, REVIEWER, open_request())
    assert opened['outcome'] == 'missing_basis'


def test_second_appeal_for_flag_is_refused(engine, queue):
    seed_flag(engine)
    with _transaction(engine) as conn:
        service.open_appeal(conn, REVIEWER, open_request())
    with pytest.raises(HTTPException) as conflict:
        with _transaction(engine) as conn:
            from domain.appeals_schemas import OpenAppeal
            service.open_appeal(conn, REVIEWER, OpenAppeal(
                code='AP-45', flag='FLAG-44', items=['repeat_move'],
                candidates={'repeat_move': [False]}))
    assert conflict.value.status_code == 409


def test_closed_appeal_cannot_take_readings(engine, queue):
    seed_flag(engine)
    with _transaction(engine) as conn:
        service.open_appeal(conn, REVIEWER, open_request())
    from domain.appeals_schemas import RecordReading
    with _transaction(engine) as conn:
        reading = service.record_reading(conn, REVIEWER, RecordReading(
            code='AP-44', values={'repeat_move': False}))
    with _transaction(engine) as conn:
        service.adopt(conn, REVIEWER, _apply('AP-44', reading['token']))
    with pytest.raises(HTTPException):
        with _transaction(engine) as conn:
            service.record_reading(conn, REVIEWER, RecordReading(
                code='AP-44', values={'gap': 9.0}))


def _apply(code, token):
    from domain.appeals_schemas import ApplyTrial
    return ApplyTrial(code=code, token=token)
