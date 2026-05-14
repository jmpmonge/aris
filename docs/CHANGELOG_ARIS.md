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

## Índice de documentos

- [v0.1](versions/v0.1.md) · [v0.2](versions/v0.2.md) · [v0.3](versions/v0.3.md) · [v0.4](versions/v0.4.md) · [v0.5](versions/v0.5.md) · [v0.6](versions/v0.6.md) · [v0.7](versions/v0.7.md) · [v0.8](versions/v0.8.md) · [v0.9](versions/v0.9.md) · [v0.10](versions/v0.10.md) · [v0.11](versions/v0.11.md) · [v0.12](versions/v0.12.md) · [v0.13](versions/v0.13.md) · [v0.14](versions/v0.14.md) · [v0.15](versions/v0.15.md) · [v0.16](versions/v0.16.md) · [v0.17](versions/v0.17.md) · [v0.18](versions/v0.18.md) · [v0.19](versions/v0.19.md) · [Estado actual](ESTADO_ACTUAL_ARIS.md)
