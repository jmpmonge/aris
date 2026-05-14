# Changelog ARIS

Documentación por versiones del proyecto **ARIS**. El detalle de cada versión está en `docs/versions/v0.X.md`.

## Fuentes

- Tags Git (cuando existen): `git tag`
- Historial: `git log --oneline --decorate`
- Ficheros tocados por versión: `git show --name-only <tag>`

## Notas generales

- **v0.7**: tag `v0.7` anotado sobre el commit `94a74c4` (retroactivo).
- **v0.1.1** existe como tag (`e94dc42`): deja de versionar `data/history.json` en Git. No hay fichero `docs/versions/v0.1.1.md` en el conjunto acordado; el cambio se menciona aquí y en `v0.1.md` como aclaración.
- **v0.17**: tag `v0.17` en el commit que incorpora `pending_action`, la carpeta `docs/` y la resolución de respuestas al pendiente (`resolve_pending_reply`: reglas locales mínimas + `try_pending_reply_analysis` con OpenAI para casos dudosos).
- **v0.18**: tag `v0.18` en el commit que añade `ui_hint` en la respuesta de `POST /message` y la tarjeta **Guardar** / **Cancelar** en el frontend solo cuando el pendiente no se resuelve (`needs_clarification` / `unknown`).
- **v0.19**: versión de **estabilización** (documentación, plantillas y coherencia del repo); **sin** funcionalidades nuevas ni cambio de contratos de API.
- **v0.21**: **motor GPT estructurado** unificado (backend): ver [v0.21.md](versions/v0.21.md). Único contrato JSON para `create_note` / `create_task` / `create_calendar_event` / `query_calendar` / `update_calendar_event` / `needs_clarification` / `general_query`; consultas de agenda se resuelven con candidatos locales y `try_resolve_calendar_query`; GPT general solo si `general_query`; foco en `agenda_focus.json`; `search_events` penaliza eventos «pregunta-like»; mismo `POST /message` / `GET /events`; **sin** frontend ni endpoints nuevos.

## Resumen por versión

| Versión | Tag Git | Commit principal (aprox.) | Enfoque |
|--------|---------|---------------------------|---------|
| v0.1 | `v0.1` | `09d6f68` | Prototipo básico local (FastAPI + frontend + clasificación local) |
| v0.2 | `v0.2` | `55133de` | Mejora de interfaz (frontend) |
| v0.3 | `v0.3` | `6a639f7` | OpenAI para consultas |
| v0.4 | `v0.4` | `5938d27` | Entrada por voz en el navegador |
| v0.5 | `v0.5` | `0ac79a8` | Salida por voz (lectura de respuestas) |
| v0.6 | `v0.6` | `41e1fd1` | Guardar notas y tareas en JSON + `GET` |
| v0.7 | `v0.7` | `94a74c4` | Mostrar notas y tareas en el frontend |
| v0.8 | `v0.8` | `53a9a33` | Completar tareas en backend |
| v0.9 | `v0.9` | `f48697a` | Completar tareas desde frontend |
| v0.10 | `v0.10` | `6447696` | Borrar notas y tareas en backend |
| v0.11 | `v0.11` | `9a496a5` | Borrar notas y tareas desde frontend |
| v0.12 | `v0.12` | `5977e66` | Editar notas y tareas en backend |
| v0.13 | `v0.13` | `834de78` | Editar notas y tareas desde frontend |
| v0.14 | `v0.14` | `01c2a73` | Guardar eventos locales (JSON + `GET /events`) |
| v0.15 | `v0.15` | `461b692` | Mostrar eventos en frontend |
| v0.16 | `v0.16` | `599a5ea` | Análisis estructurado OpenAI sin guardado automático desde IA |
| v0.17 | `v0.17` | *(mismo que `git rev-parse --short v0.17^{commit}`)* | Confirmación inteligente de acciones ambiguas (`pending_action`, `resolve_pending_reply`, OpenAI para respuestas dudosas) |
| v0.18 | `v0.18` | *(mismo que `git rev-parse --short v0.18^{commit}`)* | Confirmación visual mínima con `ui_hint` (`confirm_rescue`) |
| v0.19 | `v0.19` | *(al etiquetar)* | Estabilización: documentación y coherencia, sin features nuevas |
| v0.20 | *(al etiquetar)* | *(pendiente)* | Interfaz asistente compacta (mic/enviar contextual, nav inferior, TTS solo si entrada por voz, **Reciente** con historial vía `GET /history`); ver [v0.20.md](versions/v0.20.md) |
| v0.21 | *(al etiquetar)* | *(pendiente)* | Motor GPT estructurado unificado (`try_structured_user_intent`, `try_resolve_calendar_query`), notas/tareas/agenda con contrato JSON cerrado; incl. v0.21.1 ficha operativa (`build_agenda_context_packet`), v0.21.1b modularización + bloque `user` con `user_id` provisional, v0.21.2 razonamiento estructurado (`try_agenda_context_reasoning`), v0.21.3 follow-ups contextuales, v0.21.4 completado de pending de calendario sin perder datos, v0.21.4b extensión del completado para pending mínimas (`pending_kind=calendar_event_completion`), v0.21.4c intercepción temprana de intent bare antes de GPT, v0.21.4d notas estructuradas con título inferido y contenido no inventado (`pending_kind=note_completion`), v0.21.5 inferencia y síntesis de agenda con detección local de duplicados/solapamientos/sospechosas v0.21.5b guard contra modificación automática tras revisión de duplicados (`duplicates_pending` / `conflicts_pending` en `last_agenda_context`), v0.21.6 smoke tests del motor estructurado y v0.21.7 auditoría local no destructiva de `data/events.json` (`scripts/audit_events.py`), v0.21.7b corrige creación de evento con datos parciales sin título abriendo `pending_action` y aislando el foco, v0.21.7c bloquea títulos fragmentarios ("cita con") y evita acks con nombre/lugar duplicado, v0.21.8 cierre documental, y v0.21.8b cierre documental final tras v0.21.7c; ver [v0.21.md](versions/v0.21.md) |

