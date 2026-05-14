"""
Smoke test de v0.21.9 — Foco operativo multi-entidad.

Bug reproducido en producción (rama v0.21):
    Tú: quiero crear una tarea sobre neurociencia
    ARIS: He creado la tarea «neurociencia».
    Tú: pero tienes que ponerle contenido
    ARIS: ¿Qué contenido deseas añadir a la cita con Luis?     ← BUG

Causa raíz: solo existía foco mono-entidad (focused_event_id). Tras crear
una tarea, los mensajes pronominales reincidían sobre el evento focalizado.

Lo que cubre este smoke test:

Caso 1: tras crear una tarea, el foco operativo apunta a kind="task".
Caso 2: mensaje pronominal ("pero tienes que ponerle contenido") abre un
        pending de descripción de tarea (no un update de evento).
Caso 3: el siguiente mensaje se interpreta como descripción literal y
        actualiza la tarea con `description`.
Caso 4: con un focused_event_id viejo, el foco operativo de tarea sigue
        siendo el ganador para mensajes pronominales.
Caso 5: "no es a la cita con Luis, es a la tarea" NO actualiza el evento.
        Se redirige al foco de tarea.

Diseño:
- `OPENAI_API_KEY=""` → fallback determinista local.
- Stores temporales (tempdir). No toca `data/`.
- El test simula la persistencia que normalmente hace `main.py`:
  llama `tasks_store.add_task(...)` y luego `engine.note_entity_persisted(...)`.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0219.py
"""
from __future__ import annotations

import sys
import uuid

from _smoke_utils import fresh_engine, header, step  # noqa: E402


def _persist_task_and_focus(engine, title: str) -> dict:
    """Replica el flujo de main.py: persiste la tarea y registra el foco."""
    saved = engine._tasks.add_task({"title": title})
    engine.note_entity_persisted(
        kind="task",
        entity_id=str(saved["id"]),
        label=saved.get("title"),
        operation="create_task",
    )
    return saved


def _persist_event_and_focus(
    engine,
    *,
    title: str,
    date_text: str = "mañana",
    time_text: str = "19:00",
    participants: list[str] | None = None,
) -> dict:
    payload = {
        "title": title,
        "date_text": date_text,
        "time_text": time_text,
        "participants": participants or [],
        "source_text": title,
    }
    saved = engine._events.add_event(payload)
    engine._events.set_focused_event_id(str(saved["id"]))
    engine.note_entity_persisted(
        kind="event",
        entity_id=str(saved["id"]),
        label=saved.get("title"),
        operation="create_event",
    )
    return saved


def caso1_focus_tras_crear_tarea() -> None:
    header("Caso 1 — foco tras crear tarea")
    engine, _ = fresh_engine(prefix="aris_v0219_c1_")

    saved = _persist_task_and_focus(engine, "neurociencia")
    focus = engine._focus.get_focus()
    assert focus.get("last_focused_kind") == "task", (
        f"esperaba kind=task, vino {focus.get('last_focused_kind')!r}"
    )
    assert focus.get("last_focused_id") == str(saved["id"]), (
        f"id de foco no coincide: {focus.get('last_focused_id')!r} vs {saved['id']!r}"
    )
    label = (focus.get("last_focused_label") or "").lower()
    assert "neurociencia" in label, (
        f"label debe contener 'neurociencia', vino {label!r}"
    )
    print("[OK] Caso 1")


def caso2_pronominal_pide_contenido_a_tarea() -> None:
    header("Caso 2 — pronominal abre pending de descripción de tarea")
    engine, _ = fresh_engine(prefix="aris_v0219_c2_")

    _persist_task_and_focus(engine, "neurociencia")

    out = step(engine, "pero tienes que ponerle contenido")
    assert out[1] == "ambiguo", (
        f"esperaba ambiguo (pending abierta), vino {out[1]} | {out[0]!r}"
    )
    text = out[0].lower()
    assert "tarea" in text and "neurociencia" in text, (
        f"la pregunta debe mencionar la tarea «neurociencia», vino {out[0]!r}"
    )
    assert "cita" not in text, (
        f"NO debe mencionar 'cita', vino {out[0]!r}"
    )

    pending = engine._pending.get_pending_action()
    assert pending is not None, "pending debe estar abierto"
    assert pending.get("pending_kind") == "task_description_completion", (
        f"pending_kind debe ser task_description_completion, vino "
        f"{pending.get('pending_kind')!r}"
    )
    print("[OK] Caso 2")


