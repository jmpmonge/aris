# ARIS — Revisión del Nivel 1

Este documento describe el **Nivel 1** del proyecto ARIS: prototipo web local mínimo (FastAPI + HTML/CSS/JS). No incluye Nivel 2 ni superiores.

---

## Ámbito del Nivel 1

Los **archivos funcionales** de esta fase son exactamente estos seis:

| Ruta |
|------|
| `backend/main.py` |
| `backend/core/assistant_engine.py` |
| `backend/models/assistant_message.py` |
| `frontend/index.html` |
| `frontend/style.css` |
| `frontend/app.js` |

En el repositorio pueden existir otros archivos (por ejemplo `README_ARIS.md`, documentación de agentes, entorno virtual `.venv`, cachés de Python). **No forman parte del núcleo ejecutable del Nivel 1.**

---

## Qué hace cada archivo

### `backend/main.py`

Arranca la aplicación **FastAPI**, configura **CORS** para que el navegador pueda llamar al API desde otro origen en local, expone:

- **`GET /health`** — comprobación rápida (`{"status": "ok"}`).
- **`POST /message`** — recibe un cuerpo compatible con `UserMessage`, delega el texto en `AssistantEngine` y devuelve un `AssistantResponse`.

Los imports usan el prefijo `backend.`; el servidor debe lanzarse **desde la raíz del repositorio** (ver ejecución más abajo).

### `backend/core/assistant_engine.py`

Contiene **`AssistantEngine`** con **`process_message(text)`**. Clasifica el mensaje por **palabras clave** en este orden: nota → tarea → calendario → si no coincide, **consulta**. Devuelve respuestas fijas en español según el tipo detectado.

### `backend/models/assistant_message.py`

Define modelos **Pydantic**:

- **`UserMessage`** — `text`, `type` (por defecto usuario), `created_at`.
- **`AssistantResponse`** — `text`, `type` (por defecto asistente), `created_at`.

### `frontend/index.html`

Página mínima: título **ARIS**, subtítulo *Tu asistente personal*, área de texto, botón **Enviar** y zona de respuesta. Enlaza `style.css` y `app.js`.

### `frontend/style.css`

Estilos **limpios y mobile-first**: tipografía del sistema, contenedor con ancho máximo, botón a ancho completo en pantallas pequeñas.

### `frontend/app.js`

Lee el mensaje, envía **`POST`** a `http://localhost:8000/message` con JSON `{ "text": "..." }`, muestra el campo `text` de la respuesta o un mensaje de error si el backend no responde.

---

## Cómo ejecutar el Nivel 1

### Backend

Desde la **raíz del proyecto** (con FastAPI y Uvicorn instalados; puedes usar el `.venv` del repo si lo tienes):

```bash
cd /ruta/al/proyecto/Aris
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Comprueba: abre `http://127.0.0.1:8000/health` y debe devolver `{"status":"ok"}`.

### Frontend

Opciones típicas:

1. Abrir `frontend/index.html` directamente en el navegador, o  
2. Servir la carpeta `frontend`:

```bash
cd /ruta/al/proyecto/Aris/frontend
python3 -m http.server 8080
```

y visitar `http://127.0.0.1:8080/`.

El cliente sigue configurado para hablar con el backend en **`http://localhost:8000`**.

---

## Límite del Nivel 1 — Qué viene en el Nivel 2

El **Nivel 1** no persiste datos: cada envío solo obtiene una respuesta según la clasificación por palabras clave.

Según la hoja de ruta del proyecto, el **Nivel 2** prevé **guardar historial** (local o en archivo JSON) y, en la práctica, decidir cómo mostrar o recuperar esa conversación en el frontend **dentro del alcance que se fije entonces**.

---

*Documento de revisión — Nivel 1 — ARIS.*
