"""LLM tool implementations (DirectFunctions — must call ``result_callback``)."""

import json
from datetime import datetime
from uuid import UUID

from pipecat.services.llm_service import FunctionCallParams
from sqlalchemy import select

from app.booking import service as booking
from app.booking.service import ConflictError
from app.db.models import Appointment, Doctor, DoctorSlot, Patient
from app.memory import semantic as semantic_memory
from app.pipeline.resources import VoiceToolResources


def _resources(params: FunctionCallParams) -> VoiceToolResources:
    return params.tool_resources  # type: ignore[return-value]


async def list_specialties(params: FunctionCallParams) -> None:
    """Return distinct medical specialties available at the clinic."""
    r = _resources(params)
    session = r.session
    rows = await session.execute(select(Doctor.specialty).distinct())
    specs = [x[0] for x in rows.all()]
    await params.result_callback(json.dumps({"specialties": specs}))


async def find_doctors(params: FunctionCallParams, specialty: str) -> None:
    """Find doctors by specialty name."""
    r = _resources(params)
    q = select(Doctor).where(Doctor.specialty.ilike(f"%{specialty}%"))
    rows = (await r.session.execute(q)).scalars().all()
    out = [
        {
            "id": str(d.id),
            "name": d.name,
            "specialty": d.specialty,
            "languages": d.languages,
        }
        for d in rows
    ]
    r.trace.log_tool("find_doctors", {"specialty": specialty}, json.dumps(out))
    await params.result_callback(json.dumps({"doctors": out}))


async def find_available_slots(
    params: FunctionCallParams,
    doctor_id: str,
    from_iso: str,
    to_iso: str,
) -> None:
    """List open appointment slots for a doctor between two ISO8601 datetimes."""
    r = _resources(params)
    did = UUID(doctor_id)
    start = datetime.fromisoformat(from_iso.replace("Z", "+00:00"))
    end = datetime.fromisoformat(to_iso.replace("Z", "+00:00"))
    q = (
        select(DoctorSlot)
        .where(
            DoctorSlot.doctor_id == did,
            DoctorSlot.status == "open",
            DoctorSlot.start_ts >= start,
            DoctorSlot.start_ts < end,
        )
        .order_by(DoctorSlot.start_ts)
    )
    slots = (await r.session.execute(q)).scalars().all()
    out = [
        {
            "slot_id": str(s.id),
            "start_ts": s.start_ts.isoformat(),
            "end_ts": s.end_ts.isoformat(),
        }
        for s in slots
    ]
    r.trace.log_tool(
        "find_available_slots",
        {"doctor_id": doctor_id, "from_iso": from_iso, "to_iso": to_iso},
        json.dumps(out),
    )
    await params.result_callback(json.dumps({"slots": out}))


async def create_booking(
    params: FunctionCallParams, slot_id: str, reason: str | None = None
) -> None:
    """Book an appointment for the current caller into an open slot."""
    r = _resources(params)
    session = r.session
    patient_id = r.patient_id
    if not patient_id:
        await params.result_callback(json.dumps({"error": "Patient not identified yet."}))
        return
    try:
        appt = await booking.create_appointment(
            session,
            patient_id=UUID(patient_id),
            slot_id=UUID(slot_id),
            reason=reason,
            source=r.direction,
        )
        await session.commit()
        payload = {"appointment_id": str(appt.id), "status": appt.status}
        r.trace.log_tool("create_booking", {"slot_id": slot_id}, json.dumps(payload))
        await params.result_callback(json.dumps(payload))
    except ConflictError as e:
        await session.rollback()
        r.trace.log_tool("create_booking", {"slot_id": slot_id}, e.message)
        await params.result_callback(
            json.dumps({"error": e.code, "message": e.message, "alternatives": e.alternatives})
        )


async def reschedule_booking(
    params: FunctionCallParams, appointment_id: str, new_slot_id: str
) -> None:
    """Move an existing confirmed appointment to another open slot (atomic)."""
    r = _resources(params)
    session = r.session
    try:
        appt = await booking.reschedule_appointment(
            session,
            appointment_id=UUID(appointment_id),
            new_slot_id=UUID(new_slot_id),
        )
        await session.commit()
        payload = {"appointment_id": str(appt.id), "slot_id": str(appt.slot_id)}
        r.trace.log_tool(
            "reschedule_booking",
            {"appointment_id": appointment_id},
            json.dumps(payload),
        )
        await params.result_callback(json.dumps(payload))
    except ConflictError as e:
        await session.rollback()
        await params.result_callback(
            json.dumps({"error": e.code, "message": e.message, "alternatives": e.alternatives})
        )


async def cancel_booking(params: FunctionCallParams, appointment_id: str) -> None:
    """Cancel an appointment and release the slot."""
    r = _resources(params)
    session = r.session
    try:
        await booking.cancel_appointment(session, appointment_id=UUID(appointment_id))
        await session.commit()
        r.trace.log_tool("cancel_booking", {"appointment_id": appointment_id}, "ok")
        await params.result_callback(json.dumps({"status": "cancelled"}))
    except ConflictError as e:
        await session.rollback()
        await params.result_callback(json.dumps({"error": e.code, "message": e.message}))


async def my_appointments(params: FunctionCallParams) -> None:
    """Return confirmed appointments for the current patient."""
    r = _resources(params)
    if not r.patient_id:
        await params.result_callback(json.dumps({"appointments": []}))
        return
    q = (
        select(Appointment, Doctor, DoctorSlot)
        .join(Doctor, Appointment.doctor_id == Doctor.id)
        .join(DoctorSlot, Appointment.slot_id == DoctorSlot.id)
        .where(Appointment.patient_id == UUID(r.patient_id), Appointment.status == "confirmed")
    )
    rows = (await r.session.execute(q)).all()
    out = []
    for appt, doc, slot in rows:
        out.append(
            {
                "appointment_id": str(appt.id),
                "doctor": doc.name,
                "specialty": doc.specialty,
                "start_ts": slot.start_ts.isoformat(),
                "end_ts": slot.end_ts.isoformat(),
            }
        )
    await params.result_callback(json.dumps({"appointments": out}))


async def set_preferred_language(params: FunctionCallParams, language: str) -> None:
    """Persist caller language preference: one of en, hi, ta."""
    r = _resources(params)
    lang = language.lower()[:2]
    if lang not in {"en", "hi", "ta"}:
        await params.result_callback(json.dumps({"error": "unsupported language"}))
        return
    r.language = lang
    if r.patient_id:
        p = await r.session.get(Patient, UUID(r.patient_id))
        if p:
            p.preferred_language = lang
            await r.session.commit()
    await params.result_callback(json.dumps({"language": lang}))


async def recall_context(params: FunctionCallParams, query: str) -> None:
    """Semantic recall from past visit summaries (requires vector DB + Gemini embeddings)."""
    r = _resources(params)
    if not r.patient_id:
        await params.result_callback(json.dumps({"snippets": []}))
        return
    vec = await semantic_memory.embed_text(query)
    if not vec:
        await params.result_callback(json.dumps({"snippets": [], "note": "embeddings unavailable"}))
        return
    hits = await semantic_memory.vector_query(vector=vec, top_k=3)
    snippets = [h.get("metadata", {}) for h in hits]
    await params.result_callback(json.dumps({"snippets": snippets}))


TOOL_FUNCTIONS = [
    list_specialties,
    find_doctors,
    find_available_slots,
    create_booking,
    reschedule_booking,
    cancel_booking,
    my_appointments,
    set_preferred_language,
    recall_context,
]
