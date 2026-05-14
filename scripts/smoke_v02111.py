"""
Smoke test de v0.21.11 — Bare intent con "poner" y ack con participantes.

Bug A reproducido en producción (rama v0.21):
    Tú:   quiero poner una cita
    ARIS: ¿Qué tipo de cita quieres poner, con Luis o con el médico?   ← BUG

Causa: _BARE_INTENT_VERBS no incluía verbos como "poner" / "pon" / "fija" /
"coloca" / "establece" / "mete". El motor unificado clasificaba el mensaje
como query_calendar y, con OpenAI activo, traía contexto cerrado.

Bug B reproducido en producción (rama v0.21):
    Evento guardado con participants=["Francisco"], pero ack:
    ARIS: He guardado el evento «una cita» para el día 20 a las 8 en Barcelona.   ← falta "con Francisco"

Causa: _saved_calendar_ack solo añadía title/date/time/location y avisos de
ausencia, pero nunca incluía participants cuando los había.

Lo que cubre este smoke test (sin OpenAI):

A. "quiero poner una cita"   → bare → pending calendar, pregunta neutra,
                                sin Luis ni médico.
B. "pon una cita"            → bare → mismo resultado.
C. Ack con participants      → "He guardado ... con Francisco."
D. Ack sin duplicar          → title "cita con Francisco" + participants=["Francisco"]
                                → "Francisco" aparece una sola vez en el ack.

Uso:
    source .venv/bin/activate
    python scripts/smoke_v02111.py
"""
from __future__ import annotations

import sys

from _smoke_utils import fresh_engine, header, step  # noqa: E402


def _assert_neutral_calendar_pending(out, *, label: str) -> None:
    assert out[1] == "ambiguo", (
        f"{label}: esperaba intent=ambiguo (pending abierta), vino "
        f"{out[1]} | {out[0]!r}"
    )
    text = out[0].lower()
    assert "para qué día" in text or "para que dia" in text, (
        f"{label}: la pregunta debe ser neutra ('¿Para qué día...?'), vino "
        f"{out[0]!r}"
    )
    assert "luis" not in text, (
        f"{label}: NO debe mencionar 'Luis' (contexto cerrado), vino {out[0]!r}"
    )
    assert "médico" not in text and "medico" not in text, (
        f"{label}: NO debe mencionar 'médico' (contexto cerrado), vino "
        f"{out[0]!r}"
    )


def caso_a_quiero_poner_una_cita() -> None:
    header("A — 'quiero poner una cita' → bare neutro")
    engine, _ = fresh_engine(prefix="aris_v02111_a_")
    out = step(engine, "quiero poner una cita")
    _assert_neutral_calendar_pending(out, label="A")
    pending = engine._pending.get_pending_action()
    assert pending is not None, "A: pending debe quedar abierta"
    assert pending.get("pending_kind") == "calendar_event_completion", (
        f"A: pending_kind debe ser calendar_event_completion, vino "
        f"{pending.get('pending_kind')!r}"
    )
    assert len(engine._events.get_events()) == 0, (
        "A: no debe haber eventos guardados"
    )
    print("[OK] A")


def caso_b_pon_una_cita() -> None:
    header("B — 'pon una cita' → bare neutro")
    engine, _ = fresh_engine(prefix="aris_v02111_b_")
    out = step(engine, "pon una cita")
    _assert_neutral_calendar_pending(out, label="B")
    pending = engine._pending.get_pending_action()
    assert pending is not None and pending.get("pending_kind") == (
        "calendar_event_completion"
    ), f"B: pending_kind incorrecto, vino {pending!r}"
    print("[OK] B")


def caso_b2_otros_verbos_bare() -> None:
    """Sanity check de los otros verbos pedidos: fija, coloca, establece, mete."""
    header("B2 — fija / coloca / establece / mete → bare neutro")
    for msg in (
        "fija una reunión",
        "coloca un evento",
        "establece una cita",
        "mete una cita",
    ):
        engine, _ = fresh_engine(prefix="aris_v02111_b2_")
        out = step(engine, msg)
        assert out[1] == "ambiguo", (
            f"B2 {msg!r}: esperaba ambiguo, vino {out[1]} | {out[0]!r}"
        )
        text = out[0].lower()
        assert "para qué día" in text or "para que dia" in text, (
            f"B2 {msg!r}: pregunta debe ser neutra, vino {out[0]!r}"
        )
    print("[OK] B2")


