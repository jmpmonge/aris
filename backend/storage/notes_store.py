import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class NotesStore:
    """Notas en data/notes.json (sin base de datos)."""

    def __init__(self, file_path: Path | None = None) -> None:
        if file_path is None:
            root = Path(__file__).resolve().parent.parent.parent
            file_path = root / "data" / "notes.json"
        self._path = file_path

    def _ensure_parent(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> list:
        if not self._path.is_file():
            return []
        with open(self._path, encoding="utf-8") as fp:
            return json.load(fp)

    def _save(self, items: list) -> None:
        self._ensure_parent()
        with open(self._path, "w", encoding="utf-8") as fp:
            json.dump(items, fp, ensure_ascii=False, indent=2)

    def add_note(self, content: str) -> dict:
        items = self._load()
        note = {
            "id": str(uuid.uuid4()),
            "content": content,
            "created_at": _utc_iso(),
        }
        items.append(note)
        self._save(items)
        return note

    def get_notes(self) -> list:
        return self._load()

    def delete_note(self, note_id: str) -> bool:
        items = self._load()
        kept = [n for n in items if n.get("id") != note_id]
        if len(kept) == len(items):
            return False
        self._save(kept)
        return True

    def update_note(self, note_id: str, content: str) -> dict | None:
        items = self._load()
        for n in items:
            if n.get("id") == note_id:
                n["content"] = content
                self._save(items)
                return n
        return None