### v0.21 — Motor estructurado de agenda, notas y contexto operativo

Cierre de versión (subfases **v0.21.8** + **v0.21.8b**). Resumen consolidado:

- Introduce **ficha operativa / context packet** (`build_agenda_context_packet`) modular y con bloque `user`/`user_id` provisional.
- Conecta la ficha con **GPT estructurado** (`try_agenda_context_reasoning`).
- Añade **contexto de agenda persistente** (`last_agenda_context`) y follow-ups contextuales.
- Mejora `pending_action` de calendario: completado posterior sin perder datos, pending mínima, **intercepción temprana** de *bare calendar intent* antes de GPT, apertura de pending cuando llega `create_calendar_event` sin título y **bloqueo de títulos fragmentarios** ("cita con", "reunión en"…).
- Añade **notas estructuradas** con título inferido y **contenido no inventado** (`pending_kind="note_completion"`).
- Añade **síntesis inferencial de agenda** con detección local determinista de duplicados, solapamientos y entradas sospechosas.
- **Protege** eventos ante modificaciones tras revisión (`duplicates_pending` / `conflicts_pending` + guard temprano + salvavidas en `update_calendar_event`).
- **Acuses sin duplicar**: el ack de guardado y de actualización no repite nombres ni lugar cuando ya aparecen en el título (evita *"cita con Luis ... con Luis"*).
- Añade **smoke tests** del motor estructurado (`scripts/smoke_*.py`, `scripts/smoke_all.py`) sin red, sin tocar `data/`, sin `OPENAI_API_KEY`. Incluye `smoke_v0214c.py`, `smoke_v0214d.py`, `smoke_v0215.py`, `smoke_v0215b.py`, `smoke_v0217b.py` y `smoke_v0217c.py`.
- Añade **auditoría local no destructiva** de `data/events.json` (`scripts/audit_events.py`, con `--json`).

Detalle por subfase, de más reciente a más antigua:

- **v0.21.8b**: cierre documental final tras v0.21.7c. Actualiza `docs/versions/v0.21.md` (resumen, sección de calendario, lista de smoke tests, tabla de subfases, apéndice y comprobación final) y `docs/CHANGELOG_ARIS.md` para incorporar correctamente v0.21.7c al cierre. Sin cambios de código.
- **v0.21.8**: cierre documental y técnico de v0.21. Reorganiza `docs/versions/v0.21.md` con secciones 1–10 + comprobación final y mueve el detalle histórico a un apéndice. Consolida `docs/CHANGELOG_ARIS.md`. Sin cambios de código.
- **v0.21.7c**: bloquea el guardado de eventos cuyo título queda "colgado" en una preposición (*"cita con"*, *"reunión en"*, *"evento de"*…): se tratan como genéricos a efectos de `_calendar_ready_to_save`, ARIS pregunta "¿Con quién o dónde es la cita?" sin la cola y, cuando el siguiente turno aporta participantes/lugar, `_apply_completion_updates` fusiona el título sin duplicar. Además, `_updated_event_ack` y `_saved_calendar_ack` ya no repiten nombres o lugar cuando estos aparecen literalmente en el título (evita *"cita con Luis ... con Luis"*). `missing_fields` del pending se recalcula tras cada fusión. Nuevo `scripts/smoke_v0217c.py` en `scripts/smoke_all.py`. Sin OpenAI, sin red, sin tocar `data/` real. No toca `events_store.py`.
- **v0.21.7b**: corrige el caso de creación de evento con fecha/hora pero sin título, abriendo `pending_action` (`pending_kind="calendar_event_completion"`) con los slots ya recogidos en lugar de devolver una pregunta suelta. Evita que el siguiente mensaje vuelva al motor unificado y, con un `focused_event_id` previo, modifique un evento antiguo. Refina `_calendar_pending_question_for_missing` para preguntar el título de forma natural ("¿Qué título quieres para el evento de mañana a las 7?") y `_local_complete_pending_fallback` para inferir título desde un verbo de acción ("voy a quedar con Luis" → `"quedar con Luis"`). Nuevo `scripts/smoke_v0217b.py` añadido a `scripts/smoke_all.py`. Sin OpenAI, sin red, sin tocar `data/` real.
- **v0.21.7**: añade auditoría local no destructiva de `data/events.json` para detectar duplicados probables, solapamientos, entradas sospechosas y eventos incompletos. Nuevo `scripts/audit_events.py` (con `--json`), reutiliza helpers existentes de `EventsStore` (`is_question_like`, `normalize_title_text`, `normalize_time_text`). No llama a OpenAI, no requiere `OPENAI_API_KEY`, no modifica `data/events.json` (hash idéntico antes y después). La limpieza confirmada (`archived=true`, endpoints de archivado/restauración y UI de revisión) queda para una subfase futura.
- **v0.21.6**: añade smoke tests del motor estructurado para calendario incompleto (v0.21.4c), notas estructuradas (v0.21.4d), síntesis de agenda (v0.21.5) y protección contra modificación tras revisión (v0.21.5b). Scripts simples en `scripts/`, sin dependencias nuevas, sin red, sin tocar `data/`. Orquestador `scripts/smoke_all.py` ejecuta toda la suite.
- **v0.21.5b**: guard contra modificación automática tras revisión de duplicados. Si la última respuesta de agenda detectó duplicados o solapamientos, las decisiones del usuario tipo *"mantén X / borra los duplicados / sí reestructura / hazlo"* dejan de alcanzar el motor unificado, que estaba clasificándolas como `update_calendar_event` y modificando eventos sin permiso. Se persisten `duplicates_pending` y `conflicts_pending` en `last_agenda_context.json`. Doble capa: guard temprano en `_process_fresh` y salvavidas en `_unified_handle_calendar_update`. No abre nueva versión: solo arregla el bug; la limpieza confirmada (borrado *soft* con `archived=true`) queda para una subfase futura.
- **v0.21.5**: mejora las consultas de agenda con inferencia y síntesis, agrupando duplicados probables, detectando solapamientos y evitando listas crudas de eventos. La consulta de día se intercepta antes del motor unificado para garantizar síntesis incluso sin GPT (`_synthesize_day_agenda` + fallback local determinista). Reutiliza `build_agenda_context_packet` + `try_agenda_context_reasoning` y soporta `request_more_data` con un reintento controlado. Nunca borra ni fusiona eventos: ante duplicado/conflicto, ARIS pregunta si revisar.
- **v0.21.4d**: estructura el flujo de notas con título inferido y contenido no inventado. Si el usuario solo aporta un tema (*"una reflexión sobre…"*), ARIS infiere `title`, mantiene `content = null` y pide el contenido en lugar de explicar el concepto o duplicar el título como contenido. Introduce `pending_kind="note_completion"`, `try_note_structuring` (con fallback local determinista que nunca inventa contenido), y amplía `NotesStore` para `{title, content}` manteniendo compatibilidad con notas antiguas. No toca frontend, endpoints, voz ni dependencias.
- **v0.21.4c**: intercepta antes de GPT los mensajes bare de intención de calendario (*"agéndame una cita para"*) y abre directamente la `pending_action` mínima con la pregunta comprensiva, evitando que el motor unificado clasifique como `general_query` y se pierda la intención (bug *"No he captado qué quieres cambiar"* al responder *"el jueves a las 2 con Luis"*). Añade salvavidas en `_unified_handle_general` y `_unified_handle_clarification`.
- **v0.21.4b**: permite completar `pending_action` de calendario aunque la acción pendiente sea mínima, evitando que respuestas como *"el jueves a las 2 con Luis"* se interpreten fuera del evento pendiente. Marca todas las pending de calendario con `pending_kind="calendar_event_completion"`, mejora la pregunta inicial a *"¿Para qué día, a qué hora y con quién o dónde es la cita?"* y enriquece el fallback local con extracción de fecha/hora.
- **v0.21.4**: permite completar eventos pendientes de calendario con datos posteriores como lugar y participantes, sin perder la información ya recogida. Añade `try_complete_pending_calendar_event` (con fallback local determinista) y, ante una `pending_action` de calendario con datos críticos faltantes, fusiona los nuevos datos, pule el título genérico, guarda solo cuando se cumplen los mínimos (`title`, `date_text`, `time_text` y, si el título es genérico, `location` o `participants`) y reformula la pregunta cuando aún falta información.
- **v0.21.3**: integra la ficha operativa con el flujo real para reestructurar, resumir u ordenar respuestas recientes de agenda; usa GPT estructurado para inferir duplicados y conflictos sin modificar datos. Detecta mensajes contextuales ("reestructúramelo", "ordénamelo", "resúmelo", "quita duplicados"…) y mantiene `last_agenda_context` en `data/agenda_context.json`.
- **v0.21.2**: conecta la ficha operativa de agenda con GPT estructurado mediante `try_agenda_context_reasoning`, con validación básica de operación y salida JSON; aún no se integra en `POST /message`.
- **v0.21.1b**: modulariza la **ficha operativa de agenda** y añade bloque `user` con `user_id` provisional (`local_default_user`) para preparar ARIS para múltiples usuarios sin login ni base de datos.
- **v0.21.1**: introduce la **ficha operativa de agenda / context packet** (`build_agenda_context_packet`) para futuras llamadas GPT estructuradas; no cambia comportamiento todavía.
- Centraliza la interpretación de notas, tareas y calendario en GPT estructurado.
- Añade contrato JSON cerrado con `operation`, `note`, `task`, `calendar_event`, `calendar_query`, `calendar_update`, `missing_fields`.
- Mejora creación de eventos: políticas claras de mínimos (`title + date_text + time_text`) y aviso de campos faltantes.
- Añade consulta de agenda local con candidatos reales (`search_events`) y resolutor GPT específico (`try_resolve_calendar_query`).
- Añade actualización/completado de eventos a partir de la conversación.
- Evita que preguntas de agenda vayan a GPT general (solo `general_query` puede salir a consulta general).
- Penaliza eventos «pregunta-like» en la búsqueda para no devolver preguntas guardadas por error.
- Mantiene compatibilidad con eventos antiguos.
- No modifica frontend.

