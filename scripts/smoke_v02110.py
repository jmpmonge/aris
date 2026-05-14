"""
Smoke test de v0.21.10 — Bare intents para nota, calendario y tarea.

Bug reproducido en producción (rama v0.21):
    Tú:   nota
    ARIS: ¿Quieres que lo guarde como nota: «nota»?
    Tú:   sí
    ARIS: Confirmado. Lo he guardado como nota.   ← BUG (nota basura)

Causa: el detector de "intención bare" exigía verbo + sustantivo, así que
"nota" sola NO disparaba `_open_note_pending`. GPT (o el fallback) la
interpretaba como contenido literal y se guardaba.

Lo que cubre este smoke test (sin OpenAI):

A. "nota"               → pending note_completion, no se guarda.
B. "una nota"           → mismo resultado.
C. "nota" + "sí"        → "sí" sobre pending vacía pide contenido.
D. "cita"               → pending calendar_event_completion (title="cita").
E. "evento"             → pending calendar_event_completion (title="evento").
F. "tarea"              → pending task_completion, no se crea tarea "tarea".
G. "tarea" + "neurociencia" → crea tarea "neurociencia", FocusStore=task.
H. Evento focalizado previo + "tarea" + "neurociencia"
   → NO actualiza el evento previo.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v02110.py
"""
from __future__ import annotations

import sys

from _smoke_utils import fresh_engine, header, step  # noqa: E402


def caso_a_nota_sola() -> None:
    header("A — 'nota'")
    engine, _ = fresh_engine(prefix="aris_v02110_a_")

    out = step(engine, "nota")
    assert out[1] == "ambiguo", f"esperaba ambiguo, vino {out[1]} | {out[0]!r}"
    assert "nota" in out[0].lower(), f"debe pedir título/contenido, vino {out[0]!r}"
    pending = engine._pending.get_pending_action()
    assert pending is not None, "pending debe estar abierto"
    assert pending.get("pending_kind") == "note_completion", (
        f"pending_kind debe ser note_completion, vino {pending.get('pending_kind')!r}"
    )
    notes = engine._notes_store_for_smoke.get_notes()
    assert len(notes) == 0, "no debe haberse guardado nota"
    print("[OK] A")


def caso_b_una_nota() -> None:
    header("B — 'una nota'")
    engine, _ = fresh_engine(prefix="aris_v02110_b_")

    out = step(engine, "una nota")
    assert out[1] == "ambiguo", f"esperaba ambiguo, vino {out[1]} | {out[0]!r}"
    pending = engine._pending.get_pending_action()
    assert pending is not None
    assert pending.get("pending_kind") == "note_completion"
    print("[OK] B")


def caso_c_nota_si() -> None:
    header("C — 'nota' + 'sí' (no guarda basura)")
    engine, _ = fresh_engine(prefix="aris_v02110_c_")

    step(engine, "nota")
    out = step(engine, "sí")
    assert out[1] in ("ambiguo", "consulta"), (
        f"esperaba ambiguo/consulta, vino {out[1]} | {out[0]!r}"
    )
    text = out[0].lower()
    assert "guardado" not in text, (
        f"NO debe decir 'guardado' (vino {out[0]!r})"
    )
    assert (
        "qué quieres" in text
        or "que quieres" in text
        or "título" in text
        or "titulo" in text
        or "contenido" in text
    ), f"debe pedir contenido, vino {out[0]!r}"

    notes = engine._notes_store_for_smoke.get_notes()
    assert len(notes) == 0, "tras 'sí' sobre pending vacía NO debe haber notas"
    pending = engine._pending.get_pending_action()
    assert pending is not None, "pending debe seguir abierto"
    print("[OK] C")


def caso_d_cita() -> None:
    header("D — 'cita'")
    engine, _ = fresh_engine(prefix="aris_v02110_d_")

    out = step(engine, "cita")
    assert out[1] == "ambiguo", f"esperaba ambiguo, vino {out[1]} | {out[0]!r}"
    pending = engine._pending.get_pending_action()
    assert pending is not None
    assert pending.get("pending_kind") == "calendar_event_completion"
    assert (pending.get("title") or "").lower() == "cita"
    assert len(engine._events.get_events()) == 0
    print("[OK] D")


