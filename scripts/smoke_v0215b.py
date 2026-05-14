"""
Smoke test de v0.21.5b — guard contra modificación automática tras revisión
de duplicados / solapamientos.

Reproduce el bug histórico:
    Tú: "qué tengo para mañana"
    ARIS: síntesis con duplicados/solapamiento → "¿revisemos cuál debe quedar?"
    Tú: "sí mantén solo la cita con el médico"
    ANTES → motor unificado clasificaba como update_calendar_event y MODIFICABA
            un evento (mezclando location/participants de otros).
    AHORA → ARIS responde prudente y events.json queda INTACTO.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0215b.py
"""
from __future__ import annotations

import sys

from _smoke_utils import fixture_event, fresh_engine, header, seed_events, step  # noqa: E402


def main() -> int:
    header("v0.21.5b agenda review guard")
    engine, tmp = fresh_engine(prefix="aris_v0215b_")

    seed_events(
        tmp,
        [
            fixture_event("CITA MAÑANA CON EL MEDICO A LAS 14:30", time_text="14:30"),
            fixture_event("cita en el hospital con el doctor Cabrera", time_text="14:30"),
            fixture_event("cita con Luis", time_text="14:30"),
        ],
    )

    out1 = step(engine, "qué tengo para mañana")
    assert out1[1] == "consulta"
    assert "?" in out1[0], "la síntesis debe proponer revisar"

    before = (tmp / "events.json").read_text(encoding="utf-8")

    # Mensaje que antes provocaba update_calendar_event.
    out2 = step(engine, "sí mantén solo la cita con el médico")
    assert out2[1] == "consulta"
    low2 = out2[0].lower()
    assert "actualizado" not in low2, "NO debe decir 'He actualizado'"
    assert any(
        s in low2
        for s in (
            "no voy a tocar",
            "no borro",
            "no fusion",
            "limpieza confirmada",
            "no edito",
        )
    ), f"debe responder con la frase prudente del guard (vino: {out2[0]!r})"

    after = (tmp / "events.json").read_text(encoding="utf-8")
    assert before == after, "events.json se ha modificado tras la revisión"

    # También cubrir "hazlo directamente" y "sí reestructura melo todo".
    for msg in ("hazlo directamente", "sí reestructura melo todo"):
        out = step(engine, msg)
        assert "actualizado" not in out[0].lower()
        assert (tmp / "events.json").read_text(encoding="utf-8") == before

    print("\n[OK] v0.21.5b agenda review guard")
    return 0


if __name__ == "__main__":
    sys.exit(main())
