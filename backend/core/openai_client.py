"""OpenAI opcional: consultas conversacionales y análisis estructurado de intención."""

import json
import logging
import os
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(_REPO_ROOT / ".env")

logger = logging.getLogger(__name__)

_SYSTEM = (
    "Eres ARIS, asistente personal. Responde siempre en español, de forma breve y útil "
    "(como mucho unas pocas frases). Sin intros largas ni disculpas innecesarias."
)

_INTENT_ALLOWED = frozenset({"nota", "tarea", "calendario", "consulta", "ambiguo"})

_INTENT_ANALYSIS_SYSTEM = """Eres un analizador de intención para ARIS (asistente personal).
Tu salida debe ser SIEMPRE un único objeto JSON válido (sin markdown ni texto fuera del JSON).

Campos obligatorios:
- "intent": exactamente uno de: nota, tarea, calendario, consulta, ambiguo
- "clean_content": texto útil en español, conservando el sentido del usuario (sin inventar hechos).
  Si es acción concreta, resume lo esencial; si es pregunta general, reformula clara.
- "date_text": referencia temporal explícita en lenguaje natural (ej. "mañana", "el viernes",
  "hoy por la tarde"), o null si no la hay.
- "confidence": número entre 0 y 1 (cuán seguro estás de intent y clasificación).
- "needs_confirmation": true si habría que preguntar al usuario antes de guardar una acción
  (nota/tarea/evento); false solo si la intención es inequívoca.
- "reason": una frase breve en español para depuración (por qué elegiste intent y needs_confirmation).

Criterios:
- "consulta": pregunta de conocimiento, opinión o conversación sin compromiso de organizable.
- "nota": información para recordar sin fecha/hora de compromiso fuerte ni obligación.
- "tarea": algo que la persona debe hacer; deber, pendiente, obligación.
- "calendario": cita, reunión, evento con horario o lugar, visita (médico, dentista con cita), etc.
- "ambiguo": encaja varios anteriores y no conviene decidir sin el usuario.

Si la frase es ambigua entre tarea, evento/calendario o nota, usa intent "ambiguo" o
needs_confirmation true con el intent más probable."""


def try_consult_response(user_text: str) -> Optional[str]:
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not key:
        return None

    model = (os.getenv("OPENAI_MODEL") or "gpt-5.5").strip() or "gpt-5.5"
    text = (user_text or "").strip()
    if not text:
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=key)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": text},
            ],
            max_tokens=400,
            temperature=0.6,
        )
        raw = completion.choices[0].message.content
        if raw is None:
            logger.warning("Consulta OpenAI: contenido de respuesta vacío")
            return None
        out = str(raw).strip()
        return out or None
    except Exception:
        logger.exception("Error en OpenAI: consulta conversacional fallida")
        return None


def _normalize_analysis(data: dict[str, Any]) -> Optional[dict[str, Any]]:
    intent = str(data.get("intent", "")).strip().lower()
    if intent not in _INTENT_ALLOWED:
        return None
    clean = data.get("clean_content")
    clean_content = (str(clean).strip() if clean is not None else "") or ""

    raw_date = data.get("date_text")
    if raw_date is None or raw_date == "":
        date_text = None
    else:
        date_text = str(raw_date).strip() or None

    try:
        confidence = float(data.get("confidence", 0))
    except (TypeError, ValueError):
        return None
    confidence = max(0.0, min(1.0, confidence))

    needs_confirmation = bool(data.get("needs_confirmation", True))
    reason = str(data.get("reason", "")).strip() or "—"

    return {
        "intent": intent,
        "clean_content": clean_content,
        "date_text": date_text,
        "confidence": confidence,
        "needs_confirmation": needs_confirmation,
        "reason": reason,
    }


def try_structured_intent_analysis(user_text: str) -> Optional[dict[str, Any]]:
    """Análisis JSON de intención. Sin clave, error de API o JSON inválido → None."""
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not key:
        return None

    model = (os.getenv("OPENAI_MODEL") or "gpt-5.5").strip() or "gpt-5.5"
    text = (user_text or "").strip()
    if not text:
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=key)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _INTENT_ANALYSIS_SYSTEM},
                {
                    "role": "user",
                    "content": f"Mensaje del usuario a analizar:\n{text}",
                },
            ],
            response_format={"type": "json_object"},
            max_tokens=600,
            temperature=0.2,
        )
        raw = completion.choices[0].message.content
        if raw is None:
            logger.warning("Análisis estructurado: contenido de respuesta vacío del modelo")
            return None
        try:
            data = json.loads(str(raw).strip())
        except json.JSONDecodeError as err:
            logger.warning(
                "Análisis estructurado: no se pudo parsear JSON del modelo: %s",
                err,
            )
            return None
        if not isinstance(data, dict):
            logger.warning("Análisis estructurado: la respuesta JSON no es un objeto")
            return None
        out = _normalize_analysis(data)
        if out is None:
            logger.warning(
                "Análisis estructurado: normalización rechazada (intent o campos inválidos)"
            )
        return out
    except Exception:
        logger.exception("Error en OpenAI: análisis estructurado fallido")
        return None
