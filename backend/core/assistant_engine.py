import logging
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(_REPO_ROOT / ".env")

from backend.core.openai_client import (
    try_consult_response,
    try_structured_intent_analysis,
)
from backend.storage.pending_action_store import PendingActionStore

logger = logging.getLogger(__name__)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_accents(s: str) -> str:
    nkfd = unicodedata.normalize("NFD", s)
    return "".join(c for c in nkfd if unicodedata.category(c) != "Mn")


def interpret_pending_reply(text: str) -> str:
    """
    Interpreta la respuesta del usuario cuando hay una acción pendiente.
    Devuelve: confirm | cancel | save_as_note | save_as_task | save_as_event |
              needs_clarification | unknown
    """
    raw = (text or "").strip()
    if not raw:
        return "unknown"

    norm = _strip_accents(raw.lower())
    norm = re.sub(r"[^\w\s]+", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    words = set(re.findall(r"[a-z0-9]+", norm))
    tipos = words & {"nota", "tarea", "evento", "calendario"}
    verbos = {
        "quiero",
        "guardes",
        "guardar",
        "guarde",
        "guardalo",
        "guardarlo",
        "pongas",
        "ponga",
        "ponlo",
        "sea",
    }

    # 1) Negación + tipo (+ como o verbo de guardado): voz/transcripción ambigua
    if "no" in words and tipos:
        if "como" in words:
            return "needs_clarification"
        if words & verbos:
            return "needs_clarification"

    # 2) Cancelación explícita (tras filtrar lo anterior)
    if norm == "no":
        return "cancel"
    if norm in ("cancelar", "cancela", "olvidalo", "dejalo"):
        return "cancel"
    if "no guardes nada" in norm:
        return "cancel"
    if "no lo guardes" in norm and "como" not in norm:
        return "cancel"
    if "no guardes" in norm and "nada" in norm:
        return "cancel"
    if "no quiero guardarlo" in norm and "como" not in norm:
        return "cancel"
    if "no quiero que lo guardes" in norm and "como" not in norm:
        return "cancel"

    # 3) Cambio de tipo sin negación conflictiva (frases relativamente explícitas)
    if re.search(
        r"\b("
        r"como nota|guarda(?:lo)? como nota|mejor como nota|ponlo como nota|"
        r"quiero que lo guardes como nota"
        r")\b",
        norm,
    ):
        return "save_as_note"
    if re.search(
        r"\b("
        r"como tarea|guarda(?:lo)? como tarea|mejor como tarea|ponlo como tarea|"
        r"quiero que lo guardes como tarea"
        r")\b",
        norm,
    ):
        return "save_as_task"
    if re.search(
        r"\b("
        r"como evento|como calendario|guarda(?:lo)? como evento|guarda(?:lo)? como calendario|"
        r"mejor como evento|ponlo como calendario|ponlo como evento|"
        r"quiero que lo guardes como evento|quiero que lo guardes como calendario"
        r")\b",
        norm,
    ):
        return "save_as_event"

    # 4) Confirmación clara
    if norm in (
        "si",
        "vale",
        "correcto",
        "ok",
        "okay",
        "confirmo",
        "adelante",
    ):
        return "confirm"
    if norm.startswith("guardalo") and "como" not in norm:
        return "confirm"
    if re.match(r"^(si|vale)\s*([,.]|$)", norm) and "como" not in norm:
        if not re.search(
            r"\bcomo\s+(nota|tarea|evento|calendario)\b",
            norm,
        ):
            return "confirm"

    return "unknown"


_CLARIFY_PENDING_REPLY = (
    "No lo he guardado todavía. ¿Quieres guardarlo como nota, tarea o evento, o prefieres cancelar?"
)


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

    def process_message(self, text: str) -> tuple[str, str, str | None]:
        """
        Devuelve (respuesta, intent_type, texto_para_guardar | None).
        Guardado automático solo con palabras clave claras o tras confirmación explícita (pending).
        """
        raw = (text or "").strip()
        if not raw:
            return ("Escribe un mensaje con contenido.", "consulta", None)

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
    ) -> tuple[str, str, str | None]:
        category = interpret_pending_reply(raw)
        logger.info("interpret_pending_reply: %s", category)

        if category == "needs_clarification":
            return (_CLARIFY_PENDING_REPLY, "ambiguo", None)

        if category == "cancel":
            self._pending.clear_pending_action()
            logger.info("Acción pendiente cancelada")
            return ("De acuerdo, no lo guardo.", "consulta", None)

        content = self._pending_content(pending)

        if category == "confirm":
            suggested = pending.get("suggested_intent")
            if suggested not in ("nota", "tarea", "calendario"):
                suggested = self._infer_intent_from_text(
                    str(pending.get("clean_content") or pending.get("original_text") or "")
                )
            self._pending.clear_pending_action()
            logger.info("Acción pendiente confirmada: tipo=%s", suggested)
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

        # unknown: solo entonces reglas locales o recordatorio
        if self._matches_local_action_command(raw):
            self._pending.clear_pending_action()
            return self._process_fresh(raw)

        snippet = (pending.get("clean_content") or pending.get("original_text") or "").strip()
        reminder = (
            f"Aún espero tu confirmación sobre «{snippet}». "
            "Responde sí o no, o di si es como nota, tarea o evento."
        )
        return (reminder, "ambiguo", None)

    def _confirmation_saved_reply(
        self, intent: str, content: str
    ) -> tuple[str, str, str]:
        if intent not in ("nota", "tarea", "calendario"):
            intent = "nota"
        label = {"nota": "nota", "tarea": "tarea", "calendario": "evento"}[intent]
        return (f"Confirmado. Lo he guardado como {label}.", intent, content)

    def _process_fresh(self, raw: str) -> tuple[str, str, str | None]:
        if self._keywords_match(raw, self._KW_NOTA):
            logger.info("Clasificación local: nota")
            return (
                "He guardado esta nota provisionalmente.",
                "nota",
                None,
            )
        if self._keywords_match(raw, self._KW_TAREA):
            logger.info("Clasificación local: tarea")
            return (
                "He creado esta tarea provisional.",
                "tarea",
                None,
            )
        if self._keywords_match(raw, self._KW_CALENDARIO):
            logger.info("Clasificación local: calendario")
            return (
                "He preparado este evento provisional.",
                "calendario",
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
                return (reply, "consulta", None)
            logger.warning("Sin respuesta de consulta OpenAI; usando mensaje local de refuerzo")
            logger.info("Fallback a consulta local")
            return (self._CONSULTA_LOCAL, "consulta", None)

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
                return (reply, "consulta", None)
            logger.warning("Consulta OpenAI sin respuesta; usando mensaje local de refuerzo")
            logger.info("Fallback a consulta local")
            return (self._CONSULTA_LOCAL, "consulta", None)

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
        return (reply, "ambiguo", None)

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

    def _matches_local_action_command(self, raw: str) -> bool:
        return (
            self._keywords_match(raw, self._KW_NOTA)
            or self._keywords_match(raw, self._KW_TAREA)
            or self._keywords_match(raw, self._KW_CALENDARIO)
        )
