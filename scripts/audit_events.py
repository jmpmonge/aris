"""
Auditoría local NO destructiva de `data/events.json`.

Solo lee, analiza e imprime un informe en consola. No borra, no fusiona, no
archiva, no modifica nada. No requiere `OPENAI_API_KEY`. No llama a OpenAI.

Detecta:

  A. Duplicados probables       — misma fecha + misma hora + títulos similares.
  B. Solapamientos              — misma fecha + misma hora con títulos distintos.
  C. Entradas sospechosas       — el título parece una pregunta guardada por error.
  D. Eventos incompletos        — falta date_text / time_text (y location/participants
                                  cuando el título es genérico como "cita").
  E. Eventos antiguos o pobres  — solo {id, title, created_at}, sin campos
                                  estructurados.

Uso:
    python scripts/audit_events.py
    python scripts/audit_events.py --json

Salida con `--json`: imprime el informe completo como JSON (utf-8). Útil para
filtrar con `jq` o procesarlo desde otro script.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Reutilizamos helpers ya existentes en EventsStore (solo lectura/normalización).
from backend.storage.events_store import EventsStore  # noqa: E402

EVENTS_PATH = REPO_ROOT / "data" / "events.json"

# Campos "estructurados" que distinguen un evento moderno de uno antiguo/pobre.
_STRUCTURED_FIELDS: tuple[str, ...] = (
    "date_text",
    "time_text",
    "location",
    "participants",
    "description",
    "source_text",
    "confidence",
    "needs_confirmation",
    "updated_at",
    "duration_minutes",
)

# Títulos que el motor considera genéricos: si solo el título es uno de estos,
# faltarle location/participants es señal de incompleto.
_GENERIC_TITLES = frozenset({"cita", "reunion", "reunión", "evento", "encuentro"})

# Patrones de pregunta para reforzar `is_question_like` con más casos vistos
# en producción (la lista de _QUESTION_LIKE_PREFIXES del store es algo más
# corta).
_QUESTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, flags=re.IGNORECASE)
    for p in (
        r"^puedes\s+decirme\b",
        r"\bqu[eé]\s+tengo\b",
        r"\ba\s+qu[eé]\s+hora\b",
        r"\bd[oó]nde\b",
        r"\bcon\s+qui[eé]n\b",
        r"\bcu[aá]ndo\b",
        r"\breestruct[uú]ra(?:melo|me)?\b",
        r"\b(?:res[uú]me|res[uú]melo|sintetiza)\b",
        r"\bno\s+has\s+anotado\b",
        r"\?\s*$",
    )
)


def _read_events() -> list[dict[str, Any]] | None:
    if not EVENTS_PATH.is_file():
        return None
    try:
        with EVENTS_PATH.open(encoding="utf-8") as fp:
            data = json.load(fp)
    except (json.JSONDecodeError, OSError) as err:
        print(f"ERROR leyendo {EVENTS_PATH}: {err}")
        return []
    if not isinstance(data, list):
        return []
    return [e for e in data if isinstance(e, dict)]


def _norm_date(value: Any) -> str:
    if value is None:
        return ""
    return EventsStore._normalize_search_text(str(value).replace("ñ", "n"))


def _norm_title(value: Any) -> str:
    return EventsStore.normalize_title_text(value)


def _norm_time(value: Any) -> str:
    return EventsStore.normalize_time_text(value)


def _is_question_like(ev: dict[str, Any]) -> tuple[bool, str]:
    """Wrapper sobre EventsStore.is_question_like + patrones extra."""
    if EventsStore.is_question_like(ev):
        return True, "store.is_question_like coincide"
    for key in ("title", "source_text"):
        v = ev.get(key)
        if not isinstance(v, str):
            continue
        for pat in _QUESTION_PATTERNS:
            if pat.search(v):
                return True, f"patrón {pat.pattern!r} en {key}"
    return False, ""


def _is_poor(ev: dict[str, Any]) -> bool:
    """True si solo tiene id, title, created_at (sin nada estructurado)."""
    return not any(ev.get(k) for k in _STRUCTURED_FIELDS)


def _missing_for_event(ev: dict[str, Any]) -> list[str]:
    missing: list[str] = []
    if not (ev.get("date_text") or "").strip():
        missing.append("date_text")
    if not (ev.get("time_text") or "").strip():
        missing.append("time_text")
    title = (ev.get("title") or "").strip()
    if _norm_title(title) in _GENERIC_TITLES or title.lower() in _GENERIC_TITLES:
        if not (ev.get("location") or "").strip():
            missing.append("location")
        parts = ev.get("participants")
        if not (isinstance(parts, list) and any(str(p).strip() for p in parts)):
            missing.append("participants")
    return missing


def _short_id(eid: Any) -> str:
    s = str(eid or "").strip()
    return s[:8] if s else "??"


def _ev_brief(ev: dict[str, Any]) -> str:
    return (
        f"id={_short_id(ev.get('id'))} | "
        f"title={(ev.get('title') or '')[:60]!r} | "
        f"date={(ev.get('date_text') or '')[:30]!r} | "
        f"time={(ev.get('time_text') or '')[:10]!r}"
    )


def _group_duplicates(events: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Agrupa por (title_norm, time_norm, date_norm). Devuelve grupos con >=2."""
    buckets: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for ev in events:
        key = (
            _norm_title(ev.get("title")),
            _norm_time(ev.get("time_text")),
            _norm_date(ev.get("date_text")),
        )
        if not any(key):
            continue
        buckets.setdefault(key, []).append(ev)
    return [g for g in buckets.values() if len(g) >= 2]


