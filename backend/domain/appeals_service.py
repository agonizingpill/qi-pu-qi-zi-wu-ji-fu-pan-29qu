"""Persistence and queue plumbing for disputed flags.

Every dispatch of the scoring job carries a fresh revision.  A result may only be
adopted when its revision still matches the appeal, so a trial whose reading has
arrived in the meantime can never install its stale combinations.  Verified readings
survive an interruption and are fed back into the next run unchanged.
"""

from sqlalchemy import select

from core.queueing import result, submit
from core.records import get, insert, need, update
from domain import appeal_engine as engine
from domain import learning
from domain.appeals_model import appeals
from domain.matches_model import matches
from domain.plies_model import plies
from domain.referee_flags_model import referee_flags

PUBLIC = ('code', 'flag', 'status', 'outcome', 'detail', 'model_version', 'items',
          'candidates', 'verified', 'revision', 'token', 'min_changes', 'combinations')


def public(row):
    return {name: row.get(name) for name in PUBLIC}


def list_rows(conn):
    query = select(appeals).order_by(appeals.c.code)
    return [public(dict(row)) for row in conn.execute(query).mappings()]


def _dispatch(user, code, revision, flag, row):
    payload = {'operation': 'appeal_trial', 'appeal': code, 'revision': revision,
               'model_version': flag['model_version'], 'label': flag['reason'],
               'source': row['source'], 'items': row['items'],
               'candidates': row['candidates'], 'verified': row['verified']}
    return submit(user, payload)['token']


def _guard(conn, flag):
    ply = get(conn, plies, flag['ply'], lock=True)
    match = get(conn, matches, ply['game'], lock=True)
    need(match['open'] and not ply['adjudicated'], '该手次已封存')
    return ply


def _basis_missing(flag):
    return not learning.available(flag['model_version']) or flag['reason'] not in learning.LABELS


def open_appeal(conn, user, data):
    flag = get(conn, referee_flags, data.flag, lock=True)
    ply = _guard(conn, flag)
    exists = conn.execute(select(appeals.c.code).where(appeals.c.flag == data.flag)).first()
    need(exists is None, '该签条已有申诉记录')

    items = engine.prepare_items(data.items)
    candidates = engine.prepare_candidates(items, data.candidates)
    record = {'code': data.code, 'flag': data.flag, 'model_version': flag['model_version'],
              'source': engine.features(ply), 'items': items, 'candidates': candidates,
              'verified': {}, 'revision': 1, 'token': None, 'min_changes': None,
              'combinations': None}

    if _basis_missing(flag):
        record.update(status=engine.UNRECOMPUTABLE, outcome=engine.MISSING_BASIS,
                      detail=engine.DETAILS[engine.MISSING_BASIS])
    else:
        record['token'] = _dispatch(user, data.code, 1, flag, record)
        record.update(status=engine.OPEN, outcome=engine.TRIAL, detail='试算排队中')
    insert(conn, appeals, **record)
    return public(record)


def adopt(conn, user, data):
    row = get(conn, appeals, data.code, lock=True)
    need(row['status'] == engine.OPEN, '该申诉已结案或无法复算')
    outcome = result(user, data.token)
    payload = outcome['input']
    need(payload.get('operation') == 'appeal_trial' and payload.get('appeal') == data.code,
         '计算号不属于该申诉')
    need(payload.get('revision') == row['revision'], '实读值已到，旧试算组合不再采用')
    verdict = outcome['result']
    need(verdict.get('status') in (engine.OPEN, engine.CLOSED, engine.UNRECOMPUTABLE),
         '计算结果无效')
    detail = engine.DETAILS.get(verdict.get('outcome'), verdict.get('outcome'))
    return public(update(conn, appeals, data.code, status=verdict['status'],
                         outcome=verdict['outcome'], detail=detail,
                         min_changes=verdict.get('min_changes'),
                         combinations=verdict.get('combinations')))


def record_reading(conn, user, data):
    row = get(conn, appeals, data.code, lock=True)
    need(row['status'] == engine.OPEN, '该申诉无需再报实读值')
    verified = dict(row['verified'])
    verified.update(engine.prepare_verified(row['items'], data.values))
    revision = row['revision'] + 1
    flag = get(conn, referee_flags, row['flag'])
    next_row = dict(row, verified=verified)
    token = _dispatch(user, data.code, revision, flag, next_row)
    updated = update(conn, appeals, data.code, verified=verified, revision=revision,
                     token=token, status=engine.OPEN, outcome='recompute',
                     detail='实读值已到，重算中', min_changes=None, combinations=None)
    payload = public(updated)
    payload['superseded'] = data.token
    return payload


def resume(conn, user, data):
    row = get(conn, appeals, data.code, lock=True)
    need(row['status'] == engine.OPEN, '该申诉已结案或无法复算')
    flag = get(conn, referee_flags, row['flag'])
    revision = row['revision'] + 1
    token = _dispatch(user, data.code, revision, flag, row)
    return public(update(conn, appeals, data.code, revision=revision, token=token,
                         outcome=engine.TRIAL, detail='已恢复排队重算',
                         min_changes=None, combinations=None))
