"""Per-call resources passed through ``PipelineTask(..., tool_resources=...)``."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.observability.traces import TraceSink


@dataclass
class VoiceToolResources:
    """Shared state for tool handlers and tracing."""

    session: AsyncSession
    trace: TraceSink
    patient_id: str | None
    phone: str
    direction: str  # inbound | outbound
    call_sid: str
    language: str = "en"
    campaign_id: str | None = None
