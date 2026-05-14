# Estado actual de ARIS

Documento de referencia rápida (alineado con la línea de versiones hasta **v0.18** y estabilización **v0.19**). La narrativa histórica detallada está en `docs/versions/v0.*.md` y `docs/CHANGELOG_ARIS.md`.

## Qué es ARIS ahora

Asistente personal **web + backend Python**: el usuario escribe o dicta en el navegador; **FastAPI** clasifica el mensaje, puede usar **OpenAI** para consultas y análisis estructurado de intención, y persiste **historial, notas, tareas y eventos** en JSON bajo `data/` (ignorado por Git). Hay un flujo de **confirmación** para acciones ambiguas vía `pending_action` y una señal **`ui_hint`** para mostrar en el cliente una botonera mínima de rescate solo cuando la respuesta al pendiente no se entiende con seguridad.

## Qué puede hacer

| Ámbito | Descripción breve |
|--------|-------------------|
| Chat | `POST /message`: respuesta del asistente, intent registrado en historial y, si aplica, alta de nota/tarea/evento según clasificación. |
| OpenAI | Consultas y análisis estructurado (intención ambigua sin guardado directo desde el modelo); resolución de respuestas al pendiente con umbral de confianza. |
| Voz | Entrada: transcripción en el navegador (Web Speech API), mismo envío que el texto. Salida: lectura con `speechSynthesis`. |
| Notas / tareas / eventos | Listar, crear vía chat (keywords o tras confirmación), editar y borrar desde la UI; API REST dedicada. |
| Tareas | Marcar como completadas (endpoint y UI). |
| Historial | Persistido y recuperable vía API. |
| Pendiente | `data/pending_action.json`: la siguiente interacción prioriza resolver confirmación antes que keywords sueltas. |
| UI rescate | Si `ui_hint === "confirm_rescue"`, el frontend ofrece Guardar/Cancelar enviando `sí` / `no`. |

## Qué no hace todavía

- Base de datos relacional, multiusuario, autenticación, sincronización en la nube.
- App móvil nativa; el frontend es **HTML/CSS/JS** estático.
- CRUD rico de eventos en UI más allá de lo mostrado según el frontend actual (los eventos se crean por flujo de chat y se listan).

## Cómo arrancar el backend

Desde la raíz del repositorio (ajusta la ruta si es distinta):

```bash
cd /Users/jose/proyectos/Aris
source .venv/bin/activate
uvicorn backend.main:app --reload
```

API por defecto: `http://127.0.0.1:8000` · Documentación interactiva: `http://127.0.0.1:8000/docs`

## Cómo arrancar el frontend

```bash
cd /Users/jose/proyectos/Aris/frontend
python3 -m http.server 5500
```

Abrir: **http://127.0.0.1:5500**

(El frontend debe poder llamar al backend; en desarrollo suele bastar con CORS abierto en `main.py` y la URL base que use `app.js`.)

## Variables de entorno necesarias

Definir en `.env` (plantilla en **`.env.example`**):

| Variable | Uso |
|----------|-----|
| `OPENAI_API_KEY` | Opcional; sin ella, consultas y análisis con IA degradan a mensajes locales o reglas. |
| `OPENAI_MODEL` | Modelo de chat; en `.env.example` se sugiere `gpt-4o-mini`. Si **no** está definida, el código usa un valor por defecto interno (ver `backend/core/openai_client.py`). |
| `LOG_LEVEL` | P. ej. `INFO` o `DEBUG` para el logging del proceso. |

## Endpoints actuales

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET | `/health` | Comprobación de servicio (`{"status": "ok"}`). |
| POST | `/message` | Cuerpo: mensaje de usuario; respuesta: texto del asistente, tipo y opcionalmente `ui_hint`. |
| GET | `/history` | Historial de interacciones. |
| GET | `/notes` | Lista de notas. |
| PATCH | `/notes/{note_id}` | Actualizar contenido de una nota. |
| DELETE | `/notes/{note_id}` | Borrar nota. |
| GET | `/tasks` | Lista de tareas. |
| PATCH | `/tasks/{task_id}` | Actualizar título de tarea. |
| PATCH | `/tasks/{task_id}/complete` | Marcar tarea completada. |
| DELETE | `/tasks/{task_id}` | Borrar tarea. |
| GET | `/events` | Lista de eventos. |

## Flujo general de `POST /message`

1. Si existe **`pending_action`**, el texto se interpreta como respuesta a la confirmación (local + OpenAI según v0.17); puede resultar guardado, cancelación, cambio de tipo, aclaración o `unknown`.
2. Si **no** hay pendiente: keywords locales para nota/tarea/evento guardan directamente; si no hay match, puede usarse OpenAI para **consulta** o **análisis estructurado** (ambiguo crea pendiente y pide confirmación sin guardar aún).

## Funcionamiento de `pending_action`

- Fichero: `data/pending_action.json` (gestionado por `PendingActionStore`).
- Contiene la sugerencia de la IA (`suggested_intent`, `clean_content`, fechas, confianza, etc.).
- Mientras exista, **no** se disparan altas nuevas por keywords sueltas en el siguiente mensaje; primero se intenta **resolver** el pendiente.

## Funcionamiento de `ui_hint`

- Campo opcional en la respuesta JSON de `POST /message`.
- **`null`** o ausente: flujo normal o confirmación clara.
- **`"confirm_rescue"`**: el pendiente sigue activo y la última respuesta del usuario no se clasificó de forma segura (`needs_clarification`, `unknown`, etc.); el frontend puede mostrar **Guardar** / **Cancelar** que reenvían `sí` / `no`.

## Archivos principales (backend)

```
backend/
├── main.py                 # FastAPI, CORS, rutas
├── core/
│   ├── assistant_engine.py # Reglas, integración pendiente, orquestación
│   ├── openai_client.py    # Consultas, análisis estructurado, respuesta pendiente
│   └── logging_setup.py
├── models/
│   └── assistant_message.py # Pydantic (mensajes, patches, AssistantResponse + ui_hint)
└── storage/
    ├── history_store.py
    ├── notes_store.py
    ├── tasks_store.py
    ├── events_store.py
    └── pending_action_store.py
```

Frontend: `frontend/index.html`, `style.css`, `app.js`.

## Datos locales ignorados

Todo **`data/`** (y `.env`, entornos virtuales, `__pycache__`, etc.) debe permanecer fuera del control de versiones; ver `.gitignore`. Cada máquina regenera sus JSON en ejecución.

## Próximos pasos recomendados (fuera de v0.19)

- Revisar manualmente **requirements.txt** si se desea pasar de un pin tipo “freeze” a solo dependencias directas.
- Roadmap producto: BD, usuarios, app móvil, según prioridad del equipo.
