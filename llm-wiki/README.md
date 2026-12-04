# Tidepool — wiki del proyecto

App de escritorio personal para Fedora KDE: tareas, proyectos, calendario, calendarios especiales, recordatorios, pomodoro / Flowmodoro y dashboard. Tema AMOLED rojo.

| Dato | Valor |
|---|---|
| Versión | beta 0.3.0 |
| Stack | Python 3 + PyQt6 + SQLite (local) |
| Datos | `~/.local/share/tidepool/tidepool.db` |
| Tamaño | ~5.800 líneas de Python (incluye pruebas) |
| Control de versiones | Git, rama `main` |
| Estado al 2026-11-30 | 30 pruebas + verificación de mosaico: todo OK (Python 3.15.2) |

## Índice

- [REGISTRO.md](REGISTRO.md): qué se hizo, qué falta y qué se está mejorando.
- [ESTRUCTURA.md](ESTRUCTURA.md): archivos, arquitectura y datos.
- [Manual de uso](USO.md): funciones, configuración y atajos.

## Comandos

```bash
./install.sh              # instalar en el menú de KDE (--autostart: arrancar con la sesión)
python3 main.py           # ejecutar sin instalar
tidepool --restart        # guardar y cargar el código nuevo
tidepool --status         # revisión y sección de la instancia abierta
```

```bash
python3 checks/test_tidepool.py      # 29 pruebas: motor, datos, UI
python3 checks/test_desktop.py       # reinicio y recarga con procesos reales
python3 checks/test_sync.py          # migración, reconexión, paginación y repetición
python3 checks/verificar_mosaico.py  # tamaños de ventana reducidos
```

Las pruebas usan datos temporales. No prueban notificaciones ni sonidos reales.

## Flujo al hacer un cambio

1. Modificar el código.
2. Ejecutar las tres comprobaciones.
3. Si cambió el lanzador, ejecutar `./install.sh`. Recargar Tidepool cuando se pueda cerrar la sesión actual del temporizador.
4. Verificar con `tidepool --status`.
5. Anotar el cambio en [REGISTRO.md](REGISTRO.md) y, si cambian archivos o tablas, en [ESTRUCTURA.md](ESTRUCTURA.md).

## Reglas de diseño actuales

- Todo funciona local y sin internet.
- Las migraciones de base solo agregan campos y crean un `.bak` antes.
- El calendario muestra eventos, nunca tareas.
- La semana empieza en domingo.
- Los feriados se calculan al consultar; no se guardan en la base.
- La ventana debe caber en un mosaico de 900×440.
