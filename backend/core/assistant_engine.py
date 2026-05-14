import logging
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(_REPO_ROOT / ".env")

from backend.core.openai_client import (
    try_consult_response,
    try_pending_reply_analysis,
    try_structured_intent_analysis,
)
from backend.storage.pending_action_store import PendingActionStore

logger = logging.getLogger(__name__)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_accents(s: str) -> str:
    nkfd = unicodedata.normalize("NFD", s)
    return "".join(c for c in nkfd if unicodedata.category(c) != "Mn")


_ALLOWED_PENDING_DECISIONS = frozenset(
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


def _normalize_exact_local_reply(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    norm = _strip_accents(raw.lower())
    norm = re.sub(r"[^\w\s]+", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _pending_resolve_dict(
    decision: str,
    confidence: float,
    reason: str,
    clarification_question: str | None,
    source: str,
) -> dict[str, Any]:
    return {
        "decision": decision,
        "confidence": confidence,
        "reason": reason,
        "clarification_question": clarification_question,
        "source": source,
    }


def resolve_pending_reply(text: str, pending_action: dict[str, Any]) -> dict[str, Any]:
    """
    Resuelve la respuesta del usuario cuando hay pending_action.
    Solo casos inequívocos en local; el resto pasa por OpenAI (try_pending_reply_analysis).
    """
    raw = (text or "").strip()
    if not raw:
        return _pending_resolve_dict("unknown", 0.0, "texto vacío", None, "local")

    norm = _normalize_exact_local_reply(raw)
    if not norm:
        return _pending_resolve_dict("unknown", 0.0, "sin contenido útil", None, "local")

    local_confirm = frozenset({"si", "vale", "correcto", "confirmo", "adelante"})
    local_cancel = frozenset({"no", "cancelar", "cancela", "olvidalo", "dejalo"})
    tipo_map = {
        "como nota": "save_as_note",
        "como tarea": "save_as_task",
        "como evento": "save_as_event",
        "como calendario": "save_as_event",
    }

    if norm in local_confirm:
        return _pending_resolve_dict(
            "confirm", 1.0, "coincidencia local inequívoca", None, "local"
        )
    if norm in local_cancel:
        return _pending_resolve_dict(
            "cancel", 1.0, "coincidencia local inequívoca", None, "local"
        )
    if norm in tipo_map:
        d = tipo_map[norm]
        return _pending_resolve_dict(
            d, 1.0, "cambio de tipo local inequívoco (solo «como …»)", None, "local"
        )

    parsed = try_pending_reply_analysis(raw, pending_action)
    if parsed is None:
        logger.warning(
            "Respuesta pendiente: OpenAI no disponible o análisis fallido; se pide aclaración"
        )
        return _pending_resolve_dict(
            "needs_clarification",
            0.0,
            "sin análisis OpenAI (clave ausente, error o respuesta inválida)",
            None,
            "local",
        )

    decision = str(parsed["decision"]).strip().lower()
    conf = float(parsed["confidence"])
    reason = str(parsed["reason"] or "")
    cq_raw = parsed.get("clarification_question")
    cq = str(cq_raw).strip() if isinstance(cq_raw, str) else None
    if cq == "":
        cq = None

    if decision not in _ALLOWED_PENDING_DECISIONS:
        logger.info(
            "Respuesta pendiente: decisión %r fuera del conjunto permitido; needs_clarification",
            decision,
        )
        return _pending_resolve_dict(
            "needs_clarification",
            conf,
            f"decisión inválida del modelo: {decision}",
            cq,
            "openai",
        )

    if conf < 0.70:
        logger.info(
            "Respuesta pendiente: confidence %.2f < 0.70; needs_clarification (modelo decía %s)",
            conf,
            decision,
        )
        return _pending_resolve_dict(
            "needs_clarification",
            conf,
            reason,
            cq,
            "openai",
        )

    return _pending_resolve_dict(
        decision,
        conf,
        reason,
        cq,
        "openai",
    )


_UNKNOWN_PENDING_REPLY = (
    "No he entendido si quieres guardarlo, cancelarlo o cambiar el tipo. "
    "¿Quieres guardarlo como nota, tarea o evento, o prefieres cancelar?"
)


_CLARIFY_PENDING_REPLY = (
    "No lo he guardado todavía. ¿Quieres guardarlo como nota, tarea o evento, o prefieres cancelar?"
)


UI_HINT_CONFIRM_RESCUE = "confirm_rescue"


class AssistantEngine:
    """Reglas locales guardan directo; OpenAI sugiere acciones con confirmación vía pending_action."""

    _KW_NOTA = ("nota", "apunta", "guarda", "guardar")
    _KW_TAREA = ("tarea", "recuérdame", "pendiente")
    _KW_CALENDARIO = ("cita", "calendario", "evento", "reunión")

    _CONSULTA_LOCAL = (
        "He entendido tu consulta. Más adelante la conectaré con el núcleo de IA."
    )

    def __init__(self, pending_store: PendingActionStore) -> None:
        self._pending = pending_store

    def _word_tokens(self, text: str) -> set[str]:
        folded = _strip_accents((text or "").lower())
        return set(re.findall(r"[a-z0-9]+", folded))

    def _keywords_match(self, text: str, keywords: tuple[str, ...]) -> bool:
        """True si alguna palabra clave aparece como token completo (evita falsos positivos)."""
        words = self._word_tokens(text)
        for kw in keywords:
            k = _strip_accents(kw.lower())
            token = re.sub(r"[^a-z0-9]+", "", k)
            if token and token in words:
                return True
        return False

    def process_message(self, text: str) -> tuple[str, str, str | None, str | None]:
        """
        Devuelve (respuesta, intent_type, texto_para_guardar | None, ui_hint | None).
        ui_hint == "confirm_rescue" solo si hubo pending_action y la respuesta del usuario
        no se resolvió (needs_clarification o unknown).
        """
        raw = (text or "").strip()
        if not raw:
            return ("Escribe un mensaje con contenido.", "consulta", None, None)

        logger.info("Procesando mensaje de usuario")

        pending = self._pending.get_pending_action()
        if pending:
            return self._process_pending_reply(raw, pending)

        return self._process_fresh(raw)

    def _pending_content(self, pending: dict) -> str:
        content = (pending.get("clean_content") or pending.get("original_text") or "").strip()
        if not content:
            content = (pending.get("original_text") or "").strip()
        return content

    def _process_pending_reply(
        self, raw: str, pending: dict
    ) -> tuple[str, str, str | None, str | None]:
        logger.info(
            "pending_action activa (suggested_intent=%s)",
            pending.get("suggested_intent"),
        )
        preview = str(pending.get("clean_content") or pending.get("original_text") or "")
        logger.debug("pending clean_content preview: %.120s", preview)

        resolved = resolve_pending_reply(raw, pending)
        category = resolved["decision"]
        logger.info(
            "resolve_pending_reply: decision=%s source=%s confidence=%.2f",
            category,
            resolved["source"],
            resolved["confidence"],
        )
        logger.debug("resolve_pending_reply: reason=%s", str(resolved.get("reason", ""))[:200])

        if category == "needs_clarification":
            cq = resolved.get("clarification_question")
            msg = (cq.strip() if isinstance(cq, str) else "") or _CLARIFY_PENDING_REPLY
            logger.info(
                "Solicitando aclaración; pending_action conservada; ui_hint=%s",
                UI_HINT_CONFIRM_RESCUE,
            )
            return (msg, "ambiguo", None, UI_HINT_CONFIRM_RESCUE)

        if category == "unknown":
            logger.info(
                "decisión unknown; pending_action conservada; ui_hint=%s",
                UI_HINT_CONFIRM_RESCUE,
            )
            return (_UNKNOWN_PENDING_REPLY, "ambiguo", None, UI_HINT_CONFIRM_RESCUE)

        if category == "cancel":
            self._pending.clear_pending_action()
            logger.info("Acción pendiente cancelada (decisión cancel)")
            return ("De acuerdo, no lo guardo.", "consulta", None, None)

        content = self._pending_content(pending)

        if category == "confirm":
            suggested = pending.get("suggested_intent")
            if suggested not in ("nota", "tarea", "calendario"):
                suggested = self._infer_intent_from_text(
                    str(pending.get("clean_content") or pending.get("original_text") or "")
                )
            self._pending.clear_pending_action()
            logger.info("Acción pendiente confirmada: tipo=%s (decisión confirm)", suggested)
            return self._confirmation_saved_reply(suggested, content)

        if category == "save_as_note":
            self._pending.clear_pending_action()
            logger.info("Acción pendiente confirmada: tipo=nota")
            return self._confirmation_saved_reply("nota", content)

        if category == "save_as_task":
            self._pending.clear_pending_action()
            logger.info("Acción pendiente confirmada: tipo=tarea")
            return self._confirmation_saved_reply("tarea", content)

        if category == "save_as_event":
            self._pending.clear_pending_action()
            logger.info("Acción pendiente confirmada: tipo=calendario")
            return self._confirmation_saved_reply("calendario", content)

        logger.warning("resolve_pending_reply: categoría inesperada %r; se trata como unknown", category)
        return (_UNKNOWN_PENDING_REPLY, "ambiguo", None, UI_HINT_CONFIRM_RESCUE)

    def _confirmation_saved_reply(
        self, intent: str, content: str
    ) -> tuple[str, str, str, None]:
        if intent not in ("nota", "tarea", "calendario"):
            intent = "nota"
        label = {"nota": "nota", "tarea": "tarea", "calendario": "evento"}[intent]
        return (f"Confirmado. Lo he guardado como {label}.", intent, content, None)

    def _process_fresh(self, raw: str) -> tuple[str, str, str | None, None]:
        if self._keywords_match(raw, self._KW_NOTA):
            logger.info("Clasificación local: nota")
            return (
                "He guardado esta nota provisionalmente.",
                "nota",
                None,
                None,
            )
        if self._keywords_match(raw, self._KW_TAREA):
            logger.info("Clasificación local: tarea")
            return (
                "He creado esta tarea provisional.",
                "tarea",
                None,
                None,
            )
        if self._keywords_match(raw, self._KW_CALENDARIO):
            logger.info("Clasificación local: calendario")
            return (
                "He preparado este evento provisional.",
                "calendario",
                None,
                None,
            )

        logger.info("Clasificación local: consulta")
        key_ok = bool((os.getenv("OPENAI_API_KEY") or "").strip())
        logger.info("OPENAI_API_KEY presente: %s", key_ok)
        logger.debug("Llamando a análisis estructurado OpenAI")
        analysis = try_structured_intent_analysis(raw)
        if analysis is None:
            logger.warning(
                "OpenAI no disponible o análisis estructurado fallido; usando fallback local"
            )
            reply = try_consult_response(raw)
            if reply:
                return (reply, "consulta", None, None)
            logger.warning("Sin respuesta de consulta OpenAI; usando mensaje local de refuerzo")
            logger.info("Fallback a consulta local")
            return (self._CONSULTA_LOCAL, "consulta", None, None)

        intent = analysis["intent"]
        clean = (analysis.get("clean_content") or "").strip()
        query_text = clean or raw

        logger.debug(
            "Resultado análisis estructurado: %s",
            {
                "intent": intent,
                "confidence": analysis.get("confidence"),
                "date_text": analysis.get("date_text"),
                "clean_content_preview": (clean or raw)[:200],
                "reason_preview": (str(analysis.get("reason") or ""))[:150],
            },
        )

        if intent == "consulta":
            reply = try_consult_response(query_text)
            if reply:
                return (reply, "consulta", None, None)
            logger.warning("Consulta OpenAI sin respuesta; usando mensaje local de refuerzo")
            logger.info("Fallback a consulta local")
            return (self._CONSULTA_LOCAL, "consulta", None, None)

        suggested = self._suggested_intent_from_analysis(analysis, raw)
        date_text = analysis.get("date_text")
        try:
            confidence = float(analysis.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0

        action = {
            "original_text": raw,
            "suggested_intent": suggested,
            "clean_content": clean or raw,
            "date_text": date_text,
            "confidence": confidence,
            "created_at": _utc_iso(),
        }
        self._pending.save_pending_action(action)
        logger.info("Acción pendiente guardada: tipo=%s", suggested)
        tipo_preg = self._tipo_pregunta(suggested)
        contenido = action["clean_content"]
        reply = (
            f"He entendido que podría ser {tipo_preg}: «{contenido}». ¿Quieres que lo guarde?"
        )
        return (reply, "ambiguo", None, None)

    def _suggested_intent_from_analysis(self, analysis: dict, raw: str) -> str:
        intent = str(analysis.get("intent", "")).strip().lower()
        if intent in ("nota", "tarea", "calendario"):
            return intent
        blob = (analysis.get("clean_content") or raw).lower()
        return self._infer_intent_from_text(blob)

    def _infer_intent_from_text(self, blob: str) -> str:
        t = blob.lower()
        if any(k in t for k in self._KW_CALENDARIO):
            return "calendario"
        if any(k in t for k in self._KW_TAREA):
            return "tarea"
        return "nota"

    def _tipo_pregunta(self, intent: str) -> str:
        return {
            "nota": "una nota",
            "tarea": "una tarea",
            "calendario": "un evento",
        }.get(intent, "una nota")
