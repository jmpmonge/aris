# ARIS

ARIS es una aplicación de asistente personal tipo secretaria inteligente: **frontend estático (HTML/CSS/JS)** y **backend FastAPI** que clasifica mensajes, puede usar **OpenAI** para consultas y análisis estructurado de intención, y persiste **historial, notas, tareas y eventos** en ficheros JSON locales.

Documentación complementaria: **[Estado actual](docs/ESTADO_ACTUAL_ARIS.md)** · **[Changelog](docs/CHANGELOG_ARIS.md)** · versiones en **`docs/versions/`**.

## Estado actual del proyecto (hasta v0.21; estabilización v0.19)

- **Backend FastAPI**: rutas REST, CORS para desarrollo, logging configurable.
- **Frontend**: una sola página (`frontend/`) sin framework; consume la API del backend.
- **OpenAI** (opcional): consultas cuando no hay keywords locales; **análisis estructurado** para frases ambiguas (**sin guardado automático desde la IA** en ese ramal; se pide confirmación y se crea **`pending_action`**).
- **Entrada de voz (v0.4)**: transcripción en el navegador (Web Speech API); el audio no sube al servidor. En **v0.20** el micrófono va **dentro del input** (botón contextual mic/enviar).
- **Salida de voz (v0.5; refinada en v0.20)**: `speechSynthesis`. En **v0.20** la lectura automática **solo** ocurre si el mensaje **entró por voz**; no hay «Leer respuestas» ni «Detener» en la vista principal.
- **Historial (v0.6+)**: persistido y expuesto vía `GET /history`. En **v0.20** el bloque **Reciente** en Inicio muestra el **hilo completo** (scroll) cargado desde esa API; no hay botón dedicado en la barra inferior como en la antigua fila de controles (detalle en `docs/versions/v0.20.md`).
- **Notas y tareas (v0.6+)**: JSON + `GET`; listado en UI desde v0.7.
- **Completar tareas (v0.8/v0.9)**: API y frontend.
- **Borrar notas/tareas (v0.10/v0.11)** y **editar (v0.12/v0.13)**: API y frontend.
- **Eventos (v0.14/v0.15; v0.21)**: almacenamiento local y listado en frontend. En **v0.21** un **motor estructurado unificado** (`try_structured_user_intent` + `try_resolve_calendar_query`, con `try_agenda_context_reasoning` para follow-ups y `try_complete_pending_calendar_event` para completar pendings) clasifica crear/consultar/actualizar bajo un contrato JSON cerrado; GPT general solo entra si la operación es `general_query`. Incluye síntesis de agenda, detección local de duplicados/solapamientos/sospechosos, smoke tests (`scripts/smoke_all.py`) y auditoría local no destructiva (`scripts/audit_events.py`). Los datos salen de **GET /events**; la UI detallada de campos es **v0.22**.
- **`pending_action` (v0.17)**: confirmación inteligente de acciones ambiguas; el siguiente mensaje resuelve el pendiente antes que las reglas sueltas de keywords.
- **`ui_hint` (v0.18)**: señal `confirm_rescue` para una botonera mínima **Guardar / Cancelar** solo cuando la respuesta al pendiente no se entiende con seguridad.
- **Configuración**: fichero **`.env`** (plantilla **`.env.example`**); variables `OPENAI_API_KEY`, `OPENAI_MODEL`, `LOG_LEVEL`.

## Arranque rápido

**Backend** (desde la raíz del repo):

```bash
cd /Users/jose/proyectos/Aris
source .venv/bin/activate
uvicorn backend.main:app --reload
```

- API: **http://127.0.0.1:8000**
- Documentación interactiva (Swagger): **http://127.0.0.1:8000/docs**

**Frontend**:

```bash
cd /Users/jose/proyectos/Aris/frontend
python3 -m http.server 5500
```

- Interfaz: **http://127.0.0.1:5500**

## Variables de entorno

1. Copia la plantilla: **`cp .env.example .env`**
2. Edita **`.env`**: pon tu **`OPENAI_API_KEY`** si quieres IA real.
3. **`OPENAI_MODEL`**: en `.env.example` se sugiere `gpt-4o-mini`. Si **omités** la variable, el código usa un valor por defecto interno (p. ej. `gpt-5.5` en `backend/core/openai_client.py`).
4. **`LOG_LEVEL`**: `INFO`, `DEBUG`, etc.
5. **No subas `.env`** a Git (está en `.gitignore`).

## Endpoints actuales

| Método | Ruta |
|--------|------|
| GET | `/health` |
| POST | `/message` |
| GET | `/history` |
| GET | `/notes` |
| PATCH | `/notes/{note_id}` |
| DELETE | `/notes/{note_id}` |
| GET | `/tasks` |
| PATCH | `/tasks/{task_id}` |
| PATCH | `/tasks/{task_id}/complete` |
| DELETE | `/tasks/{task_id}` |
| GET | `/events` |

## Análisis estructurado de intención (v0.16)

