# ARIS — Revisión del Nivel 2

Este documento describe el **Nivel 2** del proyecto ARIS: el prototipo del Nivel 1 más **historial persistente en archivo local** (`data/history.json`), sin base de datos, login, OpenAI ni voz.

---

## Ámbito del Nivel 2

### Archivos que forman el backend en Nivel 2

| Ruta |
|------|
| `backend/main.py` |
| `backend/core/assistant_engine.py` |
| `backend/models/assistant_message.py` |
| `backend/storage/history_store.py` |

### Dato en ejecución (no es código fuente)

| Ruta |
|------|
| `data/history.json` |

Se crea o actualiza cuando el usuario envía mensajes por **`POST /message`**.

### Frontend en Nivel 2 (estado actual)

Siguen siendo los mismos tres archivos del Nivel 1; **aún no consumen** `GET /history`:

| Ruta |
|------|
| `frontend/index.html` |
| `frontend/style.css` |
| `frontend/app.js` |

---

## Cómo se guarda el historial

1. Tras un **`POST /message`** correcto, `main.py` obtiene `reply_text` e `intent_type` de **`AssistantEngine.process_message`**.
2. Llama a **`HistoryStore.save_interaction(user_text, assistant_text, intent_type)`**.
3. `history_store` **lee** la lista JSON existente en `data/history.json` (o usa una lista vacía si el archivo no existe).
4. **Añade** un registro con:
   - `user_text`
   - `assistant_text`
   - `intent_type` (`nota`, `tarea`, `calendario`, `consulta`)
   - `created_at` (fecha/hora en ISO UTC)
5. **Reescribe** el archivo completo con formato legible (`indent=2`).

La ruta por defecto es la raíz del repositorio: `…/Aris/data/history.json`.

---

## Cómo probar `POST /message`

Desde la **raíz del proyecto**, con el servidor en marcha:

```bash
cd /ruta/al/proyecto/Aris
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Ejemplo con **curl**:

```bash
curl -s -X POST http://127.0.0.1:8000/message \
  -H "Content-Type: application/json" \
  -d '{"text":"apunta comprar pan"}'
```

Debe devolverse un JSON compatible con **`AssistantResponse`** (incluye el texto de respuesta del asistente). Tras el envío, debe actualizarse **`data/history.json`**.

Alternativa: **`http://127.0.0.1:8000/docs`** → **POST /message**, cuerpo `{"text": "…"}`.

---

## Cómo probar `GET /history`

Con el mismo servidor:

```bash
curl -s http://127.0.0.1:8000/history
```

Debe devolverse un **array JSON** de objetos con `user_text`, `assistant_text`, `intent_type` y `created_at`. Si no hay interacciones guardadas, la respuesta es típicamente **`[]`**.

Alternativa: **`/docs`** → **GET /history** → *Execute*.

---

## Límite del Nivel 2 en frontend — Qué queda pendiente

El **`frontend/app.js`** actual solo envía **`POST`** a `/message` y muestra el campo `text` de la respuesta.

Para **mostrar el historial** en pantalla hará falta, de forma mínima:

- Llamar a **`GET http://localhost:8000/history`** (por ejemplo al cargar la página y/o justo después de un envío exitoso).
- **Pintar** en el DOM cada entrada (usuario, asistente, tipo, fecha), reutilizando o ampliando ligeramente el HTML solo si hace falta un contenedor (lista o región dedicada).

Eso no forma parte obligatoria del backend Nivel 2 ya validado; es el siguiente paso de integración en el cliente.

---

*Documento de revisión — Nivel 2 — ARIS.*
