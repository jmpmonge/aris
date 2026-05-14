"""
Smoke test de v0.21.4d — notas estructuradas con título inferido y contenido
no inventado.

Casos:
    1. "quiero una nota" → ARIS pide título o contenido.
    2. "una reflexión sobre la condensación de significantes..." → toma como
       título, NO inventa contenido, pide contenido.
    3. "podría tratarse de una convergencia..." → guarda la nota con título
       pendiente y contenido casi literal.
    4. Sin pending, "explícame X" → no guarda nota automáticamente.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0214d.py
"""
from __future__ import annotations

import sys

from _smoke_utils import fresh_engine, header, step  # noqa: E402


def main() -> int:
    header("v0.21.4d structured notes")
    engine, _ = fresh_engine(prefix="aris_v0214d_")

    # Caso 1 — nota sin contenido.
    out1 = step(engine, "quiero una nota")
    assert out1[1] == "ambiguo"
    text1 = out1[0].lower()
    assert "título" in text1 or "titulo" in text1 or "contenido" in text1, (
        "debe pedir título o contenido"
    )
    pending = engine._pending.get_pending_action()
    assert pending and pending.get("pending_kind") == "note_completion", (
        f"pending debe ser note_completion (vino {pending!r})"
    )

    # Caso 2 — solo tema/título.
    out2 = step(
        engine,
        "una reflexión sobre la condensación de significantes en las neuronas biológicas",
    )
    assert out2[1] == "ambiguo", f"esperaba ambiguo, vino {out2[1]}"
    pending = engine._pending.get_pending_action()
    assert pending is not None, "pending debe seguir activa"
    title = (pending.get("title") or "").lower()
    assert "condensaci" in title and "significantes" in title, (
        f"título inferido debe incluir 'condensación' y 'significantes' (vino {title!r})"
    )
    assert pending.get("content") in (None, ""), "no debe inventar contenido"
    low2 = out2[0].lower()
    assert "tomo como" in low2 and ("contenido" in low2 or "?" in out2[0]), (
        "debe responder con la fórmula del título y pedir contenido"
    )

    # Caso 3 — contenido posterior.
    out3 = step(
        engine,
        "podría tratarse de una convergencia de señales simbólicas sobre patrones neuronales estables",
    )
    assert out3[1] == "nota", f"esperaba nota, vino {out3[1]}"
    payload = out3[2]
    assert isinstance(payload, dict)
    assert (payload.get("title") or "").lower().startswith("reflexión"), (
        f"título debe arrancar con 'Reflexión' (vino {payload.get('title')!r})"
    )
    content = (payload.get("content") or "").lower()
    assert "convergencia" in content and "señales simbólicas" in content, (
        f"contenido debe venir del usuario (vino {content!r})"
    )
    assert engine._pending.get_pending_action() is None, "pending debe limpiarse"

    # Caso 4 — consulta general sin pending: no debe guardar nota automáticamente.
    engine2, tmp2 = fresh_engine(prefix="aris_v0214d_consulta_")
    out4 = step(engine2, "explícame la condensación de significantes en las neuronas biológicas")
    # No exigimos un texto concreto (sin red el motor responde con un mensaje
    # genérico). Lo que sí exigimos es que NO se haya creado nota ni pending
    # de nota.
    assert engine2._pending.get_pending_action() is None, "no debe abrir pending"
    notes_path = tmp2 / "notes.json"
    notes = notes_path.read_text(encoding="utf-8").strip()
    assert notes in ("[]", ""), "no debe haber notas guardadas"

    print("\n[OK] v0.21.4d structured notes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
