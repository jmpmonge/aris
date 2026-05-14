"""
Smoke test de v0.21.7b — pending de creación de evento sin título.

Caso reproducido:

    Hay un evento antiguo enfocado:
      title="cita con Luis", date_text="jueves", time_text="2",
      participants=["Luis"].

    Tú: "voy a quedar mañana a las 7"
      → ARIS debe ABRIR pending_action de calendario con
        pending_kind="calendar_event_completion",
        title=None, date_text="mañana", time_text="7".
      → ARIS debe preguntar por el título (no por la fecha/hora).
      → NO debe modificar el evento antiguo.

    Tú: "voy a quedar con Luis en la Plaza de España"
      → ARIS debe GUARDAR un evento NUEVO con
        date_text="mañana", time_text="7", participants=["Luis"],
        location="Plaza de España" (o "la Plaza de España"),
        title que contiene "quedar" y "Luis".
      → El evento antiguo (jueves, 2) debe seguir intacto.

Diseño:

- `OPENAI_API_KEY=""`. Como el primer mensaje NO es un *bare calendar intent*
  ("voy a quedar mañana a las 7" sí aporta fecha y hora), monkey-patcheamos
  `try_structured_user_intent` para simular la respuesta que devolvería el
  motor real: `operation="create_calendar_event"` con `calendar_event`
  parcial (sin título). El completado del turno 2 usa el fallback local
  (sin OpenAI), que infiere `title="quedar con Luis"` desde el verbo.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0217b.py
"""
from __future__ import annotations

import sys
from typing import Any

from _smoke_utils import fresh_engine, header, seed_events, step  # noqa: E402


def _fake_unified_for_turn1(raw: str, candidates: list[dict[str, Any]], focused: Any) -> dict[str, Any]:
    """Simula lo que devolvería `try_structured_user_intent` para el turno 1.

    El motor real, ante "voy a quedar mañana a las 7", devolvería
    `operation="create_calendar_event"` con `date_text="mañana"`,
    `time_text="7"` y `title=""` (no hay título explícito).
    """
    return {
        "operation": "create_calendar_event",
        "confidence": 0.9,
        "needs_clarification": False,
        "clarification_question": None,
        "reason": "smoke v0.21.7b: simulated structured intent",
        "calendar_event": {
            "title": "",
            "date_text": "mañana",
            "time_text": "7",
            "location": None,
            "participants": [],
            "description": None,
            "duration_minutes": None,
        },
        "calendar_query": {
            "requested_field": None,
            "date_text": None,
            "time_text": None,
            "terms": [],
            "target_reference": None,
        },
        "calendar_update": {
            "target_reference": None,
            "target_event_id": None,
            "updates": {},
        },
        "note": {"title": None, "content": None},
        "task": {"title": None, "date_text": None, "time_text": None, "priority": None},
        "missing_fields": ["title"],
    }


