from fastapi import APIRouter, Depends

from core.auth import actor, allow
from core.audit import record
from core.db import transaction
from domain import appeals_service as service
from domain.appeals_schemas import ApplyTrial, OpenAppeal, RecordReading, ResumeAppeal

router = APIRouter()


@router.get('/appeals')
def list_appeals(user=Depends(actor)):
    with transaction() as conn:
        return service.list_rows(conn)


@router.post('/appeals/open')
def open_appeal(data: OpenAppeal, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.open_appeal(conn, user, data)
        record(conn, user, 'appeals.open')
        return output


@router.post('/appeals/apply-trial')
def apply_trial(data: ApplyTrial, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.adopt(conn, user, data)
        record(conn, user, 'appeals.apply_trial')
        return output


@router.post('/appeals/record-reading')
def record_reading(data: RecordReading, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.record_reading(conn, user, data)
        record(conn, user, 'appeals.record_reading')
        return output


@router.post('/appeals/resume')
def resume(data: ResumeAppeal, user=Depends(actor)):
    allow(user, ('reviewer',))
    with transaction() as conn:
        output = service.resume(conn, user, data)
        record(conn, user, 'appeals.resume')
        return output