### v0.20 — Interfaz asistente compacta

- Reorganiza la interfaz hacia un modelo de app asistente.
- Integra micrófono/enviar en un botón contextual dentro del input.
- Elimina controles visibles de lectura manual.
- Añade lectura automática solo cuando la entrada fue por voz.
- Mantiene navegación inferior Inicio / Notas / Tareas / Eventos.
- No modifica backend ni endpoints.

## Índice de documentos

- [v0.1](versions/v0.1.md) · [v0.2](versions/v0.2.md) · [v0.3](versions/v0.3.md) · [v0.4](versions/v0.4.md) · [v0.5](versions/v0.5.md) · [v0.6](versions/v0.6.md) · [v0.7](versions/v0.7.md) · [v0.8](versions/v0.8.md) · [v0.9](versions/v0.9.md) · [v0.10](versions/v0.10.md) · [v0.11](versions/v0.11.md) · [v0.12](versions/v0.12.md) · [v0.13](versions/v0.13.md) · [v0.14](versions/v0.14.md) · [v0.15](versions/v0.15.md) · [v0.16](versions/v0.16.md) · [v0.17](versions/v0.17.md) · [v0.18](versions/v0.18.md) · [v0.19](versions/v0.19.md) · [v0.20](versions/v0.20.md) · [v0.21](versions/v0.21.md) · [Estado actual](ESTADO_ACTUAL_ARIS.md)