def caso_e_evento() -> None:
    header("E — 'evento'")
    engine, _ = fresh_engine(prefix="aris_v02110_e_")

    out = step(engine, "evento")
    assert out[1] == "ambiguo", f"esperaba ambiguo, vino {out[1]} | {out[0]!r}"
    text = out[0].lower()
    assert "evento" in text, f"la pregunta debe mencionar evento, vino {out[0]!r}"
    pending = engine._pending.get_pending_action()
    assert pending is not None
    assert pending.get("pending_kind") == "calendar_event_completion"
    assert (pending.get("title") or "").lower() == "evento"
    assert len(engine._events.get_events()) == 0
    print("[OK] E")


def caso_f_tarea() -> None:
    header("F — 'tarea'")
    engine, _ = fresh_engine(prefix="aris_v02110_f_")

    out = step(engine, "tarea")
    assert out[1] == "ambiguo", f"esperaba ambiguo, vino {out[1]} | {out[0]!r}"
    text = out[0].lower()
    assert "título" in text or "titulo" in text or "tarea" in text, (
        f"debe pedir título de tarea, vino {out[0]!r}"
    )
    pending = engine._pending.get_pending_action()
    assert pending is not None
    assert pending.get("pending_kind") == "task_completion", (
        f"pending_kind debe ser task_completion, vino {pending.get('pending_kind')!r}"
    )
    tasks = engine._tasks.get_tasks()
    assert len(tasks) == 0, "no debe haberse creado una tarea 'tarea'"
    print("[OK] F")


def _persist_task_and_focus(engine, payload):
    """Simula el flujo de main.py: persiste la tarea y actualiza el foco."""
    if isinstance(payload, dict):
        saved = engine._tasks.add_task(payload)
    else:
        saved = engine._tasks.add_task(str(payload))
    if isinstance(saved, dict) and saved.get("id"):
        engine.note_entity_persisted(
            kind="task",
            entity_id=str(saved["id"]),
            label=saved.get("title"),
            operation="create_task",
        )
    return saved


def caso_g_tarea_y_titulo() -> None:
    header("G — 'tarea' → 'neurociencia' crea tarea")
    engine, _ = fresh_engine(prefix="aris_v02110_g_")

    step(engine, "tarea")
    out = step(engine, "neurociencia")

    assert out[1] == "tarea", f"esperaba intent=tarea, vino {out[1]} | {out[0]!r}"
    text = out[0].lower()
    assert "neurociencia" in text, (
        f"el ack debe mencionar 'neurociencia', vino {out[0]!r}"
    )
    payload = out[2]
    assert isinstance(payload, dict) and (payload.get("title") or "").lower() == (
        "neurociencia"
    ), f"payload.title debe ser 'neurociencia', vino {payload!r}"

    saved = _persist_task_and_focus(engine, payload)
    assert (saved.get("title") or "").lower() == "neurociencia"

    pending = engine._pending.get_pending_action()
    assert pending is None, "pending debe haberse limpiado"

    focus = engine._focus.get_focus()
    assert focus.get("last_focused_kind") == "task", (
        f"foco debe quedar en task, vino {focus.get('last_focused_kind')!r}"
    )
    assert (focus.get("last_focused_label") or "").lower() == "neurociencia"
    print("[OK] G")


def caso_h_no_contamina_evento() -> None:
    header("H — evento previo + 'tarea' → 'neurociencia' no toca evento")
    engine, _ = fresh_engine(prefix="aris_v02110_h_")

    # Sembramos un evento focalizado previo.
    saved_event = engine._events.add_event(
        {
            "title": "cita con Luis",
            "date_text": "mañana",
            "time_text": "19:00",
            "participants": ["Luis"],
        }
    )
    engine._events.set_focused_event_id(str(saved_event["id"]))
    engine.note_entity_persisted(
        kind="event",
        entity_id=str(saved_event["id"]),
        label="cita con Luis",
        operation="create_event",
    )
    events_before = list(engine._events.get_events())

    step(engine, "tarea")
    out = step(engine, "neurociencia")

    assert out[1] == "tarea", (
        f"esperaba intent=tarea, vino {out[1]} | {out[0]!r}"
    )
    assert "neurociencia" in out[0].lower()
    assert "evento" not in out[0].lower() and "cita" not in out[0].lower(), (
        f"NO debe mencionar evento/cita, vino {out[0]!r}"
    )

    events_after = list(engine._events.get_events())
    assert events_after == events_before, "el evento previo no debe cambiar"
    print("[OK] H")


def main() -> int:
    header("v0.21.10 bare intents")
    caso_a_nota_sola()
    caso_b_una_nota()
    caso_c_nota_si()
    caso_d_cita()
    caso_e_evento()
    caso_f_tarea()
    caso_g_tarea_y_titulo()
    caso_h_no_contamina_evento()
    print("\n[OK] v0.21.10 bare intents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
