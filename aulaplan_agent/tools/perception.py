"""`read_exam`: Gemini visión sobre la foto ya preparada por OpenCV en el backend."""
from __future__ import annotations

from aulaplan_agent import gemini, prompts
from aulaplan_agent.schemas import SheetReading


def read_exam(image_jpeg: bytes, questions: list[dict]) -> tuple[SheetReading, int]:
    """`questions`: [{"number": 1, "prompt": "1/2 + 1/3 = ?"}]. Devuelve (lectura, latencia_ms)."""
    from google.genai import types

    qtxt = "\n".join(f"{q['number']}) {q.get('prompt') or ''}" for q in questions)
    contents = [
        types.Part.from_bytes(data=image_jpeg, mime_type="image/jpeg"),
        f"Preguntas de la hoja:\n{qtxt}\nDevuelve una respuesta por pregunta.",
    ]
    reading, ms = gemini.generate_json(contents, SheetReading, system=prompts.READ_EXAM, temperature=0.0)
    expected = {q["number"] for q in questions}
    got = {r.question_number for r in reading.responses}
    if not got <= expected:
        raise gemini.GeminiInvalidOutput(f"Preguntas fuera de la hoja: {sorted(got - expected)}")
    return reading, ms
