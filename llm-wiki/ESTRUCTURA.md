# Estructura

Actualizado: 2026-12-04

## Árbol

```
Tidepool/
├── main.py                   punto de entrada
├── install.sh                lanzador KDE, comando `tidepool`, autoinicio
├── README.md                 presentación e inicio rápido
├── llm-wiki/                 manual de uso y documentación de seguimiento
├── assets/                   icono, flechas del árbol (SVG) y sounds/ (campanas y ruidos WAV)
├── tools/generar_sonidos.py  síntesis determinista de los WAV (escritorio y Android)
├── checks/
│   ├── test_tidepool.py      motor, migración, repetición, calendario, controles
│   ├── test_sync.py          intercambio y migración Bluetooth
│   ├── test_desktop.py       instancia única, reinicio y recarga
│   └── verificar_mosaico.py  tamaños de ventana
└── tidepool/
    ├── app.py                ventana principal, bandeja, recordatorios, CLI
    ├── db.py                 SQLite, migraciones, repeticiones, consultas
    ├── core.py               bus de eventos, Pomodoro y Flowmodoro (señal `bell` al cambiar de fase)
    ├── audio.py              catálogo de sonidos, campanas y ruido de fondo por modo
    ├── bluetooth_sync.py     perfil RFCOMM, selección de teléfono y conexión BlueZ
    ├── sync.py               protocolo, sesiones, catálogo y cambios de Android
    ├── desktop.py            comunicación con la instancia abierta y revisión del código
    ├── special_calendars.py  feriados de Perú y cálculo de Semana Santa
    ├── widgets.py            tarjetas, gráficos, anillo, sonido y notificaciones
    ├── theme.py              paleta y hoja de estilo
    ├── layout.py             paneles plegables y páginas con desplazamiento
    ├── appearance.py         fondo translúcido
    ├── focus.py              modo concentración
    └── views/
        ├── dashboard.py          panel inicial
        ├── tasks.py              tareas, subtareas, entrada rápida
        ├── projects.py           carpetas y subcarpetas
        ├── calendar.py           mes / semana / día y diálogo de eventos
        ├── special_calendars.py  feriados, cumpleaños y lista de recordatorios
        ├── reminders.py          diálogos de crear, editar y quitar recordatorios
        ├── pomodoro.py           temporizador e historial
        └── settings.py           ajustes y diálogo de configuración
```

## Arquitectura

```
main.py → app.main() → MainWindow
                         ├── Database (db.py)          ← conexión SQLite*
                         ├── Bus (core.py)             ← señales entre vistas
                         ├── PomodoroEngine (core.py)
                         ├── SoundDirector (audio.py)  ← campanas y fondo según el motor
                         └── views/*                   ← reciben db, bus y, algunas, engine
DesktopBridge (desktop.py) ← socket local ← `tidepool --restart / --status / --settings`
```

\* No todo el SQL está en `db.py`: `app.py` y las vistas `dashboard`, `tasks`, `projects` y `pomodoro` también hacen consultas directas (`db.q` / `db.one`). Al cambiar tablas hay que revisarlas.

- Señales del `Bus`: `dataChanged`, `navigate`, `startPomodoroForTask`.
- Las vistas no visibles se marcan como pendientes y se refrescan al abrirlas.
- Recordatorios: se revisan cada 20 s y requieren la app abierta (vale en bandeja).
- Recarga: se compara un hash de `main.py` y `tidepool/**/*.py`; si cambió, la app guarda y se reinicia.

## Base de datos

| Tabla | Contenido |
|---|---|
| `projects` | carpetas; `parent_id` para subcarpetas; borrado en cascada |
| `tasks` | tareas y subtareas (`parent_id`), prioridad, vencimiento, repetición |
| `events` | eventos, cumpleaños y recordatorios (`calendar_kind`: `personal` / `birthdays` / `reminders`) |
| `event_exceptions` | fechas quitadas de una serie (`event_id`, `occurrence`) |
| `pomodoro_sessions` | tiempo registrado (`work`, `flow_work`, `flow_break`, `short`, `long`) |
| `settings` | ajustes clave/valor, estado del bloque Flowmodoro y sonidos (`bell_*`, `noise_*`, `*_volume`) |
| `reminders_sent` | recordatorios ya enviados |

Las columnas de repetición de `tasks` y `calendar_kind` de `events` y la tabla `event_exceptions` se agregan por migración en `Database.__init__`, no están en `SCHEMA`.

## Intercambio con Android

BlueZ recibe una conexión RFCOMM autenticada del equipo elegido en Configuración. El perfil usa el UUID `a3a1b4ad-921d-4cee-934e-87cace4c478e`. El registro D-Bus incluye `Channel=0` para que BlueZ reserve un canal RFCOMM y lo publique en SDP. Con un UUID personalizado, omitir la opción puede dejar un anuncio visible sin canal de datos. El intercambio corre en hilos separados de Qt y usa una conexión SQLite propia. Al incorporar cambios se actualiza la vista de escritorio afectada.

El protocolo v2 intercambia JSON UTF-8 por líneas. Android envía la posición de lectura, la revisión del catálogo, los cambios locales y las sesiones. Fedora aplica cambios y sesiones en SQLite antes de confirmar el lote. Devuelve sus sesiones y, si varía la revisión SHA-256, una vista consistente de carpetas, tareas y eventos, incluidas las excepciones de recurrencia. El catálogo completo debe caber en un mensaje de 8 MiB.

Los UUID persistentes vinculan registros entre equipos. Fedora conserva los identificadores de los cambios aplicados para que un reenvío no repita una operación. Si un registro ya se eliminó, una edición pendiente no lo vuelve a crear. Las ediciones de eventos se aplican a los campos modificados. El protocolo v1 sigue sirviendo el catálogo y el historial a clientes antiguos.

`task_create` admite además `due_date` (`AAAA-MM-DD`), opcional, desde APK 0.4.0.

## Variables de entorno (útiles para pruebas)

| Variable | Efecto |
|---|---|
| `TIDEPOOL_DB` | ruta alternativa de la base |
| `TIDEPOOL_SOCKET` | socket alternativo de instancia única |
| `XDG_DATA_HOME` | cambia la carpeta de datos |
