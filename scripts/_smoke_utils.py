"""
Utilidades compartidas para los smoke tests de v0.21.

Diseño:
- No dependen de `OPENAI_API_KEY`. La fuerzan a "" antes de importar el motor
  para que los flujos usen sus fallbacks locales deterministas.
- Construyen `AssistantEngine` con stores temporales (Pending, Events) sobre
  rutas dentro de un `tempfile.mkdtemp()`. Nunca tocan `data/`.
- Para las pruebas que necesitan notas u otras stores, se montan también con
  rutas temporales.
"""
from __future__ import annotations

import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

# Importante: desactivar la clave ANTES de importar nada del backend para que
# todos los flujos usen el fallback local determinista.
os.environ["OPENAI_API_KEY"] = ""

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def fresh_engine(prefix: str = "aris_smoke_") -> tuple[Any, Path]:
    """Crea un AssistantEngine completamente aislado en un tempdir.

    Devuelve `(engine, tmpdir)`. El tmpdir contiene `events.json`,
    `pending.json`, `notes.json`, `tasks.json` y, desde v0.21.9,
    `focus.json` cuando se establece, todos sobre el tempdir.
    """
    from backend.core.assistant_engine import AssistantEngine
    from backend.storage.events_store import EventsStore
    from backend.storage.focus_store import FocusStore
    from backend.storage.notes_store import NotesStore
    from backend.storage.pending_action_store import PendingActionStore
    from backend.storage.tasks_store import TasksStore

    tmp = Path(tempfile.mkdtemp(prefix=prefix))
    (tmp / "events.json").write_text("[]", encoding="utf-8")
    (tmp / "notes.json").write_text("[]", encoding="utf-8")
    (tmp / "tasks.json").write_text("[]", encoding="utf-8")

    pending_store = PendingActionStore(file_path=tmp / "pending.json")
    focus_store = FocusStore(file_path=tmp / "focus.json")
    tasks_store = TasksStore(file_path=tmp / "tasks.json")
    notes_store = NotesStore(file_path=tmp / "notes.json")

    engine = AssistantEngine(
        pending_store=pending_store,
        focus_store=focus_store,
        tasks_store=tasks_store,
        notes_store=notes_store,
    )
    # EventsStore se monta aparte para tener su propio path temporal aislado.
    engine._events = EventsStore(file_path=tmp / "events.json")
    # Exponemos referencias para que los tests puedan inspeccionarlas.
    engine._notes_store_for_smoke = notes_store  # type: ignore[attr-defined]
    engine._tasks_store_for_smoke = tasks_store  # type: ignore[attr-defined]
    engine._focus_store_for_smoke = focus_store  # type: ignore[attr-defined]
    return engine, tmp


def fixture_event(
    title: str,
    *,
    time_text: str | None = None,
    date_text: str = "mañana",
    source_text: str | None = None,
) -> dict[str, Any]:
    ev: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "title": title,
        "date_text": date_text,
        "created_at": "2026-05-14T18:00:00+00:00",
        "source_text": source_text or title,
    }
    if time_text:
        ev["time_text"] = time_text
    return ev


def seed_events(tmp: Path, events: list[dict[str, Any]]) -> None:
    import json

    (tmp / "events.json").write_text(
        json.dumps(events, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def header(title: str) -> None:
    print()
    print("=" * len(title))
    print(title)
    print("=" * len(title))


def step(engine: Any, msg: str) -> tuple[str, str, Any, Any]:
    out = engine.process_message(msg)
    print(f"USER> {msg}")
    print(f"ARIS> ({out[1]}) {out[0]}")
    if isinstance(out[2], dict):
        print(f"  payload: {out[2]}")
    return out