def caso3_agrega_descripcion_a_tarea() -> None:
    header("Caso 3 — añadir contenido actualiza description")
    engine, _ = fresh_engine(prefix="aris_v0219_c3_")

    saved = _persist_task_and_focus(engine, "neurociencia")

    step(engine, "pero tienes que ponerle contenido")
    out = step(
        engine,
        "revisar la relación entre plasticidad neuronal y aprendizaje simbólico",
    )
    assert out[1] in ("consulta", "tarea"), (
        f"esperaba consulta/tarea tras completar, vino {out[1]} | {out[0]!r}"
    )
    text = out[0].lower()
    assert "actualizado" in text or "guardado" in text or "añadido" in text, (
        f"el ack debe confirmar la actualización, vino {out[0]!r}"
    )

    assert engine._pending.get_pending_action() is None, (
        "el pending debe limpiarse tras completar"
    )

    task = engine._tasks.get_task_by_id(str(saved["id"]))
    assert task is not None, "tarea debe seguir existiendo"
    desc = (task.get("description") or "").lower()
    assert "plasticidad" in desc and "aprendizaje" in desc, (
        f"la tarea debe tener description con el texto del usuario; vino {desc!r}"
    )

    focus = engine._focus.get_focus()
    assert focus.get("last_focused_kind") == "task", (
        f"el foco debe seguir en kind=task tras update, vino "
        f"{focus.get('last_focused_kind')!r}"
    )
    assert focus.get("last_operation") == "update_task", (
        f"last_operation debe ser update_task, vino {focus.get('last_operation')!r}"
    )
    print("[OK] Caso 3")


def caso4_evento_focalizado_no_contamina() -> None:
    header("Caso 4 — evento focalizado no contamina cuando foco es tarea")
    engine, _ = fresh_engine(prefix="aris_v0219_c4_")

    # Hay un evento focalizado (legado del calendario).
    _persist_event_and_focus(
        engine,
        title="cita con Luis",
        date_text="mañana",
        time_text="19:00",
        participants=["Luis"],
    )

    # Tras crearlo, el foco multi-entidad apunta al evento. Pero ahora el
    # usuario crea una tarea y el foco debe migrar.
    task = _persist_task_and_focus(engine, "neurociencia")
    focus_after_task = engine._focus.get_focus()
    assert focus_after_task.get("last_focused_kind") == "task", (
        f"esperaba foco=task tras crear tarea, vino "
        f"{focus_after_task.get('last_focused_kind')!r}"
    )

    # Confirmamos que el focused_event_id LEGADO sigue ahí (no lo tocamos).
    assert engine._events.get_focused_event_id() is not None, (
        "focused_event_id legado debe seguir apuntando al evento"
    )

    events_before = list(engine._events.get_events())
    out = step(engine, "pero tienes que ponerle contenido")
    assert out[1] == "ambiguo", (
        f"esperaba ambiguo, vino {out[1]} | {out[0]!r}"
    )
    text = out[0].lower()
    assert "tarea" in text and "neurociencia" in text, (
        f"debe referirse a la tarea, no a la cita; vino {out[0]!r}"
    )
    assert "luis" not in text, (
        f"NO debe mencionar 'Luis' ni la cita; vino {out[0]!r}"
    )

    events_after = list(engine._events.get_events())
    assert events_after == events_before, (
        "el evento NO debe haberse modificado"
    )
    # Y la tarea sigue intacta tras la pregunta.
    assert engine._tasks.get_task_by_id(str(task["id"])) is not None
    print("[OK] Caso 4")


def caso5_reasignacion_explicita_no_actualiza_evento() -> None:
    header("Caso 5 — 'no es a la cita, es a la tarea' no actualiza evento")
    engine, _ = fresh_engine(prefix="aris_v0219_c5_")

    _persist_event_and_focus(
        engine,
        title="cita con Luis",
        date_text="mañana",
        time_text="19:00",
        participants=["Luis"],
    )
    _persist_task_and_focus(engine, "neurociencia")

    events_before = list(engine._events.get_events())
    out = step(engine, "no es a la cita con Luis, es a la tarea")

    text = out[0].lower()
    assert "actualizado el evento" not in text, (
        f"NO debe actualizar evento; vino {out[0]!r}"
    )
    # Debe redirigir al contexto de la tarea focalizada (neurociencia) y
    # abrir pending de descripción.
    assert "tarea" in text and "neurociencia" in text, (
        f"debe redirigir explícitamente a la tarea «neurociencia», vino {out[0]!r}"
    )

    events_after = list(engine._events.get_events())
    assert events_after == events_before, (
        "el evento NO debe haberse modificado"
    )

    pending = engine._pending.get_pending_action()
    assert pending is not None and pending.get("pending_kind") == "task_description_completion", (
        f"el pending debe ser task_description_completion, vino "
        f"{pending and pending.get('pending_kind')!r}"
    )
    print("[OK] Caso 5")


def main() -> int:
    header("v0.21.9 multi-entity focus")
    caso1_focus_tras_crear_tarea()
    caso2_pronominal_pide_contenido_a_tarea()
    caso3_agrega_descripcion_a_tarea()
    caso4_evento_focalizado_no_contamina()
    caso5_reasignacion_explicita_no_actualiza_evento()
    print("\n[OK] v0.21.9 multi-entity focus")
    return 0


if __name__ == "__main__":
    # silenciar `uuid` no usado si en algún momento se elimina el helper.
    _ = uuid
    sys.exit(main())
