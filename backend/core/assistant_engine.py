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
    try_agenda_intent_analysis,
    try_calendar_event_extraction,
    try_consult_response,
    try_pending_reply_analysis,
    try_resolve_calendar_query,
    try_structured_intent_analysis,
    try_structured_user_intent,
)
from backend.storage.events_store import EventsStore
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

    _ORDERED_DAY_HINTS = (
        "pasado manana",
        "manana",
        "hoy",
        "lunes",
        "martes",
        "miercoles",
        "jueves",
        "viernes",
        "sabado",
        "domingo",
    )

    def __init__(self, pending_store: PendingActionStore) -> None:
        self._pending = pending_store
        self._events = EventsStore()

    def _display_time_text(self, time_text: Any, raw_user: str) -> str | None:
        """Hora para respuesta al usuario (evita 1:00→13:00 si hay «de la mañana»)."""
        if time_text is None:
            return None
        s = str(time_text).strip()
        if not s:
            return None
        m = re.match(r"^(\d{1,2}):(\d{2})$", s)
        if not m:
            return s
        h = int(m.group(1))
        mi = m.group(2)
        ru = _strip_accents((raw_user or "").lower())
        if 1 <= h <= 11:
            if re.search(r"(de la|por la) ma[nñ]ana", ru):
                return f"{h:02d}:{mi}"
            if any(
                x in ru
                for x in (
                    " tarde",
                    "de la tarde",
                    " noche",
                    " de la noche",
                    "medianoche",
                )
            ):
                return f"{h + 12}:{mi}"
            if re.search(rf"a las?\s*{h}\b", ru) or re.search(
                rf"a las?\s*{h}:{re.escape(mi)}", ru
            ):
                return f"{h + 12}:{mi}"
        return s

    def _saved_calendar_ack(self, payload: dict[str, Any], raw: str) -> str:
        title = str(payload.get("title") or "Evento").strip()
        date_t = str(payload.get("date_text") or "").strip()
        tt_disp = self._display_time_text(payload.get("time_text"), raw)
        loc = payload.get("location")
        loc_s = str(loc).strip() if loc else ""
        parts: list[str] = [f"He guardado el evento «{title}»"]
        if date_t:
            parts.append(f"para {date_t}")
        if tt_disp:
            parts.append(f"a las {tt_disp}")
        elif payload.get("time_text"):
            parts.append(f"a las {payload.get('time_text')}")
        if loc_s:
            parts.append(f"en {loc_s}")
        msg = " ".join(parts) + "."
        pp = payload.get("participants")
        has_p = isinstance(pp, list) and len(pp) > 0
        if date_t and (tt_disp or payload.get("time_text")):
            add: list[str] = []
            if not has_p:
                add.append("No tengo guardado con quién es.")
            if not loc_s:
                add.append("No tengo guardado el lugar.")
            if add:
                msg += " " + " ".join(add)
        return msg

    def _updated_event_ack(self, event: dict[str, Any], raw: str) -> str:
        s = EventsStore.format_event_summary(event)
        return f"He actualizado el evento: {s}."

    def _references_last_event(self, raw: str) -> bool:
        t = _strip_accents((raw or "").lower())
        patterns = (
            r"\b(la|lo)\b.{0,40}guardad",
            r"has guardad",
            r"acabas de",
            r"lo de antes",
            r"lo que acabas",
            r"ese evento",
            r"esa cita",
            r"ultimo evento",
            r"ultima cita",
        )
        return any(re.search(p, t) for p in patterns)

    def _agenda_question_axis(self, raw: str) -> str:
        t = _strip_accents((raw or "").lower())
        if re.search(r"donde", t):
            return "lugar"
        if re.search(r"a que hora|que hora", t):
            return "hora"
        if re.search(r"cuando", t):
            return "cuando"
        return "general"

    def _day_hints_in_message(self, raw: str) -> list[str]:
        t = _strip_accents((raw or "").lower()).replace("ñ", "n")
        found: list[str] = []
        for ph in self._ORDERED_DAY_HINTS:
            if ph in t:
                found.append(ph)
        return found

    def _day_hint_display(self, hint: str) -> str:
        h = hint.strip().lower()
        mapping = {
            "manana": "mañana",
            "pasado manana": "pasado mañana",
            "miercoles": "miércoles",
            "sabado": "sábado",
        }
        return mapping.get(h, hint)

    def _event_matches_day_hint(self, ev: dict[str, Any], hint: str) -> bool:
        hn = EventsStore._normalize_search_text(hint.replace("ñ", "n"))
        if not hn:
            return False
        for key in ("date_text", "source_text", "title", "time_text"):
            val = ev.get(key)
            if not isinstance(val, str):
                continue
            blob = EventsStore._normalize_search_text(val.replace("ñ", "n"))
            if hn in blob:
                return True
        return False

    def _is_day_scope_question(self, raw: str) -> bool:
        t = _strip_accents((raw or "").lower())
        return bool(re.search(r"que tengo|tengo algo", t)) and bool(
            self._day_hints_in_message(raw)
        )

    def _is_agenda_overview_question(self, raw: str) -> bool:
        t = _strip_accents((raw or "").lower())
        if "proxima cita" in t:
            return True
        if "hay en mi agenda" in t:
            return True
        if "que hay en mi agenda" in t:
            return True
        if "en mi agenda" in t and re.search(r"que hay|que tengo", t):
            return True
        return False

    def _agenda_line_for_calendar(self, ev: dict[str, Any], raw: str) -> str:
        title = str(ev.get("title") or "Evento").strip()
        tt_raw = ev.get("time_text")
        tt = self._display_time_text(tt_raw, raw) if tt_raw else None
        if tt:
            return f"{title} a las {tt}"
        return title

    def _agenda_reply_day_list(
        self, raw: str, matched: list[dict[str, Any]], day_label: str
    ) -> str:
        if not matched:
            return (
                f"Para {day_label} no tienes eventos anotados en la agenda local."
            )
        lines = [self._agenda_line_for_calendar(ev, raw) for ev in matched]
        return f"Para {day_label} tienes: " + "; ".join(lines) + "."

    def _agenda_reply_overview(self, events: list[dict[str, Any]], raw: str) -> str:
        if not events:
            return "No tienes eventos guardados en la agenda local."
        tail = events[-5:]
        lines = [self._agenda_line_for_calendar(ev, raw) for ev in tail]
        return "En tu agenda local: " + "; ".join(lines) + "."

    def _agenda_search_query_from_text(self, raw: str) -> str:
        return (raw or "").strip()

    def _agenda_reply_multiple_clarify(self, matches: list[dict[str, Any]]) -> str:
        titles = [
            f"«{str(m.get('title') or 'Evento').strip()}»" for m in matches[:6]
        ]
        return (
            "He encontrado varios eventos que podrían encajar: "
            + ", ".join(titles)
            + ". ¿A cuál te refieres?"
        )

    def _agenda_reply_single(
        self, raw: str, ev: dict[str, Any], *, last_ref: bool
    ) -> str:
        title = str(ev.get("title") or "Evento").strip()
        date_t = str(ev.get("date_text") or "").strip()
        loc = ev.get("location")
        loc_s = str(loc).strip() if loc else ""
        tt_raw = ev.get("time_text")
        tt = self._display_time_text(tt_raw, raw) if tt_raw else None
        axis = self._agenda_question_axis(raw)

        if last_ref:
            if axis == "hora":
                parts = ["La he guardado"]
                if date_t:
                    parts.append(f"para {date_t}")
                if tt:
                    parts.append(f"a las {tt}")
                elif tt_raw:
                    parts.append(f"a las {tt_raw}")
                return " ".join(parts) + "."
            parts = ["La he guardado"]
            if date_t:
                parts.append(f"para {date_t}")
            if tt:
                parts.append(f"a las {tt}")
            elif tt_raw:
                parts.append(f"a las {tt_raw}")
            if loc_s:
                parts.append(f"en {loc_s}")
            return " ".join(parts) + "."

        if axis == "lugar":
            if not loc_s:
                return "No tengo un lugar guardado para ese evento."
            sub: list[str] = []
            if date_t:
                sub.append(date_t)
            if tt or tt_raw:
                sub.append(f"a las {tt or tt_raw}")
            extra = f" ({', '.join(sub)})" if sub else ""
            return f"«{title}» es en {loc_s}{extra}."

        if axis == "hora":
            if not (tt or tt_raw):
                if date_t:
                    return (
                        f"Para «{title}» no tengo hora guardada; el día es {date_t}."
                    )
                return f"«{title}» está en tu agenda, pero no tengo hora guardada."
            tshow = tt or str(tt_raw)
            if date_t:
                return f"«{title}» es {date_t} a las {tshow}."
            return f"«{title}» está a las {tshow}."

        if axis == "cuando":
            chunks: list[str] = []
            if date_t:
                chunks.append(date_t)
            if tt or tt_raw:
                chunks.append(f"a las {tt or tt_raw}")
            if not chunks:
                return (
                    f"Tengo «{title}» en la agenda, pero sin día u hora concretos guardados."
                )
            return f"«{title}» es {' '.join(chunks)}."

        body: list[str] = []
        if date_t:
            body.append(date_t)
        if tt or tt_raw:
            body.append(f"a las {tt or tt_raw}")
        if loc_s:
            body.append(f"en {loc_s}")
        if body:
            return f"«{title}» es {' '.join(body)}."
        return (
            f"Solo tengo «{title}» en la agenda local, sin fecha, hora ni lugar guardados."
        )

    def _agenda_candidates(self, raw: str) -> list[dict[str, Any]]:
        found = self._events.search_events(raw, limit=8)
        if found:
            return found
        all_e = self._events.get_events()
        if not all_e:
            return []
        return all_e[-min(5, len(all_e)) :]

    def _appointment_like(self, title: str, ed: dict[str, Any]) -> bool:
        blob = _strip_accents(
            f"{title} {ed.get('description') or ''}"
        ).lower().replace("ñ", "n")
        keys = (
            "cita",
            "reunion",
            "medico",
            "médico",
            "dentista",
            "hospital",
            "visita",
            "consulta",
        )
        return any(k.replace("ñ", "n") in blob for k in keys)

    def _payload_from_agenda_ed(self, raw: str, m: dict[str, Any]) -> dict[str, Any]:
        ed = m.get("event_data") or {}
        payload: dict[str, Any] = {
            "title": str(ed.get("title") or "").strip() or "Evento",
            "date_text": ed.get("date_text"),
            "time_text": ed.get("time_text"),
            "location": ed.get("location"),
            "description": ed.get("description"),
            "participants": list(ed.get("participants") or []),
            "duration_minutes": ed.get("duration_minutes"),
            "source_text": raw[:4000],
            "confidence": m.get("confidence"),
            "missing_fields": list(m.get("missing_fields") or []),
        }
        return {k: v for k, v in payload.items() if v is not None and v != []}

    def _agenda_pending_payload(self, raw: str, m: dict[str, Any]) -> dict[str, Any]:
        ed = m.get("event_data") or {}
        title = str(ed.get("title") or "").strip()
        return {
            "original_text": raw,
            "suggested_intent": "calendario",
            "clean_content": title or raw,
            "title": ed.get("title"),
            "date_text": ed.get("date_text"),
            "time_text": ed.get("time_text"),
            "location": ed.get("location"),
            "description": ed.get("description"),
            "participants": list(ed.get("participants") or []),
            "duration_minutes": ed.get("duration_minutes"),
            "confidence": m.get("confidence"),
            "missing_fields": list(m.get("missing_fields") or []),
            "created_at": _utc_iso(),
            "calendar_structured": True,
        }

    def _map_requested_field(self, raw: str, analysis: dict[str, Any]) -> str:
        rf = analysis.get("requested_field")
        if rf and rf != "unknown":
            return str(rf)
        t = _strip_accents((raw or "").lower()).replace("ñ", "n")
        if "con quien" in t or "con quién" in (raw or "").lower():
            return "participants"
        ax = self._agenda_question_axis(raw)
        return {"lugar": "location", "hora": "time", "cuando": "date", "general": "summary"}.get(
            ax, "summary"
        )

    def _resolve_query_target(
        self, raw: str, analysis: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        tid = analysis.get("target_event_id")
        if tid:
            ev = self._events.get_event_by_id(str(tid))
            if ev:
                return ev, []
        if self._references_last_event(raw):
            le = self._events.get_last_event()
            if le:
                return le, []
        fe = self._events.get_focused_event()
        if fe:
            return fe, []
        cand = self._events.search_events(raw, limit=8)
        if len(cand) == 1:
            return cand[0], cand
        if len(cand) > 1:
            return None, cand
        return None, []

    def _resolve_update_target(
        self, raw: str, analysis: dict[str, Any]
    ) -> dict[str, Any] | None:
        tid = analysis.get("target_event_id")
        if tid:
            ev = self._events.get_event_by_id(str(tid))
            if ev:
                return ev
        fe = self._events.get_focused_event()
        if fe:
            return fe
        if self._references_last_event(raw):
            return self._events.get_last_event()
        cand = self._events.search_events(raw, limit=5)
        if len(cand) == 1:
            return cand[0]
        return None

    def _updates_from_event_data(self, ed: dict[str, Any]) -> dict[str, Any]:
        u: dict[str, Any] = {}
        for k in ("title", "date_text", "time_text", "location", "description"):
            v = ed.get(k)
            if v is not None and str(v).strip():
                u[k] = str(v).strip()
        parts = ed.get("participants")
        if isinstance(parts, list) and parts:
            u["participants"] = [str(p).strip() for p in parts if p and str(p).strip()]
        if ed.get("duration_minutes") is not None:
            u["duration_minutes"] = ed["duration_minutes"]
        return u

    def _reply_participants_query(self, raw: str, ev: dict[str, Any]) -> str:
        title = str(ev.get("title") or "Evento").strip()
        date_t = str(ev.get("date_text") or "").strip()
        loc = str(ev.get("location") or "").strip()
        tt_raw = ev.get("time_text")
        tt = self._display_time_text(tt_raw, raw) if tt_raw else None
        pp = ev.get("participants")
        has_p = isinstance(pp, list) and len(pp) > 0
        bits = [f"Tienes «{title}»"]
        if date_t:
            bits.append(date_t)
        if tt or tt_raw:
            bits.append(f"a las {tt or tt_raw}")
        if loc:
            bits.append(f"en {loc}")
        core = " ".join(bits)
        if has_p:
            names = ", ".join(str(p).strip() for p in pp if p)
            return f"{core}, con {names}."
        return f"{core}, pero no tengo guardado con quién es."

    def _reply_query_with_field(
        self, raw: str, ev: dict[str, Any], field: str, last_ref: bool
    ) -> str:
        if field == "participants":
            return self._reply_participants_query(raw, ev)
        if field == "location":
            if last_ref:
                loc_s = str(ev.get("location") or "").strip()
                if loc_s:
                    return f"La he guardado en {loc_s}."
                return "No tengo un lugar guardado para ese evento."
            loc_s = str(ev.get("location") or "").strip()
            if not loc_s:
                return "No tengo un lugar guardado para ese evento."
            t = str(ev.get("title") or "Evento").strip()
            return f"«{t}» es en {loc_s}."
        if field == "time":
            if last_ref:
                date_t = str(ev.get("date_text") or "").strip()
                tt_raw = ev.get("time_text")
                tt = self._display_time_text(tt_raw, raw) if tt_raw else None
                parts = ["La he guardado"]
                if date_t:
                    parts.append(f"para {date_t}")
                if tt:
                    parts.append(f"a las {tt}")
                elif tt_raw:
                    parts.append(f"a las {tt_raw}")
                return " ".join(parts) + "."
            return self._agenda_reply_single(raw, ev, last_ref=False)
        if field == "date":
            return self._agenda_reply_single(raw, ev, last_ref=False)
        if field == "summary":
            return f"Tienes {EventsStore.format_event_summary(ev)}."
        return self._agenda_reply_single(raw, ev, last_ref=last_ref)

    def _dispatch_agenda_motor(
        self, raw: str, motor: dict[str, Any]
    ) -> tuple[str, str, str | dict | None, None]:
        ci = motor["calendar_intent"]
        if ci == "create_event":
            return self._agenda_handle_create(raw, motor)
        if ci == "query_agenda":
            return self._agenda_handle_query(raw, motor)
        if ci == "update_event":
            return self._agenda_handle_update(raw, motor)
        if ci == "needs_clarification":
            return self._agenda_handle_clarification(raw, motor)
        return (self._CONSULTA_LOCAL, "consulta", None, None)

    def _agenda_handle_clarification(
        self, raw: str, motor: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        msg = motor.get("answer") or "¿Puedes concretar día u hora?"
        return (msg, "consulta", None, None)

    def _agenda_handle_create(
        self, raw: str, motor: dict[str, Any]
    ) -> tuple[str, str, str | dict | None, None]:
        conf = float(motor.get("confidence", 0))
        ed = motor.get("event_data") or {}
        title = str(ed.get("title") or "").strip()
        date_text = str(ed.get("date_text") or "").strip()
        time_text = str(ed.get("time_text") or "").strip()
        if not title:
            msg = motor.get("answer") or "¿Qué evento quieres anotar?"
            return (msg, "consulta", None, None)
        if not date_text:
            msg = motor.get("answer") or "¿Qué día es?"
            self._pending.save_pending_action(self._agenda_pending_payload(raw, motor))
            return (msg, "ambiguo", None, None)
        ap = self._appointment_like(title, ed)
        if not time_text:
            if ap:
                msg = motor.get("answer") or "¿A qué hora es?"
            else:
                msg = motor.get("answer") or "¿A qué hora, o es para todo el día?"
            self._pending.save_pending_action(self._agenda_pending_payload(raw, motor))
            return (msg, "ambiguo", None, None)
        if conf < 0.80:
            self._pending.save_pending_action(self._agenda_pending_payload(raw, motor))
            msg = (
                motor.get("answer")
                or f"He entendido «{title}» para {date_text} a las {time_text}. ¿Lo guardo?"
            )
            return (msg, "ambiguo", None, None)
        payload = self._payload_from_agenda_ed(raw, motor)
        reply = self._saved_calendar_ack(payload, raw)
        return (reply, "calendario", payload, None)

    def _agenda_handle_query(
        self, raw: str, motor: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        all_ev = self._events.get_events()
        if not all_ev:
            return ("No tienes eventos guardados en la agenda local.", "consulta", None, None)

        if self._is_day_scope_question(raw):
            hints = self._day_hints_in_message(raw)
            if hints:
                matched = [
                    e
                    for e in all_ev
                    if any(self._event_matches_day_hint(e, h) for h in hints)
                ]
                label = self._day_hint_display(hints[0])
                reply = self._agenda_reply_day_list(raw, matched, label)
                if matched and matched[-1].get("id"):
                    self._events.set_focused_event_id(str(matched[-1]["id"]))
                return (reply, "consulta", None, None)

        if self._is_agenda_overview_question(raw):
            reply = self._agenda_reply_overview(all_ev, raw)
            return (reply, "consulta", None, None)

        target, cand = self._resolve_query_target(raw, motor)
        last_ref = self._references_last_event(raw)
        field = self._map_requested_field(raw, motor)

        if target is None and len(cand) > 1:
            return (self._agenda_reply_multiple_clarify(cand), "consulta", None, None)
        if target is None:
            if motor.get("answer"):
                return (str(motor["answer"]), "consulta", None, None)
            return ("No encuentro ese evento en tu agenda local.", "consulta", None, None)

        if target.get("id"):
            self._events.set_focused_event_id(str(target["id"]))
        reply = self._reply_query_with_field(raw, target, field, last_ref=last_ref)
        return (reply, "consulta", None, None)

    def _agenda_handle_update(
        self, raw: str, motor: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        ev = self._resolve_update_target(raw, motor)
        if ev is None or not ev.get("id"):
            msg = "No sé a qué evento te refieres. ¿Puedes decirme cuál quieres actualizar?"
            return (msg, "consulta", None, None)
        ed = motor.get("event_data") or {}
        updates = self._updates_from_event_data(ed)
        if not updates:
            msg = motor.get("answer") or "No he captado qué quieres cambiar."
            return (msg, "consulta", None, None)
        updated = self._events.update_event(str(ev["id"]), updates)
        if not updated:
            return ("No he podido actualizar ese evento.", "consulta", None, None)
        self._events.set_focused_event_id(str(updated["id"]))
        reply = self._updated_event_ack(updated, raw)
        return (reply, "consulta", None, None)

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

    def process_message(self, text: str) -> tuple[str, str, str | dict | None, str | None]:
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
            if suggested == "calendario" and self._pending_is_rich_calendar(pending):
                payload_dict = self._event_dict_from_pending(pending)
                self._pending.clear_pending_action()
                logger.info(
                    "Acción pendiente confirmada: calendario estructurado title=%s",
                    (payload_dict.get("title") or "")[:80],
                )
                return (
                    self._saved_calendar_ack(payload_dict, str(pending.get("original_text") or "")),
                    "calendario",
                    payload_dict,
                    None,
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
            if self._pending_is_rich_calendar(pending):
                payload_dict = self._event_dict_from_pending(pending)
                self._pending.clear_pending_action()
                logger.info(
                    "Acción pendiente: save_as_event calendario estructurado title=%s",
                    (payload_dict.get("title") or "")[:80],
                )
                return (
                    self._saved_calendar_ack(
                        payload_dict, str(pending.get("original_text") or "")
                    ),
                    "calendario",
                    payload_dict,
                    None,
                )
            self._pending.clear_pending_action()
            logger.info("Acción pendiente confirmada: tipo=calendario (texto simple)")
            return self._confirmation_saved_reply("calendario", content)

        logger.warning("resolve_pending_reply: categoría inesperada %r; se trata como unknown", category)
        return (_UNKNOWN_PENDING_REPLY, "ambiguo", None, UI_HINT_CONFIRM_RESCUE)

    def _confirmation_saved_reply(
        self, intent: str, content: str
    ) -> tuple[str, str, str | dict | None, None]:
        if intent not in ("nota", "tarea", "calendario"):
            intent = "nota"
        label = {"nota": "nota", "tarea": "tarea", "calendario": "evento"}[intent]
        return (f"Confirmado. Lo he guardado como {label}.", intent, content, None)

    def _unified_candidates(self, raw: str) -> list[dict[str, Any]]:
        """Candidatos para el motor unificado: búsqueda + cola de la agenda."""
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for ev in self._events.search_events(raw, limit=8):
            eid = str(ev.get("id", ""))
            if eid and eid not in seen:
                seen.add(eid)
                out.append(ev)
        all_e = self._events.get_events()
        for ev in all_e[-5:]:
            eid = str(ev.get("id", ""))
            if eid and eid not in seen:
                seen.add(eid)
                out.append(ev)
        return out

    def _unified_pending_payload(self, raw: str, ev: dict[str, Any]) -> dict[str, Any]:
        """Convierte calendar_event del contrato unificado en un pending_action enriquecido."""
        return {
            "original_text": raw,
            "suggested_intent": "calendario",
            "clean_content": str(ev.get("title") or "").strip() or raw,
            "title": ev.get("title"),
            "date_text": ev.get("date_text"),
            "time_text": ev.get("time_text"),
            "location": ev.get("location"),
            "description": ev.get("description"),
            "participants": list(ev.get("participants") or []),
            "duration_minutes": ev.get("duration_minutes"),
            "confidence": None,
            "missing_fields": [],
            "created_at": _utc_iso(),
            "calendar_structured": True,
        }

    def _unified_payload_from_event(
        self, raw: str, ev: dict[str, Any], confidence: float
    ) -> dict[str, Any]:
        title = str(ev.get("title") or "").strip() or "Evento"
        payload: dict[str, Any] = {
            "title": title,
            "date_text": ev.get("date_text"),
            "time_text": ev.get("time_text"),
            "location": ev.get("location"),
            "description": ev.get("description"),
            "participants": list(ev.get("participants") or []),
            "duration_minutes": ev.get("duration_minutes"),
            "source_text": raw[:4000],
            "confidence": confidence,
            "needs_confirmation": False,
            "missing_fields": [],
        }
        return {k: v for k, v in payload.items() if v is not None and v != []}

    _GENERIC_CAL_TITLES = frozenset(
        {"cita", "reunion", "reunión", "evento", "encuentro"}
    )

    def _is_generic_calendar_title(self, title: str) -> bool:
        t = _strip_accents((title or "").strip().lower())
        return t.replace("ñ", "n") in {"cita", "reunion", "evento", "encuentro"}

    def _ack_calendar_with_missing(
        self,
        payload: dict[str, Any],
        raw: str,
        *,
        missing_participants: bool,
        missing_location: bool,
    ) -> str:
        msg = self._saved_calendar_ack(payload, raw)
        if not (missing_participants or missing_location):
            return msg
        # _saved_calendar_ack ya añade los avisos cuando hay date+time; si no, los añadimos aquí.
        if "No tengo guardado" in msg:
            return msg
        adds: list[str] = []
        if missing_participants:
            adds.append("No tengo guardado con quién es.")
        if missing_location:
            adds.append("No tengo guardado el lugar.")
        return msg + " " + " ".join(adds)

    def _unified_handle_note(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, str | dict | None, None]:
        content = (unified.get("note") or {}).get("content") or ""
        content = str(content).strip()
        conf = float(unified.get("confidence", 0))
        if not content:
            msg = (
                unified.get("clarification_question")
                or "¿Qué quieres que apunte como nota?"
            )
            return (msg, "consulta", None, None)
        if conf < 0.70:
            msg = (
                unified.get("clarification_question")
                or f"¿Quieres que lo guarde como nota: «{content}»?"
            )
            self._pending.save_pending_action(
                {
                    "original_text": raw,
                    "suggested_intent": "nota",
                    "clean_content": content,
                    "confidence": conf,
                    "created_at": _utc_iso(),
                }
            )
            return (msg, "ambiguo", None, None)
        return (f"He guardado la nota «{content}».", "nota", content, None)

    def _unified_handle_task(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, str | dict | None, None]:
        task = unified.get("task") or {}
        title = (task.get("title") or "").strip() if task.get("title") else ""
        if not title:
            msg = (
                unified.get("clarification_question")
                or "¿Qué tarea quieres que cree?"
            )
            return (msg, "consulta", None, None)
        conf = float(unified.get("confidence", 0))
        if conf < 0.70:
            msg = (
                unified.get("clarification_question")
                or f"¿Quieres que lo guarde como tarea: «{title}»?"
            )
            self._pending.save_pending_action(
                {
                    "original_text": raw,
                    "suggested_intent": "tarea",
                    "clean_content": title,
                    "date_text": task.get("date_text"),
                    "time_text": task.get("time_text"),
                    "confidence": conf,
                    "created_at": _utc_iso(),
                }
            )
            return (msg, "ambiguo", None, None)

        date_text = (task.get("date_text") or "").strip() if task.get("date_text") else ""
        time_text = (task.get("time_text") or "").strip() if task.get("time_text") else ""
        priority = (task.get("priority") or "").strip() if task.get("priority") else ""

        parts = [f"He creado la tarea «{title}»"]
        if date_text:
            parts.append(f"para {date_text}")
        if time_text:
            tt_disp = self._display_time_text(time_text, raw) or time_text
            parts.append(f"a las {tt_disp}")
        reply = " ".join(parts) + "."

        store_payload: str | dict[str, Any]
        if date_text or time_text or priority:
            store_payload = {
                "title": title,
                "date_text": date_text or None,
                "time_text": time_text or None,
                "priority": priority or None,
            }
        else:
            store_payload = title
        return (reply, "tarea", store_payload, None)

    def _unified_handle_calendar_create(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, str | dict | None, None]:
        ev = unified.get("calendar_event") or {}
        title = (ev.get("title") or "").strip() if ev.get("title") else ""
        date_text = (ev.get("date_text") or "").strip() if ev.get("date_text") else ""
        time_text = (ev.get("time_text") or "").strip() if ev.get("time_text") else ""
        location = (ev.get("location") or "").strip() if ev.get("location") else ""
        participants = list(ev.get("participants") or [])
        conf = float(unified.get("confidence", 0))

        if not title:
            msg = (
                unified.get("clarification_question")
                or "¿Qué evento quieres anotar?"
            )
            return (msg, "consulta", None, None)

        # A. Sin día: nunca guardar.
        if not date_text:
            msg = (
                unified.get("clarification_question")
                or f"¿Qué día es «{title}»?"
            )
            self._pending.save_pending_action(self._unified_pending_payload(raw, ev))
            return (msg, "ambiguo", None, None)

        # B. Sin hora: si parece cita/reunión/visita, pedir hora.
        if not time_text:
            if self._appointment_like(title, ev) or self._is_generic_calendar_title(title):
                msg = (
                    unified.get("clarification_question")
                    or f"Tengo «{title}» para {date_text}. ¿A qué hora es?"
                )
                self._pending.save_pending_action(self._unified_pending_payload(raw, ev))
                return (msg, "ambiguo", None, None)
            # tarea/visita ligera: permitir guardar sin hora si confianza alta
            if conf < 0.80:
                msg = (
                    unified.get("clarification_question")
                    or f"He entendido «{title}» para {date_text}. ¿A qué hora, o es para todo el día?"
                )
                self._pending.save_pending_action(self._unified_pending_payload(raw, ev))
                return (msg, "ambiguo", None, None)
            payload = self._unified_payload_from_event(raw, ev, conf)
            return (
                self._saved_calendar_ack(payload, raw),
                "calendario",
                payload,
                None,
            )

        # C. Título genérico + sin location y sin participantes: pedir.
        generic = self._is_generic_calendar_title(title)
        has_loc = bool(location)
        has_part = bool(participants)
        if generic and not has_loc and not has_part:
            msg = (
                unified.get("clarification_question")
                or f"Tengo día y hora: {date_text} a las {self._display_time_text(time_text, raw) or time_text}. ¿Con quién o dónde es la {title}?"
            )
            self._pending.save_pending_action(self._unified_pending_payload(raw, ev))
            return (msg, "ambiguo", None, None)

        if conf < 0.80:
            tt_disp = self._display_time_text(time_text, raw) or time_text
            msg = (
                unified.get("clarification_question")
                or f"He entendido «{title}» para {date_text} a las {tt_disp}. ¿Lo guardo?"
            )
            self._pending.save_pending_action(self._unified_pending_payload(raw, ev))
            return (msg, "ambiguo", None, None)

        payload = self._unified_payload_from_event(raw, ev, conf)
        reply = self._ack_calendar_with_missing(
            payload,
            raw,
            missing_participants=not has_part,
            missing_location=not has_loc,
        )
        return (reply, "calendario", payload, None)

    def _resolve_target_reference(
        self, ref: str | None, terms_text: str
    ) -> dict[str, Any] | None:
        if ref == "focused_event":
            return self._events.get_focused_event()
        if ref == "last_event":
            return self._events.get_last_event()
        if ref == "matching_event":
            cand = self._events.search_events(terms_text or "", limit=1)
            return cand[0] if cand else None
        return None

    def _unified_handle_calendar_query(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        all_ev = self._events.get_events()
        if not all_ev:
            return (
                "No tienes eventos guardados en la agenda local.",
                "consulta",
                None,
                None,
            )

        cq = unified.get("calendar_query") or {}
        terms = [str(t).strip() for t in (cq.get("terms") or []) if str(t).strip()]
        date_t = (cq.get("date_text") or "").strip() if cq.get("date_text") else ""
        terms_text = " ".join(terms + ([date_t] if date_t else []) + [raw]).strip()

        # 1. Pregunta sobre día.
        if date_t and self._day_hints_in_message(date_t):
            hints = self._day_hints_in_message(date_t)
            matched = [
                e
                for e in all_ev
                if any(self._event_matches_day_hint(e, h) for h in hints)
                and not EventsStore.is_question_like(e)
            ]
            label = self._day_hint_display(hints[0])
            reply = self._agenda_reply_day_list(raw, matched, label)
            if matched and matched[-1].get("id"):
                self._events.set_focused_event_id(str(matched[-1]["id"]))
            return (reply, "consulta", None, None)

        # 2. Construir candidatos: foco/último/búsqueda.
        candidates: list[dict[str, Any]] = []
        seen: set[str] = set()
        ref = cq.get("target_reference")
        ref_event = self._resolve_target_reference(ref, terms_text)
        if ref_event:
            eid = str(ref_event.get("id", ""))
            if eid:
                seen.add(eid)
                candidates.append(ref_event)
        for term in terms:
            for ev in self._events.search_events(term, limit=5):
                eid = str(ev.get("id", ""))
                if eid and eid not in seen and not EventsStore.is_question_like(ev):
                    seen.add(eid)
                    candidates.append(ev)
        if not candidates:
            for ev in self._events.search_events(raw, limit=5):
                eid = str(ev.get("id", ""))
                if eid and eid not in seen and not EventsStore.is_question_like(ev):
                    seen.add(eid)
                    candidates.append(ev)
        # Si seguimos sin candidatos, prueba foco/último como respaldo.
        if not candidates:
            for ev in (self._events.get_focused_event(), self._events.get_last_event()):
                if ev and not EventsStore.is_question_like(ev):
                    eid = str(ev.get("id", ""))
                    if eid and eid not in seen:
                        seen.add(eid)
                        candidates.append(ev)

        focused = self._events.get_focused_event()

        resolved = try_resolve_calendar_query(raw, cq, candidates, focused)
        if resolved is not None:
            result = resolved["result"]
            if result == "answer":
                sid = resolved.get("selected_event_id")
                if sid:
                    self._events.set_focused_event_id(str(sid))
                ans = resolved.get("answer") or "No tengo más información."
                return (ans, "consulta", None, None)
            if result == "multiple_matches":
                ans = resolved.get("answer") or self._agenda_reply_multiple_clarify(
                    candidates
                )
                return (ans, "consulta", None, None)
            if result == "not_found":
                return (
                    resolved.get("answer") or "No encuentro ese evento en tu agenda local.",
                    "consulta",
                    None,
                    None,
                )
            if result == "needs_clarification":
                return (
                    resolved.get("answer") or "¿Puedes concretar a qué evento te refieres?",
                    "consulta",
                    None,
                    None,
                )

        # Fallback local determinista si OpenAI no responde.
        if not candidates:
            return (
                "No encuentro ese evento en tu agenda local.",
                "consulta",
                None,
                None,
            )
        if len(candidates) > 1:
            return (
                self._agenda_reply_multiple_clarify(candidates),
                "consulta",
                None,
                None,
            )
        target = candidates[0]
        if target.get("id"):
            self._events.set_focused_event_id(str(target["id"]))
        field = self._map_requested_field(raw, {"requested_field": cq.get("requested_field")})
        last_ref = self._references_last_event(raw)
        reply = self._reply_query_with_field(raw, target, field, last_ref=last_ref)
        return (reply, "consulta", None, None)

    def _unified_handle_calendar_update(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        cup = unified.get("calendar_update") or {}
        target: dict[str, Any] | None = None
        tid = cup.get("target_event_id")
        if tid:
            target = self._events.get_event_by_id(str(tid))
        if target is None:
            target = self._resolve_target_reference(
                cup.get("target_reference"),
                " ".join(str(v) for v in (cup.get("updates") or {}).values() if v),
            )
        if target is None and self._references_last_event(raw):
            target = self._events.get_last_event()
        if target is None:
            cand = self._events.search_events(raw, limit=3)
            cand = [c for c in cand if not EventsStore.is_question_like(c)]
            if len(cand) == 1:
                target = cand[0]
        if target is None or not target.get("id"):
            return (
                "No sé a qué evento te refieres. ¿Puedes decirme cuál quieres actualizar?",
                "consulta",
                None,
                None,
            )

        upd_raw = cup.get("updates") or {}
        updates = self._updates_from_event_data(upd_raw)
        if not updates:
            return (
                unified.get("clarification_question") or "No he captado qué quieres cambiar.",
                "consulta",
                None,
                None,
            )
        updated = self._events.update_event(str(target["id"]), updates)
        if not updated:
            return ("No he podido actualizar ese evento.", "consulta", None, None)
        self._events.set_focused_event_id(str(updated["id"]))
        return (self._updated_event_ack(updated, raw), "consulta", None, None)

    def _unified_handle_clarification(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        msg = (
            unified.get("clarification_question")
            or "¿Puedes concretar un poco más?"
        )
        return (msg, "consulta", None, None)

    def _unified_handle_general(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, None, None]:
        reply = try_consult_response(raw)
        if reply:
            return (reply, "consulta", None, None)
        return (self._CONSULTA_LOCAL, "consulta", None, None)

    def _dispatch_unified_motor(
        self, raw: str, unified: dict[str, Any]
    ) -> tuple[str, str, str | dict | None, str | None]:
        op = unified["operation"]
        if op == "create_note":
            return self._unified_handle_note(raw, unified)
        if op == "create_task":
            return self._unified_handle_task(raw, unified)
        if op == "create_calendar_event":
            return self._unified_handle_calendar_create(raw, unified)
        if op == "query_calendar":
            return self._unified_handle_calendar_query(raw, unified)
        if op == "update_calendar_event":
            return self._unified_handle_calendar_update(raw, unified)
        if op == "needs_clarification":
            return self._unified_handle_clarification(raw, unified)
        return self._unified_handle_general(raw, unified)

    def _process_fresh(self, raw: str) -> tuple[str, str, str | dict | None, str | None]:
        unified = try_structured_user_intent(
            raw,
            self._unified_candidates(raw),
            self._events.get_focused_event(),
        )
        if unified is not None:
            op = unified["operation"]
            logger.info(
                "Motor unificado: operation=%s conf=%.2f",
                op,
                float(unified.get("confidence", 0)),
            )
            if op == "general_query":
                logger.info("Motor unificado: general_query → consulta general")
                return self._unified_handle_general(raw, unified)
            return self._dispatch_unified_motor(raw, unified)

        logger.info("Motor unificado: no disponible; flujo de respaldo")
        return self._process_fresh_legacy(raw)

    def _process_fresh_legacy(self, raw: str) -> tuple[str, str, str | dict | None, str | None]:
        motor = try_agenda_intent_analysis(
            raw,
            self._agenda_candidates(raw),
            self._events.get_focused_event(),
        )
        if motor is not None:
            ci = motor["calendar_intent"]
            logger.info(
                "Motor agenda GPT: calendar_intent=%s conf=%.2f",
                ci,
                float(motor.get("confidence", 0)),
            )
            if ci != "not_calendar":
                return self._dispatch_agenda_motor(raw, motor)
            logger.info("Motor agenda GPT: not_calendar → flujo estándar")
        else:
            logger.info("Motor agenda GPT: sin resultado; flujo estándar")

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
            logger.info("Clasificación local: calendario (palabra clave); extracción GPT legada")
            return self._process_calendar_with_extraction(raw)

        logger.info(
            "Clasificación local: consulta general (sin agenda local previa ni keywords directas)"
        )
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

        if intent == "calendario":
            logger.info("Análisis estructurado: calendario; extracción GPT")
            return self._process_calendar_with_extraction(raw)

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

    def _calendar_direct_save_ok(self, cal: dict[str, Any]) -> bool:
        if cal.get("intent") != "calendar_event":
            return False
        if not (str(cal.get("title") or "").strip()):
            return False
        if not (str(cal.get("date_text") or "").strip()):
            return False
        try:
            conf = float(cal.get("confidence", 0))
        except (TypeError, ValueError):
            return False
        if conf < 0.80:
            return False
        if bool(cal.get("needs_confirmation", True)):
            return False
        return True

    def _store_payload_from_cal(self, raw: str, cal: dict[str, Any]) -> dict[str, Any]:
        title = str(cal.get("title") or "").strip() or "Evento"
        payload: dict[str, Any] = {
            "title": title,
            "date_text": cal.get("date_text"),
            "time_text": cal.get("time_text"),
            "location": cal.get("location"),
            "description": cal.get("description"),
            "participants": list(cal.get("participants") or []),
            "duration_minutes": cal.get("duration_minutes"),
            "source_text": (str(cal.get("source_text") or "").strip() or raw),
            "confidence": cal.get("confidence"),
            "needs_confirmation": False,
            "missing_fields": list(cal.get("missing_fields") or []),
        }
        return {k: v for k, v in payload.items() if v is not None and v != []}

    def _pending_calendar_payload(self, raw: str, cal: dict[str, Any]) -> dict[str, Any]:
        title = str(cal.get("title") or "").strip()
        return {
            "original_text": raw,
            "suggested_intent": "calendario",
            "clean_content": title or raw,
            "title": cal.get("title"),
            "date_text": cal.get("date_text"),
            "time_text": cal.get("time_text"),
            "location": cal.get("location"),
            "description": cal.get("description"),
            "participants": list(cal.get("participants") or []),
            "duration_minutes": cal.get("duration_minutes"),
            "confidence": cal.get("confidence"),
            "missing_fields": list(cal.get("missing_fields") or []),
            "created_at": _utc_iso(),
            "calendar_structured": True,
        }

    def _calendar_pending_question(self, cal: dict[str, Any]) -> str:
        title = str(cal.get("title") or "").strip() or "este evento"
        missing = list(cal.get("missing_fields") or [])
        if missing:
            return (
                f"He entendido «{title}» como posible cita, pero necesito aclarar "
                f"({', '.join(missing)}). ¿Puedes concretar día u hora?"
            )
        return (
            f"He entendido «{title}» como evento. ¿Confirmas que lo guarde en el calendario local?"
        )

    def _process_calendar_with_extraction(
        self, raw: str
    ) -> tuple[str, str, str | dict | None, None]:
        cal = try_calendar_event_extraction(raw)
        if cal is None:
            logger.warning(
                "Calendario: extracción GPT no disponible o fallida; fallback add_event con texto crudo"
            )
            return ("He preparado este evento provisional.", "calendario", raw, None)

        if cal.get("intent") == "not_calendar":
            logger.info(
                "Calendario: GPT indica not_calendar; fallback add_event con texto crudo"
            )
            return ("He preparado este evento provisional.", "calendario", raw, None)

        if self._calendar_direct_save_ok(cal):
            payload = self._store_payload_from_cal(raw, cal)
            logger.info(
                "Calendario: guardado directo estructurado title=%s",
                (payload.get("title") or "")[:80],
            )
            return (
                self._saved_calendar_ack(payload, raw),
                "calendario",
                payload,
                None,
            )

        action = self._pending_calendar_payload(raw, cal)
        self._pending.save_pending_action(action)
        logger.info(
            "Calendario: pending_action por confirmación o datos insuficientes confidence=%s",
            cal.get("confidence"),
        )
        reply = self._calendar_pending_question(cal)
        return (reply, "ambiguo", None, None)

    def _pending_is_rich_calendar(self, pending: dict) -> bool:
        if pending.get("suggested_intent") != "calendario":
            return False
        if pending.get("calendar_structured") is True:
            return True
        if pending.get("date_text"):
            return True
        if pending.get("time_text"):
            return True
        if pending.get("location"):
            return True
        parts = pending.get("participants")
        return isinstance(parts, list) and len(parts) > 0

    def _event_dict_from_pending(self, pending: dict) -> dict[str, Any]:
        title = (
            str(pending.get("title") or "").strip()
            or str(pending.get("clean_content") or "").strip()
            or str(pending.get("original_text") or "").strip()
            or "Evento"
        )
        payload: dict[str, Any] = {
            "title": title,
            "date_text": pending.get("date_text"),
            "time_text": pending.get("time_text"),
            "location": pending.get("location"),
            "description": pending.get("description"),
            "participants": list(pending.get("participants") or [])
            if isinstance(pending.get("participants"), list)
            else [],
            "duration_minutes": pending.get("duration_minutes"),
            "source_text": str(pending.get("original_text") or "")[:4000],
            "confidence": pending.get("confidence"),
            "needs_confirmation": False,
            "missing_fields": [],
        }
        return {k: v for k, v in payload.items() if v is not None and v != []}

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
