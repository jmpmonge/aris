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

_PENDING_REPLY_DECISIONS = frozenset(
    {
        "confirm",
        "cancel",
        "save_as_note",
        "save_as_task",
        "save_as_event",
        "needs_clarification",
        "unknown",
    }
)

_PENDING_REPLY_SYSTEM = """Eres un analizador de respuestas cortas para ARIS (asistente personal).
El usuario ya recibió una pregunta de confirmación sobre guardar algo (nota, tarea o evento).
Ahora responde sobre esa acción PENDIENTE.

Tu salida debe ser SIEMPRE un único objeto JSON válido (sin markdown ni texto fuera del JSON).

Campos obligatorios:
- "decision": exactamente uno de: confirm, cancel, save_as_note, save_as_task, save_as_event, needs_clarification, unknown
- "confidence": número entre 0 y 1 (cuán seguro estás de la decisión respecto al texto del usuario).
- "reason": una frase breve en español para depuración (por qué eliges esa decisión).
- "clarification_question": string con UNA pregunta breve al usuario en español si decision es
  needs_clarification o unknown y conviene acotar opciones; si no aplica, usa null.

Contexto real:
- El texto del usuario puede venir de RECONOCIMIENTO DE VOZ: sin comas, palabras pegadas
  (ej. "siguardalo" puede ser "sí, guárdalo"), o "si guardalo".
- "coma" en el texto puede ser pausa o "coma" literal ambigua (ej. "si coma quiero…" puede ser "sí, quiero…").
- "si" sin tilde suele equivaler a "sí" cuando encaja confirmación.
- Frases con "no" + "quiero" + "guardar/guardes" + tipo (tarea/nota/evento) pueden ser CANCELACIÓN
  o CONFIRMACIÓN con matiz ("No, quiero…" mal transcrito). Si no estás seguro, usa needs_clarification.

Criterios de decisión:
- "confirm": el usuario confirma guardar tal como se sugirió (sí, vale, adelante, guárdalo sin cambiar tipo…).
- "cancel": rechaza guardar (no, olvídalo, déjalo, cancelar…).
- "save_as_note" / "save_as_task" / "save_as_event": quiere guardar pero CAMBIANDO el tipo explícitamente
  (como tarea, como evento, hazlo nota, mejor calendario…). "save_as_event" incluye calendario.
- "needs_clarification": el mensaje es ambiguo y conviene preguntar de nuevo (no decidas entre confirm/cancel).
- "unknown": no entiendes la intención respecto a guardar/cancelar/cambiar tipo (ruido, otro tema, intraducible).

Sé conservador: si hay duda fuerte entre confirmar y cancelar, o sobre el tipo, usa needs_clarification con confidence baja."""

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


def _normalize_pending_reply_analysis(data: dict[str, Any]) -> Optional[dict[str, Any]]:
    decision = str(data.get("decision", "")).strip().lower()
    if not decision:
        return None

    try:
        confidence = float(data.get("confidence", 0))
    except (TypeError, ValueError):
        return None
    confidence = max(0.0, min(1.0, confidence))

    reason = str(data.get("reason", "")).strip() or "—"
    raw_cq = data.get("clarification_question")
    if raw_cq is None or raw_cq == "":
        clarification_question = None
    else:
        clarification_question = str(raw_cq).strip() or None

    return {
        "decision": decision,
        "confidence": confidence,
        "reason": reason,
        "clarification_question": clarification_question,
    }


def try_pending_reply_analysis(
    user_text: str, pending_action: dict[str, Any]
) -> Optional[dict[str, Any]]:
    """Interpreta la respuesta del usuario ante una acción pendiente. Sin clave o error → None."""
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not key:
        return None

    model = (os.getenv("OPENAI_MODEL") or "gpt-5.5").strip() or "gpt-5.5"
    text = (user_text or "").strip()
    if not text:
        return None

    pending_payload = {
        "original_text": pending_action.get("original_text"),
        "suggested_intent": pending_action.get("suggested_intent"),
        "clean_content": pending_action.get("clean_content"),
        "date_text": pending_action.get("date_text"),
        "confidence": pending_action.get("confidence"),
    }
    user_block = (
        "Acción pendiente (JSON):\n"
        f"{json.dumps(pending_payload, ensure_ascii=False)}\n\n"
        "Respuesta actual del usuario (puede ser voz transcrita, sin puntuación):\n"
        f"{text}"
    )

    try:
        from openai import OpenAI

        client = OpenAI(api_key=key)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _PENDING_REPLY_SYSTEM},
                {"role": "user", "content": user_block},
            ],
            response_format={"type": "json_object"},
            max_tokens=400,
            temperature=0.15,
        )
        raw = completion.choices[0].message.content
        if raw is None:
            logger.warning("Análisis respuesta pendiente: contenido vacío del modelo")
            return None
        try:
            data = json.loads(str(raw).strip())
        except json.JSONDecodeError as err:
            logger.warning("Análisis respuesta pendiente: JSON inválido: %s", err)
            return None
        if not isinstance(data, dict):
            logger.warning("Análisis respuesta pendiente: la respuesta JSON no es un objeto")
            return None
        out = _normalize_pending_reply_analysis(data)
        if out is None:
            logger.warning("Análisis respuesta pendiente: normalización rechazada")
        else:
            logger.info(
                "Análisis respuesta pendiente OpenAI: decision=%s confidence=%.2f",
                out["decision"],
                out["confidence"],
            )
            logger.debug("Análisis respuesta pendiente: reason=%s", out["reason"][:200])
        return out
    except Exception:
        logger.exception("Error en OpenAI: análisis de respuesta pendiente fallido")
        return None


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
