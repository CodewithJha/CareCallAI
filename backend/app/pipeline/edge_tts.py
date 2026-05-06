"""Microsoft Edge TTS (via edge-tts) integrated as a Pipecat TTSService."""

import io
from collections.abc import AsyncGenerator
from typing import Any

import edge_tts
from loguru import logger
from pipecat.frames.frames import ErrorFrame, Frame, TTSAudioRawFrame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from pydub import AudioSegment


class EdgeTTSService(TTSService):
    """Stream synthesized speech using Edge-TTS (requires ffmpeg for mp3 decode via pydub)."""

    Settings = TTSSettings
    _settings: TTSSettings

    OUTPUT_SAMPLE_RATE = 24000

    def __init__(
        self,
        *,
        voice: str = "en-IN-NeerjaNeural",
        sample_rate: int | None = None,
        settings: TTSSettings | None = None,
        **kwargs: Any,
    ):
        default_settings = self.Settings(voice=voice)
        if settings:
            default_settings.apply_update(settings)  # type: ignore[union-attr]
        super().__init__(
            sample_rate=sample_rate or self.OUTPUT_SAMPLE_RATE,
            push_stop_frames=True,
            push_start_frame=True,
            settings=default_settings,
            **kwargs,
        )

    def can_generate_metrics(self) -> bool:
        return True

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
        voice = getattr(self._settings, "voice", None) or "en-IN-NeerjaNeural"
        text = self._prepare_text_for_tts(text)
        logger.debug(f"{self}: Edge-TTS [{voice}] :: {text[:120]}")
        try:
            communicate = edge_tts.Communicate(text, voice)
            buf = bytearray()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buf.extend(chunk["data"])
            if not buf:
                yield ErrorFrame(error="Edge-TTS returned no audio")
                return
            await self.start_tts_usage_metrics(text)
            pcm_frames = self._mp3_to_pcm(bytes(buf))
            await self.stop_ttfb_metrics()
            chunk_size = self.chunk_size
            for i in range(0, len(pcm_frames), chunk_size):
                piece = pcm_frames[i : i + chunk_size]
                if piece:
                    yield TTSAudioRawFrame(
                        piece,
                        self.sample_rate,
                        1,
                        context_id=context_id,
                    )
        except Exception as e:
            logger.exception("Edge-TTS failure")
            yield ErrorFrame(error=str(e))

    def _mp3_to_pcm(self, mp3_bytes: bytes) -> bytes:
        audio = AudioSegment.from_file(io.BytesIO(mp3_bytes), format="mp3")
        audio = audio.set_channels(1).set_frame_rate(self.OUTPUT_SAMPLE_RATE).set_sample_width(2)
        return audio.raw_data
