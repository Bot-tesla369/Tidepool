# Estructura

Actualizado: 2026-11-30

## Árbol

```
Tidepool/
├── main.py                   punto de entrada
├── install.sh                lanzador KDE, comando `tidepool`, autoinicio
├── README.md                 presentación e inicio rápido
├── llm-wiki/                 manual de uso y documentación de seguimiento
├── assets/                   icono de la app y flechas del árbol (SVG)
├── checks/
│   ├── test_tidepool.py      motor, migración, repetición, calendario, controles
│   ├── test_desktop.py       instancia única, reinicio y recarga
│   └── verificar_mosaico.py  tamaños de ventana
└── tidepool/
    ├── app.py                ventana principal, bandeja, recordatorios, CLI
    ├── db.py                 SQLite, migraciones, repeticiones, consultas
    ├── core.py               bus de eventos, Pomodoro y Flowmodoro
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
| `pomodoro_sessions` | tiempo registrado (`work`, `flow_work`, `short`, `long`) |
| `settings` | ajustes clave/valor y estado del bloque Flowmodoro |
| `reminders_sent` | recordatorios ya enviados |

Las columnas de repetición de `tasks` y `calendar_kind` de `events` y la tabla `event_exceptions` se agregan por migración en `Database.__init__`, no están en `SCHEMA`.

## Variables de entorno (útiles para pruebas)

| Variable | Efecto |
|---|---|
| `TIDEPOOL_DB` | ruta alternativa de la base |
| `TIDEPOOL_SOCKET` | socket alternativo de instancia única |
| `XDG_DATA_HOME` | cambia la carpeta de datos |
