# Test Task - Backend

Versión de la aplicación: **0.1.0**.

API y servicios en tiempo real de Test Task. El backend gestiona proyectos, tareas, usuarios, plantillas, archivos, evidencias, comentarios, revisiones y notificaciones. El frontend se encuentra en el proyecto hermano `test_task_front`.

## Tecnologías

- Python y Django REST Framework para la API.
- Django Channels y Daphne para conexiones HTTP y WebSocket mediante ASGI.
- Redis como channel layer y broker de Celery.
- SQLite como base de datos local predeterminada.
- JWT en cookies HttpOnly para la sesión del frontend.

## Requisitos

- Python compatible con las versiones fijadas en `requirements.txt`.
- Redis disponible. En Windows, el ayudante local busca `redis-server.exe` en `.tools\redis`; también puede conectarse a una instancia configurada en `REDIS_URL`.

## Desarrollo local en Windows

Desde la raíz de este proyecto, crea el entorno e instala las dependencias:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Aplica las migraciones y, si necesitas entrar al administrador de Django, crea un usuario:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py createsuperuser
```

Inicia Redis y Daphne:

```powershell
.\start-server.ps1
```

El backend queda disponible en `http://127.0.0.1:8000`. `start-server.ps1` comprueba Redis y levanta Daphne en el puerto 8000; no instala Redis ni aplica migraciones. Para reiniciar únicamente la instancia de Daphne administrada por este proyecto:

```powershell
.\start-server.ps1 -Restart
```

El proceso de Redis se limita a loopback cuando se inicia localmente. Los registros de desarrollo se guardan bajo `.tmp\`.

## Configuración

La configuración se lee desde variables de entorno. No guardes valores secretos en el repositorio ni los incluyas en ejemplos compartidos.

| Variable | Uso |
| --- | --- |
| `DJANGO_DEBUG` | Activa el modo de depuración; usa `false` fuera del desarrollo local. |
| `DJANGO_SECRET_KEY` | Clave de Django. Es obligatoria cuando `DJANGO_DEBUG=false`. |
| `FRONTEND_ORIGINS` | Orígenes permitidos del frontend, separados por comas y con esquema y puerto. |
| `REDIS_URL` | Dirección de Redis compartida por Channels y Celery. |
| `JWT_SIGNING_KEY` | Clave persistente para firmar tokens JWT. |
| `AUTH_COOKIE_SAMESITE` | Política SameSite de las cookies; usa `None` solo si el despliegue entre sitios lo requiere y usa HTTPS. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS` | Configuración del servidor SMTP. |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Cuenta y remitente usados para enviar correo. |
| `SITE_DOMAIN` | Dominio base del backend para enlaces generados por el servicio. |

Estas variables se leen del entorno del proceso; Django no carga un archivo `.env` automáticamente. En PowerShell, por ejemplo:

```powershell
$env:FRONTEND_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
$env:REDIS_URL = "redis://127.0.0.1:6379/0"
```

En desarrollo, el frontend Vite suele usar `http://localhost:3000`; el backend permite los orígenes locales `localhost` y `127.0.0.1` por defecto. Mantén el mismo hostname entre frontend y API para que las cookies y CSRF funcionen correctamente.

El script acepta opciones para reiniciar Daphne, solicitar la contraseña SMTP o rotar la clave JWT:

```powershell
.\start-server.ps1 -PromptEmailPassword -EmailHostUser usuario@dominio.com
.\start-server.ps1 -RotateJwtSigningKey
```

Rotar la clave JWT invalida los tokens firmados anteriormente. `-PromptEmailPassword` guarda la contraseña SMTP cifrada para el usuario actual de Windows, en un archivo excluido de Git. Este paso solo configura la credencial nueva: revoca primero la contraseña de aplicación expuesta desde el proveedor SMTP y genera una nueva; no reutilices la anterior.

## API y tiempo real

- `/auth/`: autenticación y sesión.
- `/api/`: proyectos, tareas, columnas, permisos, grupos, plantillas, archivos, evidencias, comentarios, etiquetas, revisiones, espacios de trabajo y notificaciones.
- `/admin/`: administración de Django.
- `/ws/`: canales WebSocket autenticados para notificaciones, proyectos, tareas y comentarios.

Las conexiones WebSocket requieren un origen permitido y un access token válido. Redis debe estar disponible para la distribución de eventos en tiempo real.

## Comprobaciones y pruebas

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test apps.notifications.tests
.\.venv\Scripts\python.exe manage.py test apps.user.test_realtime apps.user.test_session_security
```

Para comprobar el servicio integrado con Redis, Daphne y un usuario activo:

```powershell
.\.venv\Scripts\python.exe .\check-realtime.py
```

La comprobación establece un handshake autenticado y verifica la instantánea inicial y el heartbeat WebSocket.

## Despliegue

La configuración predeterminada es para desarrollo: usa SQLite, activa `DEBUG` y limita `ALLOWED_HOSTS` a `localhost` y `127.0.0.1`. No expongas el servicio directamente a Internet con esos valores. Antes de desplegar, configura una base de datos adecuada, una lista explícita de hosts y orígenes, secretos persistentes, HTTPS, cookies seguras y una instancia de Redis compartida entre procesos.
