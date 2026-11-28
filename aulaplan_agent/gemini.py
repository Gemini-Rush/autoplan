"""Cliente de Gemini (solo servidor). La API key vive en el entorno, nunca en el navegador.

Si no hay key o la llamada falla, se lanza `GeminiUnavailable` y el llamador
muestra el estado real. Nunca se simula una respuesta como si fuera de Gemini.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class GeminiUnavailable(RuntimeError):
    pass


class GeminiInvalidOutput(RuntimeError):
    def __init__(self, msg: str, raw: str | None = None):
        super().__init__(msg)
        self.raw = raw


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def embedding_model() -> str:
    return os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")


def tts_model() -> str:
    return os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")


def is_configured() -> bool:
    return bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))


_client = None


def client():
    global _client
    if not is_configured():
        raise GeminiUnavailable("Gemini no está configurado: falta GEMINI_API_KEY en backend/.env")
    if _client is None:
        from google import genai

        _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return _client


def generate_json(prompt: str | list[Any], schema: type[T], *, system: str | None = None,
                  temperature: float = 0.2) -> tuple[T, int]:
    """Llama a Gemini con salida estructurada y la valida con Pydantic. Devuelve (objeto, latencia_ms)."""
    from google.genai import types

    t0 = time.perf_counter()
    try:
        resp = client().models.generate_content(
            model=model_name(),
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system,
                temperature=temperature,
                response_mime_type="application/json",
                response_schema=schema,
            ),
        )
    except GeminiUnavailable:
        raise
    except Exception as e:  # red, cuota, permisos
        raise GeminiUnavailable(f"La llamada a Gemini falló: {e}") from e
    ms = int((time.perf_counter() - t0) * 1000)
    raw = resp.text or ""
    try:
        return schema.model_validate(json.loads(raw)), ms
    except (json.JSONDecodeError, ValidationError) as e:
        raise GeminiInvalidOutput(f"Gemini devolvió un JSON que no cumple el esquema: {e}", raw) from e


def embed(texts: list[str]) -> list[list[float]]:
    try:
        resp = client().models.embed_content(model=embedding_model(), contents=texts)
    except GeminiUnavailable:
        raise
    except Exception as e:
        raise GeminiUnavailable(f"Embeddings no disponibles: {e}") from e
    return [list(e.values) for e in resp.embeddings]


def tts_wav(script: str, voice: str = "Kore") -> bytes:
    """Convierte un guion aprobado en WAV con la voz de Gemini (por comprobar en la cuenta)."""
    import io
    import wave

    from google.genai import types

    try:
        resp = client().models.generate_content(
            model=tts_model(),
            contents=script,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))
                ),
            ),
        )
        pcm = resp.candidates[0].content.parts[0].inline_data.data
    except GeminiUnavailable:
        raise
    except Exception as e:
        raise GeminiUnavailable(f"La voz (TTS) no está disponible: {e}") from e
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(24000)
        w.writeframes(pcm)
    return buf.getvalue()
