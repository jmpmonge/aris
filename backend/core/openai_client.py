"""Llamada mínima a OpenAI para respuestas tipo «consulta». Sin clave o con error → None."""

import os
from typing import Optional

_SYSTEM = (
    "Eres ARIS, asistente personal. Responde siempre en español, de forma breve y útil "
    "(como mucho unas pocas frases). Sin intros largas ni disculpas innecesarias."
)


def try_consult_response(user_text: str) -> Optional[str]:
    key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not key:
        return None

    model = (os.getenv("OPENAI_MODEL") or "gpt-5.5").strip() or "gpt-5.5"
    text = (user_text or "").strip()
    if not text:
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=key)
        completion = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _SYSTEM},
                {"role": "user", "content": text},
            ],
            max_tokens=400,
            temperature=0.6,
        )
        raw = completion.choices[0].message.content
        if raw is None:
            return None
        out = str(raw).strip()
        return out or None
    except Exception:
        return None
