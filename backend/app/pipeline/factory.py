"""Assembles the Pipecat voice pipeline (Twilio WebSocket + Groq + Edge-TTS)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket
from loguru import logger
from pipecat.adapters.schemas.direct_function import DirectFunctionWrapper
from pipecat.adapters.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.runner.utils import parse_telephony_websocket
from pipecat.serializers.twilio import TwilioFrameSerializer
from pipecat.services.groq.llm import GroqLLMService
from pipecat.services.groq.stt import GroqSTTService
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tool_handlers import TOOL_FUNCTIONS
from app.booking.service import get_or_create_patient
from app.config import get_settings
from app.db.models import CallLog, Patient
from app.db.session import async_session_factory
from app.memory.session_redis import SessionStore
from app.observability.traces import TraceSink
from app.pipeline.edge_tts import EdgeTTSService
from app.pipeline.resources import VoiceToolResources

VOICE_FOR_LANG = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "ta": "ta-IN-PallaviNeural",
}


async def run_twilio_voice_pipeline(
    websocket: WebSocket,
    *,
    direction: str,
    campaign_id: str | None,
    from_phone: str,
    session_store: SessionStore | None,
) -> None:
    """Run until the Twilio Media Stream disconnects."""
    settings = get_settings()
    await websocket.accept()

    if not settings.groq_api_key:
        logger.error("GROQ_API_KEY is not set — cannot run voice pipeline.")
        await websocket.close(code=4401)
        return

    transport_type, call_data = await parse_telephony_websocket(websocket)
    if transport_type != "twilio":
        logger.error(f"Unsupported transport {transport_type}")
        await websocket.close()
        return

    stream_sid = call_data.get("stream_id") or ""
    call_sid = call_data.get("call_id") or ""
    body = call_data.get("body") or {}
    phone = body.get("from_phone") or from_phone or body.get("From") or ""
    effective_direction = body.get("direction") or direction
    effective_campaign = body.get("campaign_id") or campaign_id

    trace = TraceSink()
    session: AsyncSession = async_session_factory()
    patient_id: str | None = None
    language = "en"
    call_uuid = uuid.uuid4()

    try:
        if phone:
            patient = await get_or_create_patient(session, phone)
            patient_id = str(patient.id)
            language = (patient.preferred_language or "en")[:2]
            if language not in VOICE_FOR_LANG:
                language = "en"
            await session.commit()

        extra_ctx = ""
        if patient_id:
            prev = await session.execute(select(Patient).where(Patient.id == uuid.UUID(patient_id)))
            p = prev.scalar_one_or_none()
            if p:
                extra_ctx = (
                    f"Patient id {patient_id}. Preferred language: {p.preferred_language}. "
                    f"Name on file: {p.name or 'unknown'}.\n"
                )
        if effective_campaign:
            extra_ctx += (
                "This is an outbound campaign call. "
                f"Campaign id {effective_campaign}. Greet briefly and state the purpose first.\n"
            )

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT + "\n" + extra_ctx},
        ]

        schemas = [DirectFunctionWrapper(f).to_function_schema() for f in TOOL_FUNCTIONS]
        tools = ToolsSchema(schemas)
        context = LLMContext(messages, tools)

        stt = GroqSTTService(
            api_key=settings.groq_api_key or None,
            settings=GroqSTTService.Settings(model="whisper-large-v3-turbo"),
        )

        llm = GroqLLMService(
            api_key=settings.groq_api_key,
            settings=GroqLLMService.Settings(
                model="llama-3.3-70b-versatile",
            ),
        )
        for fn in TOOL_FUNCTIONS:
            llm.register_direct_function(fn)

        tts = EdgeTTSService(
            voice=VOICE_FOR_LANG.get(language, VOICE_FOR_LANG["en"]),
            sample_rate=24000,
        )

        user_turn_params = LLMUserAggregatorParams(
            vad_analyzer=SileroVADAnalyzer(),
            user_turn_strategies=UserTurnStrategies(),
        )
        context_agg = LLMContextAggregatorPair(context, user_params=user_turn_params)

        params = FastAPIWebsocketParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            audio_in_sample_rate=16000,
            audio_out_sample_rate=24000,
            add_wav_header=False,
            serializer=TwilioFrameSerializer(
                stream_sid=stream_sid,
                call_sid=call_sid,
                account_sid=settings.twilio_account_sid,
                auth_token=settings.twilio_auth_token,
            ),
        )
        transport = FastAPIWebsocketTransport(websocket=websocket, params=params)

        pipeline = Pipeline(
            [
                transport.input(),
                stt,
                context_agg.user(),
                llm,
                tts,
                transport.output(),
                context_agg.assistant(),
            ]
        )

        tool_resources = VoiceToolResources(
            session=session,
            trace=trace,
            patient_id=patient_id,
            phone=phone,
            direction=effective_direction,
            call_sid=call_sid,
            language=language,
            campaign_id=effective_campaign,
        )

        task = PipelineTask(
            pipeline,
            params=PipelineParams(
                audio_in_sample_rate=16000,
                audio_out_sample_rate=24000,
                enable_metrics=True,
                enable_usage_metrics=True,
            ),
            tool_resources=tool_resources,
            enable_rtvi=False,
            conversation_id=call_sid or str(call_uuid),
        )

        log_row = CallLog(
            id=call_uuid,
            call_sid=call_sid or str(call_uuid),
            patient_id=uuid.UUID(patient_id) if patient_id else None,
            direction=effective_direction,
            language=language,
            campaign_id=uuid.UUID(str(effective_campaign)) if effective_campaign else None,
            reasoning_trace=[],
        )
        session.add(log_row)
        await session.commit()

        runner = PipelineRunner(handle_sigint=False)
        await runner.run(task)

    except Exception as e:
        logger.exception(f"Voice pipeline error: {e}")
    finally:
        sid_key = call_sid or str(call_uuid)
        await session.close()

        async with async_session_factory() as s2:
            row = await s2.execute(select(CallLog).where(CallLog.call_sid == sid_key))
            cl = row.scalar_one_or_none()
            if cl:
                cl.ended_at = datetime.now(UTC)
                cl.reasoning_trace = trace.entries
                await s2.commit()

        if session_store and sid_key:
            await session_store.merge(
                sid_key,
                {"trace": trace.entries, "updated_at": datetime.now(UTC).isoformat()},
            )


def twilio_ws_url(host: str) -> str:
    """Build wss URL for Twilio Stream (host should be public ngrok host without scheme)."""
    if host.startswith("http"):
        host = host.split("://", 1)[-1]
    return f"wss://{host.rstrip('/')}/twilio/media-stream"
