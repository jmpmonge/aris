# ARIS

ARIS es una aplicación de asistente personal tipo secretaria inteligente.

El objetivo final es que pueda convertirse en una app móvil para App Store y Android, pero el desarrollo inicial se hará con una web mínima y backend Python para mantener el control.

## Principio del proyecto

Primero se construye el núcleo comprensible.

Después se mejora la interfaz.

Después se podrá crear una app móvil que use el mismo backend.

## Nivel actual

Implementado hasta **interfaz tipo app (Nivel 3)** y **OpenAI solo para intención `consulta` (v0.3 / Nivel 4 parcial)**: nota, tarea y calendario siguen con respuestas locales.

## Análisis estructurado de intención (v0.16)

- Tras el **clasificador por palabras clave** (sin cambios), si no hay coincidencia se puede llamar a **OpenAI** con un único JSON: `intent`, `clean_content`, `date_text`, `confidence`, `needs_confirmation`, `reason`.
- Sin `OPENAI_API_KEY` o si el análisis falla, el comportamiento es el de antes: consulta vía `try_consult_response` o mensaje local.
- **OpenAI no ejecuta guardado** de notas, tareas ni eventos en v0.16: solo las reglas locales (`apunta`, `recuérdame`, `evento`, etc.) disparan `POST /message` → almacenamiento.
- Si OpenAI detecta **consulta**, se responde como consulta habitual (mismo flujo que antes para ese ramal).
- Si OpenAI sugiere **nota, tarea, calendario o ambiguo** (cualquier `confidence`), la respuesta pide **confirmación**, se guarda un **pendiente** en `data/pending_action.json` y el historial usa intent `ambiguo` hasta resolver (ver **v0.17**).

### Cómo probar lo ambiguo (OpenAI activo)

1. Anota el número de elementos en **GET /notes**, **GET /tasks** y **GET /events** (o cuenta líneas en `data/*.json`).
2. Envía por **POST /message** una frase sin palabras clave pero orientada a acción, p. ej. «mañana tengo que ir al dentista».
3. Tras el mensaje de confirmación (`He entendido que podría ser…`), las listas **siguen sin aumentar** hasta que confirmes.
4. El historial registra el primer mensaje con **`ambiguo`**.

## Confirmación de acciones (v0.17)

- Tras una sugerencia ambigua (OpenAI), **`data/pending_action.json`** guarda: `original_text`, `suggested_intent`, `clean_content`, `date_text`, `confidence`, `created_at`.
- **Prioridad**: si hay pendiente, el mensaje se resuelve con **`resolve_pending_reply`** antes que las reglas locales de nota/tarea/evento: no se crean ítems nuevos por palabras clave mientras exista `pending_action`.
- **Capa local (solo inequívoca)**: coincidencia **exacta** del texto normalizado con una palabra corta de confirmación (`sí`/`si`, `vale`, `correcto`, `confirmo`, `adelante`), cancelación (`no`, `cancelar`, `cancela`, `olvídalo`, `déjalo`, … sin frases largas), o **solo** `como nota` / `como tarea` / `como evento` / `como calendario`. Cualquier otra cosa (p. ej. `siguardalo`, `si guardalo`, frases con `no` y `tarea`, `quiero que lo guardes como…`) pasa por **OpenAI** (`try_pending_reply_analysis`) con el contexto del pendiente.
- **OpenAI (respuesta pendiente)**: devuelve JSON con `decision`, `confidence`, `reason`, `clarification_question`. Si `confidence < 0.70`, la decisión del modelo se trata como **necesita aclaración** (no guarda ni cancela). Si la `decision` no es válida, también se pide aclaración.
- **Confirmar** (tras resolver): guarda según `suggested_intent`, limpia el pendiente, «Confirmado. Lo he guardado como …».
- **Cancelar**: limpia el pendiente, «De acuerdo, no lo guardo.», historial como `consulta`.
- **Cambiar tipo** (`save_as_*`): guarda `clean_content` con ese tipo y limpia el pendiente.
- **Aclaración**: no guarda ni cancela; se usa `clarification_question` del modelo si viene; si no, mensaje fijo de opciones (nota / tarea / evento / cancelar).
- **`unknown`**: mantiene el pendiente y responde con mensaje fijo pidiendo guardar, cancelar o indicar tipo (no se aplican reglas normales automáticamente).

### Pruebas rápidas

