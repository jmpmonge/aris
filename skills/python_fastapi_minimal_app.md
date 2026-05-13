# Skill — Construcción Python/FastAPI mínima

## Propósito

Construir un prototipo web local de ARIS con backend Python/FastAPI y frontend HTML/CSS/JS.

## Cuándo usar esta skill

Usar esta skill solo para el NIVEL 1 de ARIS.

## Archivos de trabajo

backend/main.py  
backend/core/assistant_engine.py  
backend/models/assistant_message.py  
frontend/index.html  
frontend/style.css  
frontend/app.js

## Procedimiento

### Paso 1 — Crear backend/main.py

Debe:

- iniciar FastAPI
- permitir CORS local
- exponer endpoint POST /message
- recibir texto
- devolver respuesta

### Paso 2 — Crear backend/models/assistant_message.py

Debe definir estructuras simples para:

- mensaje del usuario
- respuesta del asistente

### Paso 3 — Crear backend/core/assistant_engine.py

Debe contener:

- función o clase para procesar mensajes
- clasificación por palabras clave
- respuesta provisional

### Paso 4 — Crear frontend/index.html

Debe contener:

- título ARIS
- subtítulo breve
- caja de texto
- botón enviar
- zona de respuesta

### Paso 5 — Crear frontend/style.css

Debe dar una estética:

- limpia
- clara
- mobile-first
- parecida a una app sencilla

### Paso 6 — Crear frontend/app.js

Debe:

- leer el texto
- enviarlo al backend
- recibir la respuesta
- mostrarla en pantalla

## Criterio de finalización

El prototipo funciona localmente.

No hay archivos extra.

No hay dependencias externas innecesarias.

El usuario entiende cada archivo.
