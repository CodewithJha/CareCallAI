"""APScheduler tick: dispatch pending outbound Twilio calls."""

from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger
from sqlalchemy import select
from twilio.rest import Client

from app.config import get_settings
from app.db.models import Campaign, Patient
from app.db.session import async_session_factory


def start_campaign_scheduler() -> AsyncIOScheduler:
    settings = get_settings()
    sched = AsyncIOScheduler()

    async def tick():
        if not settings.twilio_account_sid or not settings.twilio_auth_token:
            return
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        now = datetime.now(UTC)
        async with async_session_factory() as session:
            q = await session.execute(
                select(Campaign).where(
                    Campaign.status == "pending",
                    Campaign.scheduled_for <= now,
                ).limit(10)
            )
            camps = q.scalars().all()
            for c in camps:
                patient = await session.get(Patient, c.patient_id)
                if not patient:
                    continue
                voice_url = (
                    f"{settings.public_url.rstrip('/')}/twilio/outbound-voice"
                    f"?campaign_id={c.id}"
                )
                try:
                    client.calls.create(
                        to=patient.phone,
                        from_=settings.twilio_phone_number,
                        url=voice_url,
                        method="POST",
                    )
                    c.status = "calling"
                    c.attempts += 1
                    logger.info(f"Outbound campaign call started for campaign {c.id}")
                except Exception as e:
                    logger.warning(f"Outbound call failed: {e}")
                    c.last_outcome = str(e)
            await session.commit()

    sched.add_job(tick, "interval", minutes=1, id="campaigns", max_instances=1)
    sched.start()
    return sched
