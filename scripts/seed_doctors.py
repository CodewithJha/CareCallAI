#!/usr/bin/env python3
"""Seed doctors and two weeks of hourly slots (run against Postgres from repo root)."""

import asyncio
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import delete

from app.db.models import Doctor, DoctorSlot
from app.db.session import async_session_factory, init_db


async def main():
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/voiceagent",
    )
    await init_db()
    async with async_session_factory() as session:
        await session.execute(delete(DoctorSlot))
        await session.execute(delete(Doctor))
        await session.commit()

        doctors = [
            Doctor(
                id=uuid4(),
                name="Dr. Priya Nair",
                specialty="Cardiology",
                languages=["en", "hi", "ta"],
            ),
            Doctor(
                id=uuid4(),
                name="Dr. Rahul Mehta",
                specialty="Dermatology",
                languages=["en", "hi"],
            ),
            Doctor(
                id=uuid4(),
                name="Dr. Anitha Kumar",
                specialty="Orthopedics",
                languages=["en", "ta"],
            ),
            Doctor(
                id=uuid4(),
                name="Dr. Vikram Singh",
                specialty="General Medicine",
                languages=["en", "hi"],
            ),
            Doctor(
                id=uuid4(),
                name="Dr. Lakshmi Iyer",
                specialty="Pediatrics",
                languages=["en", "hi", "ta"],
            ),
        ]
        session.add_all(doctors)
        await session.flush()

        start = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
        if start < datetime.now(timezone.utc):
            start += timedelta(days=1)

        for doc in doctors:
            for day in range(14):
                day_start = start + timedelta(days=day)
                for hour in range(9, 17):
                    slot_start = day_start + timedelta(hours=hour - 9)
                    slot_end = slot_start + timedelta(minutes=45)
                    session.add(
                        DoctorSlot(
                            id=uuid4(),
                            doctor_id=doc.id,
                            start_ts=slot_start,
                            end_ts=slot_end,
                            status="open",
                        )
                    )
        await session.commit()
        print(f"Seeded {len(doctors)} doctors and slots.")


if __name__ == "__main__":
    asyncio.run(main())
