"""Twilio Voice webhooks and Media Streams WebSocket."""

from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse

from app.config import get_settings
from app.memory.session_redis import SessionStore
from app.pipeline.factory import run_twilio_voice_pipeline, twilio_ws_url

router = APIRouter(tags=["twilio"])


def _session_store() -> SessionStore | None:
    try:
        return SessionStore(get_settings().redis_url)
    except Exception:
        return None


@router.post("/twilio/inbound-voice")
async def inbound_voice(request: Request):
    """Twilio Voice webhook — bridges caller audio to our Pipecat websocket."""
    settings = get_settings()
    form = await request.form()
    from_phone = str(form.get("From") or "")
    public = settings.public_url.replace("https://", "").replace("http://", "").split("/")[0]
    wss = twilio_ws_url(public)

    vr = VoiceResponse()
    connect = vr.connect()
    stream = connect.stream(url=wss)
    if from_phone:
        stream.parameter(name="from_phone", value=from_phone)
    stream.parameter(name="direction", value="inbound")
    return Response(content=str(vr), media_type="application/xml")


@router.post("/twilio/outbound-voice")
async def outbound_voice(request: Request):
    """TwiML for outbound campaign calls (``campaign_id`` in query string on this URL)."""
    settings = get_settings()
    form = await request.form()
    from_phone = str(form.get("From") or "")
    campaign_id = request.query_params.get("campaign_id") or ""
    public = settings.public_url.replace("https://", "").replace("http://", "").split("/")[0]
    wss = twilio_ws_url(public)

    vr = VoiceResponse()
    connect = vr.connect()
    stream = connect.stream(url=wss)
    if from_phone:
        stream.parameter(name="from_phone", value=from_phone)
    if campaign_id:
        stream.parameter(name="campaign_id", value=campaign_id)
    stream.parameter(name="direction", value="outbound")
    return Response(content=str(vr), media_type="application/xml")


@router.websocket("/twilio/media-stream")
async def media_stream(websocket: WebSocket):
    """Bidirectional μ-law audio ↔ Pipecat pipeline."""
    from_phone = websocket.query_params.get("from_phone") or ""
    campaign_id = websocket.query_params.get("campaign_id")
    direction = websocket.query_params.get("direction") or "inbound"
    store = _session_store()
    await run_twilio_voice_pipeline(
        websocket,
        direction=direction,
        campaign_id=campaign_id,
        from_phone=from_phone,
        session_store=store,
    )
