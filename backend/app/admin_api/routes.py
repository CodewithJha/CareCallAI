"""REST API for the Next.js operator dashboard."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CallLog, Campaign, Patient
from app.db.session import get_session

router = APIRouter(prefix="/api", tags=["admin"])


SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.get("/calls")
async def list_calls(
    session: SessionDep,
    active: bool | None = None,
):
    _ = active
    q = select(CallLog).order_by(CallLog.started_at.desc()).limit(50)
    rows = (await session.execute(q)).scalars().all()
    return [
        {
            "id": str(r.id),
            "call_sid": r.call_sid,
            "direction": r.direction,
            "language": r.language,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "ended_at": r.ended_at.isoformat() if r.ended_at else None,
            "active": r.ended_at is None,
        }
        for r in rows
    ]


@router.get("/calls/{call_id}")
async def get_call(call_id: UUID, session: SessionDep):
    row = await session.get(CallLog, call_id)
    if not row:
        return {"error": "not found"}
    return {
        "id": str(row.id),
        "call_sid": row.call_sid,
        "direction": row.direction,
        "language": row.language,
        "transcript": row.transcript,
        "reasoning_trace": row.reasoning_trace,
        "latency_p50_ms": row.latency_p50_ms,
        "latency_p95_ms": row.latency_p95_ms,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
    }


@router.get("/patients")
async def patients(session: SessionDep, q: str | None = None):
    if q:
        stmt = select(Patient).where(Patient.phone.contains(q)).limit(50)
    else:
        stmt = select(Patient).limit(100)
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "id": str(p.id),
            "phone": p.phone,
            "name": p.name,
            "preferred_language": p.preferred_language,
        }
        for p in rows
    ]


class CampaignCreate(BaseModel):
    patient_id: UUID
    kind: Literal["reminder_24h", "followup"]
    scheduled_for: datetime


@router.get("/campaigns")
async def campaigns(session: SessionDep):
    stmt = select(Campaign).order_by(Campaign.scheduled_for.desc())
    rows = (await session.execute(stmt)).scalars().all()
    return [
        {
            "id": str(c.id),
            "patient_id": str(c.patient_id),
            "kind": c.kind,
            "scheduled_for": c.scheduled_for.isoformat(),
            "status": c.status,
            "attempts": c.attempts,
            "last_outcome": c.last_outcome,
        }
        for c in rows
    ]


@router.post("/campaigns")
async def create_campaign(body: CampaignCreate, session: SessionDep):
    c = Campaign(
        patient_id=body.patient_id,
        kind=body.kind,
        scheduled_for=body.scheduled_for,
        status="pending",
    )
    session.add(c)
    await session.commit()
    return {"id": str(c.id)}


@router.get("/health")
async def health(session: SessionDep):
    try:
        await session.execute(select(CallLog).limit(1))
        db_ok = True
    except Exception:
        db_ok = False
    return {"status": "ok", "database": db_ok}


@router.get("/calls/{call_id}/stream")
async def call_stream(call_id: UUID, session: SessionDep):
    """Placeholder SSE — extend with redis pubsub for live traces."""

    async def gen():
        row = await session.get(CallLog, call_id)
        if not row:
            yield "event: error\ndata: not found\n\n"
            return
        yield f"event: snapshot\ndata: {row.reasoning_trace}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
