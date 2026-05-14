"""
Smoke test de v0.21.4c — intercepción de bare calendar intent y completado
de la pending mínima con la respuesta del usuario.

Caso reproducido:
    Tú: "agéndame una cita para"
    ARIS: "¿Para qué día, a qué hora y con quién o dónde es la cita?"
    Tú: "el jueves a las 2 con Luis"
    ARIS: guarda evento {title≈"cita con Luis", date≈"jueves", time≈"14:00",
                         participants=["Luis"]} sin actualizar nada antiguo.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v0214c.py
"""
from __future__ import annotations

import sys

from _smoke_utils import fresh_engine, header, step  # noqa: E402


def main() -> int:
    header("v0.21.4c bare calendar")
    engine, _ = fresh_engine(prefix="aris_v0214c_")

    out1 = step(engine, "agéndame una cita para")
    assert out1[1] == "ambiguo", f"esperaba ambiguo, vino {out1[1]}"
    text1 = out1[0].lower()
    assert "día" in text1 or "dia" in text1, "debe preguntar por el día"
    assert "hora" in text1, "debe preguntar por la hora"
    assert "?" in out1[0], "debe ser una pregunta"

    # Pending debe ser de calendario, marcada como completion.
    pending = engine._pending.get_pending_action()
    assert pending is not None, "debe haber pending_action de calendario"
    assert pending.get("suggested_intent") == "calendario"
    assert pending.get("pending_kind") == "calendar_event_completion"

    out2 = step(engine, "el jueves a las 2 con Luis")
    assert out2[1] == "calendario", f"esperaba calendario, vino {out2[1]}"
    payload = out2[2]
    assert isinstance(payload, dict), "payload debe ser dict"

    title = (payload.get("title") or "").lower()
    assert "luis" in title, f"título debe contener 'Luis' (vino {title!r})"

    date_text = (payload.get("date_text") or "").lower()
    assert "jueves" in date_text, f"date_text debe contener 'jueves' (vino {date_text!r})"

    time_text = (payload.get("time_text") or "").lower()
    # Aceptamos cualquier representación razonable: "2", "2:00" o "14:00".
    assert time_text and ("2" in time_text or "14" in time_text), (
        f"time_text debe contener 2 o 14 (vino {time_text!r})"
    )

    participants = [str(p).strip().lower() for p in (payload.get("participants") or [])]
    assert any("luis" in p for p in participants), (
        f"participants debe incluir Luis (vino {participants!r})"
    )

    # No debe quedar pending tras el guardado.
    assert engine._pending.get_pending_action() is None, "pending debe limpiarse"

    print("\n[OK] v0.21.4c bare calendar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
