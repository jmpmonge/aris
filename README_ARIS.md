# ARIS

ARIS es una aplicación de asistente personal tipo secretaria inteligente.

El objetivo final es que pueda convertirse en una app móvil para App Store y Android, pero el desarrollo inicial se hará con una web mínima y backend Python para mantener el control.

## Principio del proyecto

Primero se construye el núcleo comprensible.

Después se mejora la interfaz.

Después se podrá crear una app móvil que use el mismo backend.

## Nivel actual

NIVEL 1 — Prototipo web local mínimo.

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
│   └── assistant_engine.py
└── models/
    └── assistant_message.py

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
