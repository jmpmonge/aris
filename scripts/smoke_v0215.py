"""
Smoke test de v0.21.5 — inferencia y síntesis de agenda.

Eventos sembrados:
    - "Visitar el Museo de Bellas Artes mañana"
    - "CITA MAÑANA CON EL MEDICO A LAS 14:30" @14:30
    - "cita a las 2:30" @2:30
    - "cita a las a las 2:30" @2:30
    - "puedes decirme qué citas tengo mañana a las 2:30" @2:30 (sospechosa)

Verifica:
    - La respuesta no es una lista cruda del JSON.
    - Detecta o menciona duplicados / solapamiento / revisión.
    - La pregunta guardada por error NO se promueve como evento principal.
    - events.json temporal queda intacto.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0215.py
"""
from __future__ import annotations

import sys

from _smoke_utils import fixture_event, fresh_engine, header, seed_events, step  # noqa: E402


def main() -> int:
    header("v0.21.5 agenda synthesis")
    engine, tmp = fresh_engine(prefix="aris_v0215_")

    seed_events(
        tmp,
        [
            fixture_event("Visitar el Museo de Bellas Artes mañana"),
            fixture_event("CITA MAÑANA CON EL MEDICO A LAS 14:30", time_text="14:30"),
            fixture_event("cita a las 2:30", time_text="2:30"),
            fixture_event("cita a las a las 2:30", time_text="2:30"),
            fixture_event(
                "puedes decirme qué citas tengo mañana a las 2:30",
                time_text="2:30",
            ),
        ],
    )

    before = (tmp / "events.json").read_text(encoding="utf-8")

    out = step(engine, "qué tengo mañana")
    assert out[1] == "consulta", f"esperaba consulta, vino {out[1]}"

    low = out[0].lower()

    # 1) No debe ser la lista cruda separada por ";".
    raw_dump_signal = "; cita a las 2:30; cita a las"
    assert raw_dump_signal not in low, "no debe volcar la lista cruda del JSON"

    # 2) Debe mencionar elementos clave.
    assert "museo" in low, "debe mencionar el museo"
    assert "cita" in low, "debe mencionar las citas"

    # 3) Debe haber síntesis: duplicados / solapamiento / revisión.
    inferential_signals = (
        "duplicad",
        "solapamiento",
        "solapa",
        "revisar",
        "revisemos",
        "varias entradas",
        "entradas que parecen",
        "posible",
    )
    assert any(s in low for s in inferential_signals), (
        f"debe haber síntesis inferencial (signals={inferential_signals!r})"
    )

    # 4) La pregunta guardada por error no debe ser el evento principal:
    # no aparece como entrada destacada.
    assert "puedes decirme" not in low, (
        "una entrada tipo pregunta no debe promoverse como evento"
    )

    # 5) events.json no se ha modificado por la síntesis.
    after = (tmp / "events.json").read_text(encoding="utf-8")
    assert before == after, "la síntesis no debe modificar events.json"

    print("\n[OK] v0.21.5 agenda synthesis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