- Tras el **clasificador por palabras clave**, si no hay coincidencia se puede llamar a **OpenAI** con JSON: `intent`, `clean_content`, `date_text`, `confidence`, `needs_confirmation`, `reason`.
- Sin `OPENAI_API_KEY` o si el análisis falla, el comportamiento cae a consulta local o mensaje genérico.
- **La IA no guarda sola** notas/tareas/eventos en ese flujo: las reglas locales (`apunta`, `recuérdame`, `evento`, etc.) siguen disparando guardado directo **solo sin** `pending_action` activo o tras confirmación.
- Si OpenAI detecta **consulta**, se responde como consulta habitual.
- Si sugiere **nota, tarea, calendario o ambiguo**, se pide **confirmación** y se escribe **`data/pending_action.json`**; el historial puede registrar intent **`ambiguo`** hasta resolver (v0.17).

### Cómo probar lo ambiguo (OpenAI activo)

1. Cuenta elementos en **GET /notes**, **GET /tasks**, **GET /events**.
2. **POST /message** con una frase sin keywords pero orientada a acción, p. ej. «mañana tengo que ir al dentista».
3. Tras la pregunta de confirmación, las listas **no** aumentan hasta que confirmes.
4. El historial puede mostrar **`ambiguo`** en ese tramo.

## Confirmación de acciones (v0.17)

- **`pending_action`** guarda: `original_text`, `suggested_intent`, `clean_content`, `date_text`, `confidence`, `created_at`.
- **Prioridad**: con pendiente abierto, el mensaje se resuelve con **`resolve_pending_reply`** antes que keywords sueltas de nota/tarea/evento.
- **Capa local (solo inequívoca)**: confirmación (`sí`/`si`, `vale`, …), cancelación corta, o texto exactamente `como nota` / `como tarea` / `como evento` / `como calendario`. Lo demás puede ir a **OpenAI** (`try_pending_reply_analysis`).
- **Umbral de confianza** (p. ej. menor que 0,70): se pide aclaración sin guardar ni cancelar.
- **Confirmar / cancelar / save_as_***: ejecuta y limpia el pendiente cuando corresponde.

### Comando claro (reglas, solo **sin** `pending_action`)

- **apunta / guarda / nota** → nota · **recuérdame / tarea / pendiente** → tarea · **cita / calendario / evento / reunión** → evento.

## Respuesta `POST /message` y ayuda visual (v0.18)

- La respuesta incluye **`ui_hint`** (string o `null`).
- **`confirm_rescue`**: había `pending_action` y la respuesta del usuario generó **`needs_clarification`** o **`unknown`** (o equivalente); el frontend puede mostrar **Guardar** / **Cancelar** que reenvían **`sí`** / **`no`** por el mismo `POST /message`.
- **`null`**: conversación normal, primera confirmación, o pendiente resuelto; **no** se muestra esa botonera de rescate.

## Voz en el navegador (v0.4 + v0.20)

- **Micrófono**: Web Speech API; HTTPS o `localhost`; compatible p. ej. con Chrome. **v0.20:** icono de **micrófono / enviar** integrado en la misma cápsula que el campo de mensaje (vacío → mic; con texto → enviar).
- **Lectura de respuestas**: `speechSynthesis`. **v0.20:** **solo** se reproduce automáticamente la respuesta cuando el mensaje **entró por voz**; si se escribe y envía por texto, **no** se lee en voz alta. No hay controles de «Leer respuestas» ni «Detener» en la interfaz principal; una nueva respuesta por voz **cancela** la lectura anterior si aún estaba activa.

## Pruebas mínimas recomendadas

- Enviar una **consulta** (con o sin OpenAI).
- Crear **nota**, **tarea** y **evento** vía mensajes con keywords (sin pendiente bloqueando).
- Ver **notas**, **tareas** y **eventos** en la UI (navegación inferior) o vía GET; listado largo de **historial** vía GET `/history` (la UI de historial completo sin botón dedicado en v0.20 — ver documentación de versión).
- **Editar** y **borrar** nota y tarea; **completar** tarea.
- Frase **ambigua** con API: comprobar **`pending_action`**, confirmar con «sí» o cancelar con «no».
- Tras aclaración ambigua, si aparece **`ui_hint: "confirm_rescue"`**, usar la botonera y verificar que envía `sí` / `no`.
- **v0.20:** enviar **por texto** y comprobar que la respuesta **no** se lee sola; enviar **por voz** y comprobar que **sí** se lee (si el navegador permite síntesis).

## Estructura principal del repositorio

```
backend/
├── main.py
├── core/
│   ├── assistant_engine.py
│   ├── openai_client.py
│   └── logging_setup.py
├── models/
│   └── assistant_message.py
└── storage/
    ├── history_store.py
    ├── notes_store.py
    ├── tasks_store.py
    ├── events_store.py
    └── pending_action_store.py

frontend/
├── index.html
├── style.css
└── app.js

docs/
├── CHANGELOG_ARIS.md
├── ESTADO_ACTUAL_ARIS.md
└── versions/
```

Los datos de ejecución viven bajo **`data/`** (ignorado por Git; ver `.gitignore`).

## Línea de producto a largo plazo

El objetivo declarado es eventualmente una **app móvil** en tiendas; hoy el alcance es una **web mínima** y un **núcleo de backend** claro y versionado.

## Regla de oro

Cada archivo debe tener un propósito claro y documentable; ante la duda, preferir simplicidad antes que capas innecesarias.
