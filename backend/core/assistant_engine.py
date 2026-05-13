from backend.core.openai_client import try_consult_response


class AssistantEngine:
    """Procesa mensajes: reglas locales; consulta opcionalmente con OpenAI."""

    _KW_NOTA = ("nota", "apunta", "guarda")
    _KW_TAREA = ("tarea", "recuérdame", "pendiente")
    _KW_CALENDARIO = ("cita", "calendario", "evento", "reunión")

    _CONSULTA_LOCAL = (
        "He entendido tu consulta. Más adelante la conectaré con el núcleo de IA."
    )

    def process_message(self, text: str) -> tuple[str, str]:
        t = text.lower()
        if any(k in t for k in self._KW_NOTA):
            return (
                "He guardado esta nota provisionalmente.",
                "nota",
            )
        if any(k in t for k in self._KW_TAREA):
            return (
                "He creado esta tarea provisional.",
                "tarea",
            )
        if any(k in t for k in self._KW_CALENDARIO):
            return (
                "He preparado este evento provisional.",
                "calendario",
            )

        reply = try_consult_response(text)
        if reply:
            return (reply, "consulta")
        return (self._CONSULTA_LOCAL, "consulta")