def caso_c_ack_con_participantes() -> None:
    header("C — ack incluye 'con Francisco'")
    engine, _ = fresh_engine(prefix="aris_v02111_c_")
    payload = {
        "title": "una cita",
        "date_text": "el día 20",
        "time_text": "8",
        "location": "Barcelona",
        "participants": ["Francisco"],
    }
    ack = engine._saved_calendar_ack(
        payload, "es una cita para el día 20 a las 8 con Francisco"
    )
    print(f"ACK> {ack}")
    assert "Francisco" in ack, f"C: el ack debe mencionar 'Francisco', vino {ack!r}"
    assert "Barcelona" in ack, f"C: el ack debe mencionar 'Barcelona', vino {ack!r}"
    assert "No tengo guardado con quién es" not in ack, (
        f"C: no debe decir que falta participante, vino {ack!r}"
    )
    assert "una cita" in ack
    # Forma exacta del caso real:
    assert ack == (
        "He guardado el evento «una cita» para el día 20 a las 8 en "
        "Barcelona con Francisco."
    ), f"C: ack final no coincide con el esperado, vino {ack!r}"
    print("[OK] C")


def caso_d_ack_sin_duplicar_participantes() -> None:
    header("D — title ya contiene 'Francisco' → no duplicar en ack")
    engine, _ = fresh_engine(prefix="aris_v02111_d_")
    payload = {
        "title": "cita con Francisco",
        "date_text": "el día 20",
        "time_text": "8",
        "location": "Barcelona",
        "participants": ["Francisco"],
    }
    ack = engine._saved_calendar_ack(payload, "cita con Francisco")
    print(f"ACK> {ack}")
    assert ack.lower().count("francisco") == 1, (
        f"D: 'Francisco' debe aparecer una sola vez en el ack, vino {ack!r}"
    )
    assert "No tengo guardado con quién es" not in ack
    print("[OK] D")


def caso_e_ack_multi_participantes() -> None:
    """Refuerzo: dos participantes, ninguno en el título → 'con Ana y Luis'."""
    header("E — multi participantes formateados como 'con A y B'")
    engine, _ = fresh_engine(prefix="aris_v02111_e_")
    payload = {
        "title": "cita",
        "date_text": "mañana",
        "time_text": "7",
        "participants": ["Ana", "Luis"],
    }
    ack = engine._saved_calendar_ack(payload, "cita")
    print(f"ACK> {ack}")
    assert "con Ana y Luis" in ack, (
        f"E: debe formatear 'con Ana y Luis', vino {ack!r}"
    )
    assert "No tengo guardado con quién es" not in ack
    print("[OK] E")


def caso_f_ack_sin_participantes_aviso() -> None:
    """Sanity check: sin participants → mantiene el aviso 'No tengo guardado con quién es.'"""
    header("F — sin participants → mantiene aviso de ausencia")
    engine, _ = fresh_engine(prefix="aris_v02111_f_")
    payload = {
        "title": "cita",
        "date_text": "mañana",
        "time_text": "7",
        "location": "Madrid",
    }
    ack = engine._saved_calendar_ack(payload, "cita")
    print(f"ACK> {ack}")
    assert "No tengo guardado con quién es" in ack, (
        f"F: debe avisar de la ausencia de participante, vino {ack!r}"
    )
    print("[OK] F")


def main() -> int:
    header("v0.21.11 bare poner and participant ack")
    caso_a_quiero_poner_una_cita()
    caso_b_pon_una_cita()
    caso_b2_otros_verbos_bare()
    caso_c_ack_con_participantes()
    caso_d_ack_sin_duplicar_participantes()
    caso_e_ack_multi_participantes()
    caso_f_ack_sin_participantes_aviso()
    print("\n[OK] v0.21.11 bare poner and participant ack")
    return 0


if __name__ == "__main__":
    sys.exit(main())
