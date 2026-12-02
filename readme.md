# Control de Transferencias

Aplicación web sencilla para gestionar transferencias de dinero entre dos personas, con seguimiento mensual, objetivos y progreso visual.

---

## Demo

https://tu-app.onrender.com

---

## Funcionalidades

- Registro de transferencias (monto, fecha, descripción)
- Confirmación / desconfirmación de transferencias
- Cálculo automático del total confirmado
- Comparación contra objetivo mensual
- Cálculo de dinero pendiente por confirmar
- Barra de progreso visual
- Filtro por mes

---

## Tecnologías utilizadas

- **Backend:** Python (Flask)
- **Base de datos:** PostgreSQL (Render)
- **Frontend:** HTML, CSS, JavaScript
- **Deploy:** Render

---

## Arquitectura

- Aplicación web con backend en Flask
- Base de datos PostgreSQL en la nube
- API REST para comunicación frontend-backend
- Lógica de negocio centralizada en el servidor

---

## Seguridad

- Sistema de login con validación en backend
- Autenticación basada en sesión
- Protección de rutas sensibles
- Uso de variables de entorno (`SECRET_KEY`, `DATABASE_URL`)
- Límite de 5 intentos de PIN cada 15 minutos por IP
- Cookies de sesión `HttpOnly`, `SameSite=Lax` y `Secure` en producción
- Cabeceras de seguridad (Content-Security-Policy, HSTS, nosniff) y comprobación de `Origin` contra CSRF

---

## ¿Qué problema resuelve?

Permite llevar un control claro del dinero transferido mes a mes, evitando confusiones sobre:

- Cuánto dinero se ha enviado
- Cuánto falta para cumplir el objetivo mensual
- Qué transferencias aún no han sido confirmadas

---

## Instalación local

```bash
git clone https://github.com/Carlosdefaria/Transferencias-app.git
cd Transferencias-app
pip install -r requirements-dev.txt   # incluye pytest; en Render solo se usa requirements.txt

# Configurar variables de entorno (IMPORTANTE)
cp .env.example .env   # y edita los valores

# Ejecutar la app
python app.py
```

---

## Despliegue en Vercel

La app está preparada para Vercel sin configuración extra: Vercel detecta Flask
por la variable `app` de `app.py`, instala `requirements.txt` y sirve
`public/static/` desde su CDN. Usa Python 3.12 (no lee `runtime.txt`).

1. En Vercel, *Add New → Project* e importa este repositorio de GitHub.
2. En *Environment Variables* (entorno *Production*), añade:
   - `SECRET_KEY`: una clave nueva y larga
     (`python -c "import secrets; print(secrets.token_hex(32))"`). Puede ser
     distinta de la de Render: al ser otro dominio, las sesiones no se comparten.
   - `APP_PIN`: el PIN de acceso.
   - `DATABASE_URL`: la de Neon. Mejor la cadena **pooled** (host con `-pooler`,
     en *Connect → Connection pooling*), pensada para muchas conexiones cortas
     como las de las funciones serverless.
   - `APP_ENV=produccion`. Vercel ya define `VERCEL=1`, que también activa el modo
     producción, pero así no depende de ello.
   - No hace falta `PROXY_SALTOS`: Vercel sobrescribe `X-Forwarded-For` con la IP
     real (1 proxy, el valor por defecto).
3. Tras crear el proyecto, en *Settings → Functions* elige la región más cercana a
   la de Neon: cada petición hace varias consultas y la distancia se nota.
4. Despliega. Cada rama tiene además su URL de prueba (*Preview*); si les pones
   variables de entorno, usa una rama de desarrollo de Neon, no `production`.

Render puede seguir funcionando a la vez con el mismo código hasta que decidas
apagarlo.

---

## Aprendizajes clave

Este proyecto fue desarrollado para aprender:

- Desarrollo backend real con Flask
- Integración con base de datos PostgreSQL
- Diseño de APIs REST
- Implementación de lógica de negocio real
- Mejores prácticas de UX/UI básicas
- Deploy en producción (Render)
- Uso de Git y GitHub en proyectos reales

---

## Estado del proyecto

- Versión 1.0 funcional desplegada en producción
- Lista para uso real
- Base sólida para futuras mejoras

---

## Mejoras futuras

- Autenticación con usuarios reales
- Dashboard con gráficos
- Notificaciones de progreso
- Versión móvil / PWA
- Mejoras de seguridad
