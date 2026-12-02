"""Comunicación local con la instancia de escritorio y recarga segura del código."""
import hashlib
import json
import uuid
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer

from .views.settings import SettingsDialog


def source_revision():
    root = Path(__file__).resolve().parent.parent
    digest = hashlib.sha256()
    for path in sorted([root / "main.py", *root.joinpath("tidepool").rglob("*.py")]):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


class DesktopBridge(QObject):
    def __init__(self, server, window, app):
        super().__init__(server)
        self.window, self.app = window, app
        self.revision = source_revision()
        self.instance_id = uuid.uuid4().hex[:12]
        self.restart_args = None
        self.connections = set()
        server.newConnection.connect(lambda: self._accept(server))

    def _accept(self, server):
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            self.connections.add(socket)
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(lambda s=socket: self._discard(s))
            if socket.bytesAvailable():
                self._read(socket)

    def _discard(self, socket):
        self.connections.discard(socket)
        socket.deleteLater()

    def _read(self, socket):
        if not socket.canReadLine():
            return
        try:
            request = json.loads(bytes(socket.readLine()).decode())
            reply = self.dispatch(request)
        except (ValueError, TypeError, AttributeError):
            reply = {"error": "Solicitud de escritorio no válida"}
        socket.write((json.dumps(reply) + "\n").encode())
        socket.flush()
        socket.disconnectFromServer()

    def dispatch(self, request):
        command = request.get("command", "show")
        settings_open = any(isinstance(w, SettingsDialog) and w.isVisible()
                            for w in self.app.topLevelWidgets())
        page = next((key for key, view in self.window.pages.items()
                     if view is self.window.stack.currentWidget()), "dashboard")
        if command == "status":
            return dict(running=True, revision=self.revision, instance_id=self.instance_id, page=page,
                        visible=self.window.isVisible(), settings_visible=settings_open,
                        sections=list(self.window.pages))
        if command not in ("show", "settings", "restart"):
            return {"error": "Acción de escritorio desconocida"}
        changed = request.get("revision", self.revision) != self.revision
        if changed or command == "restart":
            self.restart_args = ["--page", page]
            if settings_open or command == "settings" or request.get("settings"):
                self.restart_args.append("--settings")
            # Responde antes de salir; quit_app guarda notas y pausa el temporizador.
            QTimer.singleShot(100, self.window.quit_app)
            return {"restarting": True}
        self.window.show_raise()
        if command == "settings":
            QTimer.singleShot(0, self.window.open_settings)
        return {"shown": True}
