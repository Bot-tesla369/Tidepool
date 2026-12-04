# Registro

Actualizado: 2026-12-04

## En curso

| Tarea | Estado |
|---|---|
| Crear la wiki del proyecto | Hecho (2026-11-29) |

## Mejoras pendientes

Salen de la revisión del 2026-11-29. Es una propuesta de prioridad; ninguna está aplicada.

| ID | Prioridad | Problema | Mejora propuesta |
|---|---|---|---|
| M2 | Alta | Un evento diario iniciado hace más de 5.000 días deja de aparecer (límite en `db.occurrences`). **Reproducido**: inicio 2010-01-01, 0 ocurrencias en nov-2026. | Saltar directo al rango pedido en vez de recorrer desde el inicio. |
| M3 | Alta | La repetición L-V recalcula desde el inicio en cada paso. **Reproducido**: evento desde 2016 tarda 3,8 s por consulta de un mes (0,12 s desde 2025). | Avanzar de forma incremental; se resuelve junto con M2. |
| M4 | Alta | El manual de uso indica copiar solo `tidepool.db`; la base usa WAL y con la app abierta puede haber cambios en `tidepool.db-wal`. | Documentar "salir antes de copiar" o agregar exportación con la API de copia de SQLite. |
| M5 | Media | Eliminar una subtarea desde su menú contextual no pide confirmación (`views/tasks.py`, `_sub_menu`). | Pedir confirmación. |
| M6 | Media | Manual de uso desactualizado: la sección Estructura omite varios módulos y `checks/`; "Temporizador, paneles y tareas" aún pide salir con Ctrl+Q para cargar cambios, aunque ya existe la recarga. | Corregir ambas secciones. |
| M7 | Baja | Un evento repetido solo se edita o elimina como serie completa. | Excepciones por ocurrencia. |
| M8 | Baja | El comentario de `recurrence` en `SCHEMA` no incluye `weekdays` ni `biweekly`. | Actualizar el comentario. |
| M9 | Baja | Hay consultas SQL repartidas en `app.py` y varias vistas. | Moverlas a `db.py`. |

## Historial

Las fechas anteriores al primer commit se deducen de la modificación de los archivos y de las copias `.bak`.

| Fecha | Evidencia | Cambios atribuidos |
|---|---|---|
| 2026-11-23 | `widgets.py`, `views/projects.py`, `main.py` | Base de la app. |
| 2026-11-28 | `core.py`, `focus.py`, `appearance.py`, `views/pomodoro.py`, `views/settings.py`; copia `before-recurrence` (20:14) | Temporizador y Flowmodoro, concentración, fondo translúcido, ajustes; migración de repetición de tareas. |
| 2026-11-29 | `special_calendars*`, `db.py`, `views/calendar.py`, `views/tasks.py`, `layout.py`, `desktop.py`, `install.sh` | Calendarios especiales, ajustes de calendario, tareas y paneles, recarga de escritorio. |
| 2026-11-29 | Revisión completa | 24/24 y 1/1 pruebas OK, mosaico OK. Creada `llm-wiki/`. Sin cambios de código. |
| 2026-11-30 | `db.py`, `views/reminders.py` (nuevo), `views/special_calendars.py`, `views/calendar.py`, `views/dashboard.py`, `app.py`, `checks/test_tidepool.py`, README | Calendario de recordatorios con repetición y opciones para quitar desde una fecha, una cantidad de fechas o toda la serie; avisos hasta 1 semana antes; tabla `event_exceptions`. 29/29 y 1/1 pruebas OK, mosaico OK. |
| 2026-12-01 | `.gitignore`, `README.md`, `llm-wiki/` | Primer commit en `main` (M1). El manual de uso se conserva en la wiki. |

| 2026-12-03 | Tidepool 0.2.0, sincronización Bluetooth | Historial bidireccional y catálogo de proyectos y tareas para Android. Tres pruebas nuevas cubren migración, reenvío, paginación y repetición. 33 pruebas de escritorio y verificación de mosaico completadas. Registro del perfil verificado en BlueZ. Pendiente la prueba de radio con el Redmi emparejado. |

| 2026-12-03 | Corrección del perfil Bluetooth | BlueZ asigna dinámicamente un canal RFCOMM. Verificado el intercambio real en el Redmi 14C de 7 proyectos, 4 tareas y 5 sesiones compartidas. |

| 2026-12-04 | Tidepool 0.3.0, sincronización Bluetooth | Cambios de Android en carpetas, tareas y eventos, sesiones asociadas a tareas y un descanso por ciclo clásico. |
| 2026-12-04 | `audio.py` (nuevo), `tools/generar_sonidos.py`, `assets/sounds/`, `core.py`, `theme.py`, `focus.py`, `app.py`, `views/*`, `sync.py` | Tidepool 0.4.0: modo trabajo/descanso diferenciado, campanas y ruido de fondo seleccionables, Dashboard sin calendarios especiales y vencimiento en tareas creadas desde Android. 32 + 1 + 6 pruebas y mosaico OK; revisión visual sin ventana. Pendiente escuchar los sonidos en el equipo. |
| 2026-12-04 | Instalación | Tidepool reiniciado y APK 0.4.0 instalado en el Redmi 14C; sincronización Bluetooth activa y avance de tareas coincidente (3/4). |

## Cómo registrar

Agregar una fila al final de **Historial**:

```
| AAAA-MM-DD | archivos tocados | qué cambió y por qué; resultado de las pruebas |
```

- Al empezar una mejora: pasarla a **En curso**.
- Al terminarla: quitarla de las tablas anteriores y anotarla en **Historial** con su ID.
