# ARIS — Revisión del Nivel 3

Este documento describe el **Nivel 3** del proyecto ARIS: la funcionalidad del Nivel 2 (mensaje, clasificación por palabras clave, historial en archivo) más una **interfaz tipo app** sencilla, **mobile-first**, con lectura de historial en cliente y un **botón de micrófono provisional** sin voz real. No incluye OpenAI, base de datos, login ni grabación de audio.

---

## Ámbito del Nivel 3

### Backend (heredado del Nivel 2; sin cambios funcionales propios del N3)

| Ruta |
|------|
| `backend/main.py` |
| `backend/core/assistant_engine.py` |
| `backend/models/assistant_message.py` |
| `backend/storage/history_store.py` |

### Dato en ejecución

| Ruta |
|------|
| `data/history.json` |

### Frontend del Nivel 3

| Ruta | Rol breve |
|------|-----------|
| `frontend/index.html` | Estructura en tarjeta (`app-shell` / `app-card`), cabecera, entrada, botones, paneles de respuesta e historial, botón flotante de micrófono. |
| `frontend/style.css` | Estilo tipo app: paleta **azul** (fondos claros, acento azul, bordes y sombras frías), tarjeta centrada, botones, paneles, lista de historial, FAB del micrófono con `safe-area`. |
| `frontend/app.js` | `POST /message`, `GET /history` al pulsar «Ver historial», render de lista; clic en micrófono muestra mensaje placeholder en la caja de respuesta (sin permisos ni audio). |

---

## Qué puede hacer el usuario en Nivel 3

1. **Escribir** un mensaje y **Enviar** → respuesta según intención (nota / tarea / calendario / consulta) y **persistencia** en `data/history.json`.
2. **Ver historial** → `GET /history` y list**ado en pantalla** (usuario, respuesta ARIS, tipo, fecha); si está vacío, mensaje *«Todavía no hay historial.»*
3. **Micrófono (provisional)** → solo muestra en **Respuesta**: *«Entrada por voz pendiente de activar.»* No graba ni pide permisos.

El backend expone los mismos endpoints que en Nivel 2:

| Método | Ruta | Descripción |
|--------|------|-------------|
| `GET` | `/health` | Comprobación de salud. |
| `POST` | `/message` | Procesa mensaje y guarda interacción. |
| `GET` | `/history` | Devuelve el array JSON del historial. |

---

## Cómo ejecutar y probar (igual que niveles anteriores)

**Backend** (desde la raíz del repositorio):

```bash
cd /ruta/al/proyecto/Aris
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

**Frontend:** abrir `frontend/index.html` o servir la carpeta `frontend` (por ejemplo `python3 -m http.server`). El cliente usa **`http://127.0.0.1:8000`** para API y mensajes.

Pruebas rápidas de API: `GET /health`, `POST /message` con `{"text":"…"}`, `GET /history` (ver también **`/docs`**).

---

## Objetivo visual del Nivel 3 (cumplido en frontend)

- App contenida en **tarjeta principal** centrada, legible en móvil.
- **Cabecera**: título ARIS y subtítulo *Tu asistente personal*.
- **Cajas** claras para respuesta e historial; **botón circular** de micrófono fijo abajo centrado (zona cómoda para el pulgar).

---

## Límite del Nivel 3 — Qué no incluye (próximos pasos según README)

- **Voz real** (captura, permisos, transcripción): pendiente de un nivel futuro.
- **OpenAI u otro núcleo de IA** (Nivel 4 en la hoja de ruta del `README_ARIS.md`): no forma parte del Nivel 3.
- **Base de datos**, **login**, **borrado de historial** desde UI: fuera del alcance actual.

---

*Documento de revisión — Nivel 3 — ARIS.*
