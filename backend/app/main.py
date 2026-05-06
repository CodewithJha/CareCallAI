"""FastAPI entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.admin_api.routes import router as admin_router
from app.config import get_settings
from app.db.session import init_db
from app.telephony.routes import router as twilio_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    sched = None
    try:
        from app.campaigns.scheduler import start_campaign_scheduler

        sched = start_campaign_scheduler()
    except Exception:
        pass
    yield
    if sched:
        sched.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app = FastAPI(title="Voice Clinical Agent", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(twilio_router)
    app.include_router(admin_router)
    return app


app = create_app()
