"""Conflict scenarios for appointment booking (PRD §5.3)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.booking.service import ConflictError, create_appointment, find_alternative_slots
from app.db.models import Appointment, Doctor, DoctorSlot, Patient


def _utc(*args, **kwargs):
    return datetime.now(UTC).replace(*args, **kwargs)


@pytest.mark.asyncio
async def test_double_booking_same_slot(async_session):
    doc = Doctor(id=uuid4(), name="Dr A", specialty="Cardiology", languages=["en", "hi"])
    past = _utc(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=1)
    slot = DoctorSlot(
        id=uuid4(),
        doctor_id=doc.id,
        start_ts=past + timedelta(days=2),
        end_ts=past + timedelta(days=2, hours=1),
        status="open",
    )
    p1 = Patient(id=uuid4(), phone="+10001", preferred_language="en")
    p2 = Patient(id=uuid4(), phone="+10002", preferred_language="en")
    async_session.add_all([doc, slot, p1, p2])
    await async_session.commit()

    await create_appointment(async_session, patient_id=p1.id, slot_id=slot.id, reason="x")
    await async_session.commit()

    with pytest.raises(ConflictError) as ei:
        await create_appointment(async_session, patient_id=p2.id, slot_id=slot.id, reason="y")
    assert ei.value.code == "SLOT_TAKEN"
    assert len(ei.value.alternatives) <= 3


@pytest.mark.asyncio
async def test_past_slot(async_session):
    doc = Doctor(id=uuid4(), name="Dr B", specialty="Skin", languages=["en"])
    slot = DoctorSlot(
        id=uuid4(),
        doctor_id=doc.id,
        start_ts=_utc() - timedelta(hours=3),
        end_ts=_utc() - timedelta(hours=2),
        status="open",
    )
    p = Patient(id=uuid4(), phone="+10003", preferred_language="en")
    async_session.add_all([doc, slot, p])
    await async_session.commit()

    with pytest.raises(ConflictError) as ei:
        await create_appointment(async_session, patient_id=p.id, slot_id=slot.id, reason="past")
    assert ei.value.code == "PAST_SLOT"


@pytest.mark.asyncio
async def test_blocked_doctor_slot(async_session):
    doc = Doctor(id=uuid4(), name="Dr C", specialty="Ortho", languages=["en"])
    slot = DoctorSlot(
        id=uuid4(),
        doctor_id=doc.id,
        start_ts=_utc() + timedelta(days=1),
        end_ts=_utc() + timedelta(days=1, hours=1),
        status="blocked",
    )
    p = Patient(id=uuid4(), phone="+10004", preferred_language="en")
    async_session.add_all([doc, slot, p])
    await async_session.commit()

    with pytest.raises(ConflictError) as ei:
        await create_appointment(async_session, patient_id=p.id, slot_id=slot.id, reason="blk")
    assert ei.value.code == "DOCTOR_OFF_DUTY"


@pytest.mark.asyncio
async def test_patient_overlap(async_session):
    doc = Doctor(id=uuid4(), name="Dr D", specialty="GP", languages=["en"])
    s1 = DoctorSlot(
        id=uuid4(),
        doctor_id=doc.id,
        start_ts=_utc() + timedelta(days=2, hours=10),
        end_ts=_utc() + timedelta(days=2, hours=11),
        status="booked",
    )
    s2 = DoctorSlot(
        id=uuid4(),
        doctor_id=doc.id,
        start_ts=_utc() + timedelta(days=2, hours=10, minutes=30),
        end_ts=_utc() + timedelta(days=2, hours=11, minutes=30),
        status="open",
    )
    p = Patient(id=uuid4(), phone="+10005", preferred_language="en")
    async_session.add_all([doc, s1, s2, p])
    await async_session.commit()

    ap = Appointment(
        id=uuid4(),
        patient_id=p.id,
        doctor_id=doc.id,
        slot_id=s1.id,
        status="confirmed",
    )
    async_session.add(ap)
    await async_session.commit()

    with pytest.raises(ConflictError) as ei:
        await create_appointment(async_session, patient_id=p.id, slot_id=s2.id, reason="overlap")
    assert ei.value.code == "PATIENT_HAS_OVERLAP"


@pytest.mark.asyncio
async def test_alternatives_ordered(async_session):
    doc = Doctor(id=uuid4(), name="Dr E", specialty="Neuro", languages=["en"])
    base = _utc() + timedelta(days=5)
    slots = []
    for i in range(5):
        slots.append(
            DoctorSlot(
                id=uuid4(),
                doctor_id=doc.id,
                start_ts=base + timedelta(hours=i * 2),
                end_ts=base + timedelta(hours=i * 2 + 1),
                status="open",
            )
        )
    async_session.add(doc)
    async_session.add_all(slots)
    await async_session.commit()

    alts = await find_alternative_slots(
        async_session,
        doctor_id=doc.id,
        exclude_slot_id=None,
        from_ts=base,
        limit=3,
    )
    assert len(alts) == 3
    assert alts[0].start_ts <= alts[1].start_ts <= alts[2].start_ts
