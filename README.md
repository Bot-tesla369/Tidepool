# Tidepool

App de productividad para Fedora KDE con tareas, proyectos, calendario y temporizador Pomodoro o Flowmodoro. Los datos se guardan localmente en SQLite.

## Inicio rápido

Instala `python3-pyqt6` si falta y ejecuta `python3 main.py`. Para añadir Tidepool al menú de KDE, ejecuta `./install.sh`.

Para sincronizar con APK Tidepool 0.4.0, empareja ambos equipos por Bluetooth y activa el enlace en la configuración de Tidepool. En Fedora, la función usa BlueZ y `python3-gobject`.

La pantalla de Pomodoro distingue **Modo trabajo** (rojo) y **Modo descanso** (turquesa), con campanas de cambio de fase y ruido de fondo seleccionables.

[Manual de uso](llm-wiki/USO.md) · [Wiki del proyecto](llm-wiki/README.md)
