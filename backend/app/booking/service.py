"""Appointment booking with transactional conflict handling."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Appointment, DoctorSlot, Patient


@dataclass
class ConflictError(Exception):
    code: str
    message: str
    alternatives: list[dict]


def _utcnow() -> datetime:
    return datetime.now(UTC)


async def find_alternative_slots(
    session: AsyncSession,
    *,
    doctor_id: UUID,
    exclude_slot_id: UUID | None,
    from_ts: datetime,
    limit: int = 3,
) -> list[DoctorSlot]:
    """Return nearest open slots for the same doctor."""
    q = (
        select(DoctorSlot)
        .where(
            DoctorSlot.doctor_id == doctor_id,
            DoctorSlot.status == "open",
            DoctorSlot.start_ts > _utcnow(),
            DoctorSlot.start_ts >= from_ts,
        )
        .order_by(DoctorSlot.start_ts)
        .limit(limit + 4)
    )
    rows = (await session.execute(q)).scalars().all()
    out: list[DoctorSlot] = []
    for s in rows:
        if exclude_slot_id and s.id == exclude_slot_id:
            continue
        out.append(s)
        if len(out) >= limit:
            break
    return out


async def create_appointment(
    session: AsyncSession,
    *,
    patient_id: UUID,
    slot_id: UUID,
    reason: str | None,
    source: str = "inbound",
) -> Appointment:
    slot = await session.get(DoctorSlot, slot_id)
    if not slot:
        raise ConflictError("INVALID_SLOT", "Slot not found", [])

    now = _utcnow()
    if slot.start_ts < now:
        alts = await find_alternative_slots(
            session,
            doctor_id=slot.doctor_id,
            exclude_slot_id=None,
            from_ts=now,
        )
        raise ConflictError(
            "PAST_SLOT",
            "That time is in the past.",
            _serialize_slots(alts),
        )

    if slot.status == "blocked":
        alts = await find_alternative_slots(
            session,
            doctor_id=slot.doctor_id,
            exclude_slot_id=slot_id,
            from_ts=now,
        )
        raise ConflictError(
            "DOCTOR_OFF_DUTY",
            "The doctor is not available then.",
            _serialize_slots(alts),
        )

    if slot.status != "open":
        alts = await find_alternative_slots(
            session,
            doctor_id=slot.doctor_id,
            exclude_slot_id=slot_id,
            from_ts=now,
        )
        raise ConflictError(
            "SLOT_TAKEN",
            "That slot is no longer available.",
            _serialize_slots(alts),
        )

    overlap = await session.execute(
        select(Appointment).where(
            Appointment.patient_id == patient_id,
            Appointment.status == "confirmed",
        )
    )
    for appt in overlap.scalars():
        oslot = await session.get(DoctorSlot, appt.slot_id)
        if not oslot:
            continue
        # Interval overlap: [s,e) overlaps [os,oe)
        if slot.start_ts < oslot.end_ts and oslot.start_ts < slot.end_ts:
            alts = await find_alternative_slots(
                session,
                doctor_id=slot.doctor_id,
                exclude_slot_id=slot_id,
                from_ts=now,
            )
            raise ConflictError(
                "PATIENT_HAS_OVERLAP",
                "You already have an appointment overlapping that time.",
                _serialize_slots(alts),
            )

    slot.status = "booked"
    appt = Appointment(
        patient_id=patient_id,
        doctor_id=slot.doctor_id,
        slot_id=slot.id,
        reason=reason,
        status="confirmed",
        source=source,
    )
    session.add(appt)
    await session.flush()
    return appt


async def reschedule_appointment(
    session: AsyncSession,
    *,
    appointment_id: UUID,
    new_slot_id: UUID,
) -> Appointment:
    appt = await session.get(Appointment, appointment_id)
    if not appt or appt.status != "confirmed":
        raise ConflictError("INVALID_APPOINTMENT", "Appointment not active.", [])

    old_slot = await session.get(DoctorSlot, appt.slot_id)
    new_slot = await session.get(DoctorSlot, new_slot_id)
    if not new_slot:
        raise ConflictError("INVALID_SLOT", "New slot not found.", [])

    now = _utcnow()
    if new_slot.start_ts < now:
        alts = await find_alternative_slots(
            session, doctor_id=new_slot.doctor_id, exclude_slot_id=None, from_ts=now
        )
        raise ConflictError("PAST_SLOT", "New time is in the past.", _serialize_slots(alts))

    if new_slot.status != "open":
        alts = await find_alternative_slots(
            session, doctor_id=new_slot.doctor_id, exclude_slot_id=new_slot_id, from_ts=now
        )
        raise ConflictError(
            "SLOT_TAKEN",
            "Requested slot unavailable.",
            _serialize_slots(alts),
        )

    assert old_slot is not None
    old_slot.status = "open"
    new_slot.status = "booked"
    appt.slot_id = new_slot.id
    appt.doctor_id = new_slot.doctor_id
    await session.flush()
    return appt


async def cancel_appointment(session: AsyncSession, *, appointment_id: UUID) -> None:
    appt = await session.get(Appointment, appointment_id)
    if not appt:
        raise ConflictError("INVALID_APPOINTMENT", "Appointment not found.", [])
    slot = await session.get(DoctorSlot, appt.slot_id)
    if slot:
        slot.status = "open"
    appt.status = "cancelled"
    await session.flush()


def _serialize_slots(slots: list[DoctorSlot]) -> list[dict]:
    return [
        {
            "slot_id": str(s.id),
            "start_ts": s.start_ts.isoformat(),
            "end_ts": s.end_ts.isoformat(),
            "doctor_id": str(s.doctor_id),
        }
        for s in slots
    ]


async def get_or_create_patient(
    session: AsyncSession,
    phone: str,
    name: str | None = None,
) -> Patient:
    r = await session.execute(select(Patient).where(Patient.phone == phone))
    p = r.scalar_one_or_none()
    if p:
        p.last_seen_at = _utcnow()
        return p
    p = Patient(phone=phone, name=name, preferred_language="en", last_seen_at=_utcnow())
    session.add(p)
    await session.flush()
    return p