def main() -> int:
    header("v0.21.7b pending calendar missing title")
    engine, tmp = fresh_engine(prefix="aris_v0217b_")

    seed_events(
        tmp,
        [
            {
                "id": "fixture-old-luis",
                "title": "cita con Luis",
                "date_text": "jueves",
                "time_text": "2",
                "participants": ["Luis"],
                "created_at": "2026-05-14T08:00:00+00:00",
                "source_text": "cita con Luis",
            }
        ],
    )
    engine._events.set_focused_event_id("fixture-old-luis")

    before_old = engine._events.get_event_by_id("fixture-old-luis")
    assert before_old is not None
    assert before_old.get("date_text") == "jueves"
    assert before_old.get("time_text") == "2"

    import backend.core.assistant_engine as ae_mod

    original = ae_mod.try_structured_user_intent
    call_count = {"n": 0}

    def stub(raw: str, candidates: list[dict[str, Any]], focused: Any) -> Any:
        call_count["n"] += 1
        if call_count["n"] == 1:
            return _fake_unified_for_turn1(raw, candidates, focused)
        return None

    ae_mod.try_structured_user_intent = stub
    try:
        out1 = step(engine, "voy a quedar mañana a las 7")

        assert out1[1] == "ambiguo", f"esperaba ambiguo, vino {out1[1]}"
        text1 = out1[0].lower()
        assert "título" in text1 or "titulo" in text1, (
            f"debe preguntar por el título, vino: {out1[0]!r}"
        )

        pending = engine._pending.get_pending_action()
        assert pending is not None, "debe existir pending_action tras el turno 1"
        assert pending.get("suggested_intent") == "calendario"
        assert pending.get("pending_kind") == "calendar_event_completion"
        assert not (pending.get("title") or "").strip(), (
            f"title debe quedar vacío en el pending, vino {pending.get('title')!r}"
        )
        assert (pending.get("date_text") or "").strip().lower() == "mañana"
        assert (pending.get("time_text") or "").strip() == "7"
        assert "title" in (pending.get("missing_fields") or []), (
            f"missing_fields debe incluir 'title', vino {pending.get('missing_fields')!r}"
        )

        old_after_turn1 = engine._events.get_event_by_id("fixture-old-luis")
        assert old_after_turn1 is not None
        assert old_after_turn1.get("date_text") == "jueves", (
            "el evento antiguo NO debe modificarse en el turno 1"
        )
        assert old_after_turn1.get("time_text") == "2", (
            "el evento antiguo NO debe modificarse en el turno 1"
        )
        all_events_after_turn1 = engine._events.get_events()
        assert len(all_events_after_turn1) == 1, (
            f"no debe crearse evento aún (hay {len(all_events_after_turn1)})"
        )

        out2 = step(engine, "voy a quedar con Luis en la Plaza de España")

        assert out2[1] == "calendario", f"esperaba calendario, vino {out2[1]}"
        payload = out2[2]
        assert isinstance(payload, dict), "payload del turno 2 debe ser dict"

        # Persistimos como hace `main.py` al recibir intent_type=="calendario":
        # el assistant engine NO llama a add_event; eso es responsabilidad
        # del endpoint POST /message. Lo replicamos aquí para verificar el
        # estado real de events.json tras el flujo completo.
        engine._events.add_event(payload)

        title2 = (payload.get("title") or "").lower()
        assert "luis" in title2, f"título del evento nuevo debe contener 'Luis', vino {title2!r}"
        assert "quedar" in title2, (
            f"título del evento nuevo debe reflejar la acción (quedar), vino {title2!r}"
        )

        date2 = (payload.get("date_text") or "").lower()
        assert "mañana" in date2, f"date_text del evento nuevo debe ser 'mañana', vino {date2!r}"
        time2 = (payload.get("time_text") or "").lower()
        assert time2 and ("7" in time2), (
            f"time_text del evento nuevo debe contener 7, vino {time2!r}"
        )
        location2 = (payload.get("location") or "").lower()
        assert "plaza de espa" in location2, (
            f"location debe contener 'Plaza de España', vino {location2!r}"
        )
        participants2 = [str(p).strip().lower() for p in (payload.get("participants") or [])]
        assert any("luis" in p for p in participants2), (
            f"participants debe incluir Luis, vino {participants2!r}"
        )

        old_after_turn2 = engine._events.get_event_by_id("fixture-old-luis")
        assert old_after_turn2 is not None, "el evento antiguo no debe desaparecer"
        assert old_after_turn2.get("date_text") == "jueves", (
            "el evento antiguo NO debe modificarse en el turno 2"
        )
        assert old_after_turn2.get("time_text") == "2", (
            "el evento antiguo NO debe modificarse en el turno 2"
        )

        all_events = engine._events.get_events()
        assert len(all_events) == 2, (
            f"debe haber 2 eventos al final (antiguo + nuevo), hay {len(all_events)}"
        )
        new_events = [e for e in all_events if e.get("id") != "fixture-old-luis"]
        assert len(new_events) == 1
        new_ev = new_events[0]
        assert (new_ev.get("date_text") or "").lower().strip() == "mañana"
        assert "7" in (new_ev.get("time_text") or ""), (
            f"time_text del evento nuevo debe contener 7, vino {new_ev.get('time_text')!r}"
        )

        assert engine._pending.get_pending_action() is None, (
            "pending debe limpiarse tras guardar el evento"
        )
    finally:
        ae_mod.try_structured_user_intent = original

    print("\n[OK] v0.21.7b pending calendar missing title")
    return 0


if __name__ == "__main__":
    sys.exit(main())
