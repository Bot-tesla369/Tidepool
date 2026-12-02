#!/usr/bin/env bash
# Instala Tidepool en el menú de aplicaciones de KDE (solo para tu usuario).
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS="$HOME/.local/share/applications"
ICONS="$HOME/.local/share/icons/hicolor/scalable/apps"
BIN="$HOME/.local/bin"

PYTHON_BIN="$(command -v python3)"
if ! "$PYTHON_BIN" -c "import PyQt6" 2>/dev/null; then
  echo "Falta PyQt6. Instálalo con:  sudo dnf install python3-pyqt6"
  exit 1
fi

mkdir -p "$APPS" "$ICONS" "$BIN"
cp "$APP_DIR/assets/tidepool.svg" "$ICONS/tidepool.svg"

cat > "$BIN/tidepool" <<EOF
#!/usr/bin/env bash
exec "$PYTHON_BIN" "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$BIN/tidepool"

cat > "$APPS/tidepool.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Tidepool
GenericName=Productividad personal
Comment=Tareas, proyectos, calendarios especiales y pomodoro
Exec="$BIN/tidepool"
Icon=tidepool
Terminal=false
Categories=Office;ProjectManagement;Calendar;Utility;
Keywords=tareas;todo;pomodoro;calendario;proyectos;
StartupWMClass=tidepool
StartupNotify=true
Actions=settings;refresh;pomodoro;

[Desktop Action settings]
Name=Configuración
Exec="$BIN/tidepool" --settings

[Desktop Action refresh]
Name=Actualizar y reiniciar Tidepool
Exec="$BIN/tidepool" --restart

[Desktop Action pomodoro]
Name=Abrir Tidepool en segundo plano
Exec="$BIN/tidepool" --hidden
EOF

update-desktop-database "$APPS" 2>/dev/null || true
kbuildsycoca6 2>/dev/null || true

echo "✔ Tidepool instalado. Búscalo en el menú de aplicaciones o ejecuta: tidepool"
echo "  Datos: ~/.local/share/tidepool/tidepool.db"
if [[ "${1:-}" == "--autostart" ]]; then
  mkdir -p "$HOME/.config/autostart"
  sed "s|Exec=\"$BIN/tidepool\"$|Exec=\"$BIN/tidepool\" --hidden|" "$APPS/tidepool.desktop" > "$HOME/.config/autostart/tidepool.desktop"
  echo "✔ Inicio automático activado (arranca minimizado en la bandeja)."
fi
