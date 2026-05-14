"""
Ejecuta todos los smoke tests del motor estructurado de ARIS en orden.

Uso:
    source .venv/bin/activate
    python scripts/smoke_all.py

Salida esperada (cuando todo pasa):
    ARIS smoke tests
    [OK] v0.21.4c bare calendar
    [OK] v0.21.4d structured notes
    [OK] v0.21.5  agenda synthesis
    [OK] v0.21.5b agenda review guard
    [OK] v0.21.7b pending calendar missing title
    [OK] v0.21.7c fragmentary title
    [OK] v0.21.9 multi-entity focus
    [OK] v0.21.10 bare intents
    [OK] v0.21.11 bare poner and participant ack

Si falla alguno, se muestra el nombre del script, código de salida y la salida
completa, y `smoke_all.py` termina con código 1.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent

SUITES: list[tuple[str, str]] = [
    ("v0.21.4c bare calendar", "smoke_v0214c.py"),
    ("v0.21.4d structured notes", "smoke_v0214d.py"),
    ("v0.21.5  agenda synthesis", "smoke_v0215.py"),
    ("v0.21.5b agenda review guard", "smoke_v0215b.py"),
    ("v0.21.7b pending calendar missing title", "smoke_v0217b.py"),
    ("v0.21.7c fragmentary title", "smoke_v0217c.py"),
    ("v0.21.9 multi-entity focus", "smoke_v0219.py"),
    ("v0.21.10 bare intents", "smoke_v02110.py"),
    ("v0.21.11 bare poner and participant ack", "smoke_v02111.py"),
]


def run_one(script: str) -> tuple[int, str]:
    env = os.environ.copy()
    env["OPENAI_API_KEY"] = ""  # fuerza fallback local determinista.
    res = subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script)],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(SCRIPTS_DIR.parent),
    )
    output = (res.stdout or "") + (res.stderr or "")
    return res.returncode, output


def main() -> int:
    print("ARIS smoke tests")
    failed: list[tuple[str, str, str]] = []
    for label, script in SUITES:
        code, output = run_one(script)
        if code == 0:
            print(f"[OK]   {label}")
        else:
            print(f"[FAIL] {label}  ({script}, exit={code})")
            failed.append((label, script, output))

    if failed:
        print("\n--- Detalle de fallos ---")
        for label, script, output in failed:
            print(f"\n### {label} ({script})")
            print(output.rstrip())
        return 1

    print("\nTodo verde.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
