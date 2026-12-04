# Tidepool — wiki del proyecto

App de escritorio personal para Fedora KDE: tareas, proyectos, calendario, calendarios especiales, recordatorios, pomodoro / Flowmodoro y dashboard. Tema AMOLED rojo.

| Dato | Valor |
|---|---|
| Versión | beta 0.4.0 |
| Stack | Python 3 + PyQt6 + SQLite (local) |
| Datos | `~/.local/share/tidepool/tidepool.db` |
| Tamaño | ~5.800 líneas de Python (incluye pruebas) |
| Control de versiones | Git, rama `main` |
| Estado al 2026-12-04 | 39 pruebas + verificación de mosaico: todo OK (Python 3.15) |
| App compañera | APK Tidepool 0.4.0 (Android), en `~/GitHip/APK/APK Tidepool/` |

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
python3 checks/test_tidepool.py      # 32 pruebas: motor, datos, UI, modos y sonidos
python3 checks/test_desktop.py       # reinicio y recarga con procesos reales
python3 checks/test_sync.py          # 6 pruebas: migración, reconexión, paginación y repetición
python3 checks/verificar_mosaico.py  # tamaños de ventana reducidos
python3 tools/generar_sonidos.py     # regenerar campanas y ruidos (--android RUTA/app/src/main)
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
- Trabajo se pinta en rojo y descanso en turquesa (`theme.phase_style`); el cambio de modo debe verse sin leer.
- El Dashboard no muestra calendarios especiales (quitado a pedido el 2026-12-04); siguen en **☆ Especiales**.
- Los sonidos de `assets/sounds` son sintetizados por `tools/generar_sonidos.py` y se comparten con Android.
