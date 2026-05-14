from backend.core.openai_client import (
    try_consult_response,
    try_structured_intent_analysis,
)


class AssistantEngine:
    """Procesa mensajes: reglas locales (único guardado automático); OpenAI solo análisis/consulta."""

    _KW_NOTA = ("nota", "apunta", "guarda")
    _KW_TAREA = ("tarea", "recuérdame", "pendiente")
    _KW_CALENDARIO = ("cita", "calendario", "evento", "reunión")

    _CONSULTA_LOCAL = (
        "He entendido tu consulta. Más adelante la conectaré con el núcleo de IA."
    )

    _CONFIRMATION_REPLY = (
        "Creo que esto podría ser una tarea o evento, pero necesito confirmación antes de guardarlo."
    )

    def process_message(self, text: str) -> tuple[str, str, str | None]:
        """
        Devuelve (respuesta, intent_type, texto_para_guardar | None).
        Solo las reglas locales pueden devolver nota/tarea/calendario con guardado;
        el tercer valor será None y main usará el texto del usuario al guardar.
        Tras OpenAI nunca se guarda: consulta → intent consulta; acción posible → intent ambiguo.
        """
        raw = (text or "").strip()
        if not raw:
            return ("Escribe un mensaje con contenido.", "consulta", None)

        t = raw.lower()
        if any(k in t for k in self._KW_NOTA):
            return (
                "He guardado esta nota provisionalmente.",
                "nota",
                None,
            )
        if any(k in t for k in self._KW_TAREA):
            return (
                "He creado esta tarea provisional.",
                "tarea",
                None,
            )
        if any(k in t for k in self._KW_CALENDARIO):
            return (
                "He preparado este evento provisional.",
                "calendario",
                None,
            )

        analysis = try_structured_intent_analysis(raw)
        if analysis is None:
            reply = try_consult_response(raw)
            if reply:
                return (reply, "consulta", None)
            return (self._CONSULTA_LOCAL, "consulta", None)

        intent = analysis["intent"]
        clean = (analysis.get("clean_content") or "").strip()
        query_text = clean or raw

        if intent == "consulta":
            reply = try_consult_response(query_text)
            if reply:
                return (reply, "consulta", None)
            return (self._CONSULTA_LOCAL, "consulta", None)

        # nota / tarea / calendario / ambiguo desde OpenAI: no guardar en v0.16 (solo confirmación).
        return (self._CONFIRMATION_REPLY, "ambiguo", None)