def _detect_overlaps(events: list[dict[str, Any]]) -> list[tuple[str, str, list[dict[str, Any]]]]:
    """Solapamientos: misma date+time con títulos normalizados distintos.

    Devuelve [(date_label, time_label, eventos_del_grupo), ...].
    """
    by_time: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for ev in events:
        d = _norm_date(ev.get("date_text"))
        t = _norm_time(ev.get("time_text"))
        if not d or not t:
            continue
        by_time.setdefault((d, t), []).append(ev)
    out: list[tuple[str, str, list[dict[str, Any]]]] = []
    for (d, t), items in by_time.items():
        titles = {_norm_title(e.get("title")) for e in items if _norm_title(e.get("title"))}
        if len(titles) >= 2:
            # Etiqueta legible (la del primer evento del grupo).
            label_date = str(items[0].get("date_text") or d)
            label_time = str(items[0].get("time_text") or t)
            out.append((label_date, label_time, items))
    return out


def _detect_suspicious(events: list[dict[str, Any]]) -> list[tuple[dict[str, Any], str]]:
    found: list[tuple[dict[str, Any], str]] = []
    for ev in events:
        is_q, reason = _is_question_like(ev)
        if is_q:
            found.append((ev, reason))
    return found


def _detect_incomplete(events: list[dict[str, Any]]) -> list[tuple[dict[str, Any], list[str]]]:
    out: list[tuple[dict[str, Any], list[str]]] = []
    for ev in events:
        m = _missing_for_event(ev)
        if m:
            out.append((ev, m))
    return out


