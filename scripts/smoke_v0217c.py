"""
Smoke test de v0.21.7c — título fragmentario y ack sin duplicar.

Bugs cubiertos:

A. Cuando el usuario responde "cita con" a la pregunta "¿Qué título quieres
   para el evento?", ARIS NO debe guardar el evento: el título está colgado
   en preposición. Debe pedir el complemento (participante o lugar).

B. Cuando se actualiza un evento cuyo título ya contiene los participantes
   ("cita con Luis", participants=["Luis"]), el ack NO debe terminar con
   " con Luis" extra: produciría "cita con Luis ... con Luis".

Diseño:

- `OPENAI_API_KEY=""`. El primer turno se simula vía monkey-patch de
  `try_complete_pending_calendar_event` (lo que GPT habría devuelto
  para "cita con": title="cita con"). El segundo turno usa el fallback
  local real, que extrae participants=["Luis"] desde "con Luis", y
  `_apply_completion_updates` fusiona el título a "cita con Luis".

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0217c.py
"""
from __future__ import annotations

import sys
from typing import Any

from _smoke_utils import fresh_engine, header, step  # noqa: E402


def _seed_pending_calendar(engine: Any) -> None:
    """Simula el estado tras v0.21.7b: pending de calendario con title=null,
    date_text='mañana', time_text='7' y missing=['title']."""
    pending = {
        "original_text": "voy a quedar mañana a las 7",
        "suggested_intent": "calendario",
        "pending_kind": "calendar_event_completion",
        "clean_content": "voy a quedar mañana a las 7",
        "title": None,
        "date_text": "mañana",
        "time_text": "7",
        "location": None,
        "description": None,
        "participants": [],
        "duration_minutes": None,
        "confidence": None,
        "missing_fields": ["title"],
        "created_at": "2026-05-14T18:30:00+00:00",
        "calendar_structured": True,
    }
    engine._pending.save_pending_action(pending)


def main() -> int:
    header("v0.21.7c fragmentary title")
    engine, _ = fresh_engine(prefix="aris_v0217c_")

    _seed_pending_calendar(engine)

    import backend.core.assistant_engine as ae_mod

    # Turno 1: simulamos lo que GPT devolvería para "cita con":
    # title literal "cita con" — colgado en preposición.
    original_complete = ae_mod.try_complete_pending_calendar_event

    def stub_complete_turn1(raw: str, pending: dict) -> dict[str, Any]:
        return {
            "intent": "complete_pending_event",
            "updates": {
                "title": "cita con",
                "date_text": None,
                "time_text": None,
                "location": None,
                "participants": [],
                "description": None,
                "duration_minutes": None,
            },
            "confidence": 0.85,
            "missing_fields": [],
            "reason": "smoke v0.21.7c: simulated GPT extraction of 'cita con'",
        }

    ae_mod.try_complete_pending_calendar_event = stub_complete_turn1
    try:
        out1 = step(engine, "cita con")
    finally:
        ae_mod.try_complete_pending_calendar_event = original_complete

    assert out1[1] == "ambiguo", (
        f"esperaba ambiguo (no debe guardar), vino {out1[1]} | {out1[0]!r}"
    )
    text1 = out1[0].lower()
    assert "guardado" not in text1, (
        f"NO debe decir 'guardado'; el título está incompleto. Vino: {out1[0]!r}"
    )
    assert ("quién" in text1 or "quien" in text1 or "dónde" in text1 or "donde" in text1), (
        f"debe preguntar con quién/dónde, vino: {out1[0]!r}"
    )

    pending = engine._pending.get_pending_action()
    assert pending is not None, "pending debe conservarse tras 'cita con'"
    assert (pending.get("title") or "").strip().lower() == "cita con", (
        f"pending.title debe ser 'cita con', vino {pending.get('title')!r}"
    )
    missing = pending.get("missing_fields") or []
    assert "participants_or_location" in missing, (
        f"missing_fields debe incluir participants_or_location, vino {missing!r}"
    )

    all_events = engine._events.get_events()
    assert len(all_events) == 0, (
        f"no debe haberse guardado ningún evento (hay {len(all_events)})"
    )

    out2 = step(engine, "con Luis")
    assert out2[1] == "calendario", (
        f"esperaba calendario en turno 2, vino {out2[1]} | {out2[0]!r}"
    )
    payload = out2[2]
    assert isinstance(payload, dict), "payload debe ser dict"

    title2 = (payload.get("title") or "").lower()
    assert "luis" in title2, f"título debe contener 'Luis', vino {title2!r}"
    assert "cita" in title2, f"título debe conservar 'cita', vino {title2!r}"

    participants2 = [str(p).strip().lower() for p in (payload.get("participants") or [])]
    assert any("luis" in p for p in participants2), (
        f"participants debe incluir Luis, vino {participants2!r}"
    )

    ack2 = out2[0]
    luis_count = ack2.lower().count("luis")
    assert luis_count == 1, (
        f"el ack NO debe repetir 'Luis'; aparece {luis_count} vez(ces) en {ack2!r}"
    )

    engine._events.add_event(payload)
    assert engine._pending.get_pending_action() is None, (
        "pending debe limpiarse tras guardar"
    )

    new_events = engine._events.get_events()
    assert len(new_events) == 1
    new_ev = new_events[0]
    ev_id = new_ev["id"]

    updated = engine._events.update_event(ev_id, {"time_text": "8"})
    assert updated is not None
    ack_update = engine._updated_event_ack(updated, "mejor a las 8")
    luis_in_ack = ack_update.lower().count("luis")
    assert luis_in_ack == 1, (
        f"el ack de update NO debe repetir 'Luis'; aparece {luis_in_ack} vez(ces) "
        f"en {ack_update!r}"
    )
    assert "actualizado" in ack_update.lower()

    title_only_event = {"id": "x", "title": "cita con Luis", "participants": ["Luis"]}
    summary = engine._format_event_summary_dedup(title_only_event)
    assert summary.lower().count("luis") == 1, (
        f"_format_event_summary_dedup NO debe repetir 'Luis' (vino {summary!r})"
    )

    title_with_loc = {
        "id": "y",
        "title": "comida en La Tagliatella",
        "location": "La Tagliatella",
    }
    summary_loc = engine._format_event_summary_dedup(title_with_loc)
    assert summary_loc.lower().count("tagliatella") == 1, (
        f"_format_event_summary_dedup NO debe repetir el lugar (vino {summary_loc!r})"
    )

    print("\n[OK] v0.21.7c fragmentary title")
    return 0


if __name__ == "__main__":
    sys.exit(main())