1. **Ambiguo + confirmación local**: POST «sí» o «vale» exactos → lista crece; `pending_action.json` → `null`.
2. **Ambiguo + cancelación local**: POST «no» exacto → sin altas; pendiente borrado.
3. **Cambio de tipo local**: POST exactamente «como tarea» → tarea con `clean_content` del pendiente.
4. **Voz / frase dudosa**: p. ej. «siguardalo» o «no quiero que lo guardes como tarea» → análisis OpenAI; sin clave o confianza baja → aclaración, sin guardar por palabra «tarea».
5. **Sin pendiente**: «recuérdame…» sigue creando tarea por reglas locales como antes.

### Comando claro (reglas, solo sin `pending_action`)

- Mensajes con **apunta / guarda / nota** → guardado como nota y respuesta provisional de nota.
- **recuérdame / tarea / pendiente** → tarea; **cita / calendario / evento / reunión** → evento.

## Respuesta `POST /message` y ayuda visual (v0.18)

- La respuesta JSON incluye **`ui_hint`** (string o `null`).
- **`confirm_rescue`**: había `pending_action` y la última respuesta del usuario **no** se resolvió de forma segura (`needs_clarification` o `unknown` en `resolve_pending_reply`). El frontend web muestra una tarjeta contextual **Guardar** / **Cancelar** que reenvía `sí` / `no` por el mismo `POST /message`.
- **`null` / ausente**: conversación normal, primera pregunta de confirmación, o pendiente resuelto (confirmar, cancelar, cambio de tipo claro, etc.); no se muestra esa botonera de rescate.

## OpenAI (opcional)

- **`OPENAI_API_KEY`**: si falta o la llamada falla, las consultas usan la respuesta local de refuerzo. Se lee con `os.getenv` tras cargar el archivo `.env` de desarrollo (ver abajo).
- **`OPENAI_MODEL`**: modelo de chat (por defecto `gpt-5.5` si la variable no está definida).
- **`LOG_LEVEL`**: nivel de logging del proceso (`INFO` por defecto). Con **`DEBUG`** verás trazas del flujo de clasificación y del análisis estructurado (nunca se registran claves).

### Variables de entorno en desarrollo (`.env`)

1. Copia la plantilla: **`cp .env.example .env`** (desde la raíz del repositorio).
2. Edita **`.env`** y sustituye el valor de `OPENAI_API_KEY` por tu clave real.
3. **No subas `.env` a Git**: el archivo está listado en **`.gitignore`** (solo conviven en el repo `.env.example` sin secretos).
4. **`LOG_LEVEL`** (opcional): nivel de logging del backend (`DEBUG`, `INFO`, `WARNING`, `ERROR`). Por defecto **`INFO`**. Usa **`LOG_LEVEL=DEBUG`** para ver llamadas a OpenAI y resultados estructurados (sin claves).

## Voz en el navegador (v0.4)

- El botón de **micrófono** usa la **Web Speech API** del navegador: el audio se transcribe **solo en cliente** y el texto se envía con el mismo flujo que **Enviar** (`POST /message`).
- Suele requerir **HTTPS** o `localhost` y un navegador compatible (p. ej. Chrome). No se envía audio al backend.

## Salida por voz (v0.5)

- Opción **«Leer respuestas»** usa **`speechSynthesis`** del navegador: tras una respuesta exitosa de `POST /message`, se lee el texto de ARIS en voz alta (sin subir audio al servidor).
- **«Detener voz»** cancela la lectura actual. Si el navegador no soporta síntesis, se muestra un mensaje claro en pantalla.

## Objetivo del Nivel 1

Crear una web sencilla que permita:

- escribir un mensaje
- enviarlo a un backend Python/FastAPI
- clasificarlo de forma simple
- responder como asistente
- simular nota, tarea, calendario o consulta

## Estructura actual permitida

backend/
├── main.py
├── core/
│   ├── assistant_engine.py
│   └── openai_client.py
├── models/
│   └── assistant_message.py
└── storage/
    └── history_store.py

frontend/
├── index.html
├── style.css
└── app.js

## Niveles futuros

### Nivel 2
Guardar historial local o en archivo JSON.

### Nivel 3
Mejorar interfaz visual tipo app.

### Nivel 4
Conectar OpenAI API.

### Nivel 5
Añadir voz.

### Nivel 6
Base de datos real.

### Nivel 7
Crear app móvil con Flutter o tecnología equivalente conectada al mismo backend.

## Regla de oro

Si un archivo no puede explicarse en una frase, todavía no debe existir.