def _detect_poor(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [ev for ev in events if _is_poor(ev)]


# ---------------------------------------------------------------------------
# Render
# ---------------------------------------------------------------------------


def _print_text_report(events: list[dict[str, Any]], report: dict[str, Any]) -> None:
    print("ARIS — Auditoría local de eventos")
    print(f"Archivo: {EVENTS_PATH}")
    print(f"Total de eventos: {len(events)}")
    print()

    dup_groups: list[list[dict[str, Any]]] = report["duplicates"]
    print("[1] Duplicados probables")
    if not dup_groups:
        print("  (ninguno)")
    else:
        for i, group in enumerate(dup_groups, start=1):
            print(f"- Grupo {i}:")
            print("  Motivo: misma fecha/hora y títulos parecidos.")
            print("  Eventos:")
            for ev in group:
                print(f"  - {_ev_brief(ev)}")
    print()

    overlaps: list[tuple[str, str, list[dict[str, Any]]]] = report["overlaps"]
    print("[2] Posibles solapamientos")
    if not overlaps:
        print("  (ninguno)")
    else:
        for d, t, items in overlaps:
            print(f"- Fecha/hora: {d} {t}")
            print("  Eventos:")
            for ev in items:
                print(f"  - {_ev_brief(ev)}")
    print()

    susp: list[tuple[dict[str, Any], str]] = report["suspicious"]
    print("[3] Entradas sospechosas")
    if not susp:
        print("  (ninguna)")
    else:
        for ev, reason in susp:
            print(f"- {_ev_brief(ev)}")
            print(f"  Motivo: {reason}.")
    print()

    incomp: list[tuple[dict[str, Any], list[str]]] = report["incomplete"]
    print("[4] Eventos incompletos")
    if not incomp:
        print("  (ninguno)")
    else:
        for ev, missing in incomp:
            print(f"- {_ev_brief(ev)}")
            print(f"  Faltan: {', '.join(missing)}")
    print()

    poor: list[dict[str, Any]] = report["poor"]
    print("[5] Eventos antiguos o poco estructurados")
    if not poor:
        print("  (ninguno)")
    else:
        for ev in poor:
            print(f"- {_ev_brief(ev)}")
            print("  Motivo: no tiene campos estructurados (date_text, time_text, etc.).")
    print()

    print("Resumen:")
    print(f"- Duplicados probables: {len(dup_groups)} grupos")
    print(f"- Solapamientos: {len(overlaps)}")
    print(f"- Sospechosos: {len(susp)}")
    print(f"- Incompletos: {len(incomp)}")
    print(f"- Antiguos/pobres: {len(poor)}")
    print()
    print("No se ha modificado ningún dato.")


def _build_json_report(events: list[dict[str, Any]], report: dict[str, Any]) -> dict[str, Any]:
    return {
        "file": str(EVENTS_PATH),
        "total_events": len(events),
        "duplicates": [
            {
                "group": i,
                "events": [
                    {
                        "id": e.get("id"),
                        "title": e.get("title"),
                        "date_text": e.get("date_text"),
                        "time_text": e.get("time_text"),
                    }
                    for e in group
                ],
            }
            for i, group in enumerate(report["duplicates"], start=1)
        ],
        "overlaps": [
            {
                "date_text": d,
                "time_text": t,
                "events": [
                    {
                        "id": e.get("id"),
                        "title": e.get("title"),
                    }
                    for e in items
                ],
            }
            for d, t, items in report["overlaps"]
        ],
        "suspicious": [
            {
                "id": ev.get("id"),
                "title": ev.get("title"),
                "reason": reason,
            }
            for ev, reason in report["suspicious"]
        ],
        "incomplete": [
            {
                "id": ev.get("id"),
                "title": ev.get("title"),
                "missing": missing,
            }
            for ev, missing in report["incomplete"]
        ],
        "poor": [
            {"id": ev.get("id"), "title": ev.get("title")} for ev in report["poor"]
        ],
        "summary": {
            "duplicate_groups": len(report["duplicates"]),
            "overlaps": len(report["overlaps"]),
            "suspicious": len(report["suspicious"]),
            "incomplete": len(report["incomplete"]),
            "poor": len(report["poor"]),
        },
        "modified_data": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Auditoría local no destructiva de data/events.json."
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Imprime el informe como JSON en lugar de texto.",
    )
    args = parser.parse_args(argv)

    events = _read_events()
    if events is None:
        print(f"No existe {EVENTS_PATH}")
        return 0
    if not events:
        print("data/events.json no contiene eventos válidos.")
        return 0

    report = {
        "duplicates": _group_duplicates(events),
        "overlaps": _detect_overlaps(events),
        "suspicious": _detect_suspicious(events),
        "incomplete": _detect_incomplete(events),
        "poor": _detect_poor(events),
    }

    if args.as_json:
        out = _build_json_report(events, report)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        _print_text_report(events, report)

    return 0


if __name__ == "__main__":
    sys.exit(main())
