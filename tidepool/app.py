"""Ventana principal de Tidepool."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QMainWindow, QMenu,
                             QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget, QStyleFactory, QGraphicsBlurEffect)

from . import __version__
from . import theme as T
from .audio import SoundDirector
from .bluetooth_sync import BluetoothSync
from .core import Bus, PomodoroEngine
from .db import Database
from .desktop import DesktopBridge, source_revision
from .layout import ScrollStack, scrollable
from .appearance import GlassBackdrop
from .focus import FocusOverlay
from .views.settings import SettingsDialog
from .views.calendar import CalendarView
from .views.dashboard import DashboardView
from .views.pomodoro import PomodoroView
from .views.projects import ProjectsView
from .views.tasks import TasksView, TaskDetail
from .views.special_calendars import SpecialCalendarsView
from .widgets import button, label, notify, play_sound

ASSETS = Path(__file__).resolve().parent.parent / "assets"
SOCKET_NAME = os.environ.get("TIDEPOOL_SOCKET", "tidepool-single-instance")

NAV = [
    ("dashboard", "◈   Dashboard", "Ctrl+1"),
    ("tasks", "✓   Tareas", "Ctrl+2"),
    ("projects", "▣   Proyectos", "Ctrl+3"),
    ("calendar", "▦   Calendario", "Ctrl+4"),
    ("special_calendars", "☆   Especiales", "Ctrl+6"),
    ("pomodoro", "◷   Pomodoro", "Ctrl+5"),
]


class MainWindow(QMainWindow):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.bus = Bus()
        self.engine = PomodoroEngine(db, self.bus)
        self.audio = SoundDirector(db, self.engine, self.bus, self)
        self.engine.audio = self.audio
        self.bluetooth = BluetoothSync(db, self)
        self.bluetooth.data_received.connect(self._bluetooth_data_received)
        self.really_quit = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Tidepool")
        self.setWindowIcon(QIcon(str(ASSETS / "tidepool.svg")))
        self.resize(1480, 920)
        self.setMinimumSize(640, 360)

        root = GlassBackdrop(db=db)
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        self.content = QWidget()
        outer.addWidget(self.content)
        content_lay = QVBoxLayout(self.content)
        content_lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.setContentsMargins(10, 6, 10, 0)
        self.sidebar_btn = button("☰ Menú", "Ghost", self.toggle_sidebar, "Ocultar / mostrar navegación (Ctrl+B)")
        top.addWidget(self.sidebar_btn)
        top.addStretch()
        top.addWidget(button("◷ Concentración", "Ghost", self.show_focus))
        top.addWidget(button("⚙ Configuración", "Ghost", self.open_settings))
        content_lay.addLayout(top)
        body = QWidget()
        content_lay.addWidget(body, 1)
        lay = QHBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # ---------- barra lateral ----------
        side = QFrame()
        side.setObjectName("Sidebar")
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 22, 14, 18)
        sl.setSpacing(4)
        brand = label("≋ Tidepool", "Brand")
        sl.addWidget(brand)
        sl.addWidget(label(f"BETA {__version__}", "BrandSub"))
        sl.addSpacing(22)
        self.nav_group = QButtonGroup(self)
        self.nav_btns = {}
        for key, text, sc in NAV:
            b = button(text, "NavButton", tip=f"{sc}")
            if key == "special_calendars":
                b.setToolTip(f"Calendarios especiales ({sc})")
            b.setCheckable(True)
            b.clicked.connect(lambda _, k=key: self.go(k))
            self.nav_group.addButton(b)
            self.nav_btns[key] = b
            sl.addWidget(b)
            QShortcut(QKeySequence(sc), self, activated=lambda k=key: self.go(k))
        sl.addStretch()

        # mini temporizador
        self.mini = QFrame()
        self.mini.setObjectName("AccentCard")
        ml = QVBoxLayout(self.mini)
        ml.setContentsMargins(14, 12, 14, 12)
        ml.setSpacing(4)
        self.mini_mode = label("ENFOQUE", "StatLabel")
        self.mini_time = label("25:00", "MiniTimer")
        self.mini_task = label("", "Dim")
        self.mini_task.setWordWrap(True)
        mb = QHBoxLayout()
        self.mini_play = button("▶", None, self.engine.toggle)
        self.mini_play.setFixedWidth(46)
        mb.addWidget(self.mini_time, 1)
        mb.addWidget(self.mini_play)
        ml.addWidget(self.mini_mode)
        ml.addLayout(mb)
        ml.addWidget(self.mini_task)
        self.mini.mousePressEvent = lambda e: self.go("pomodoro")
        self.mini.setCursor(Qt.CursorShape.PointingHandCursor)
        sl.addWidget(self.mini)
        sl.addSpacing(8)
        self.clock = label("", "Dim")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sl.addWidget(self.clock)
        self.navigation_scroll = scrollable(side)
        self.navigation_scroll.setFixedWidth(220)
        lay.addWidget(self.navigation_scroll)
        self.navigation_scroll.setVisible(db.get("sidebar_visible") == "1")

        # ---------- páginas ----------
        self.stack = ScrollStack()
        lay.addWidget(self.stack, 1)
        self.pages = {
            "dashboard": DashboardView(db, self.bus, self.engine),
            "tasks": TasksView(db, self.bus),
            "projects": ProjectsView(db, self.bus),
            "calendar": CalendarView(db, self.bus),
            "special_calendars": SpecialCalendarsView(db, self.bus),
            "pomodoro": PomodoroView(db, self.bus, self.engine),
        }
        for p in self.pages.values():
            self.stack.addWidget(p)
        self._dirty = set()
        self.blur = QGraphicsBlurEffect(self.content)
        self.blur.setBlurRadius(db.get_int("focus_blur", 12))
        self.blur.setEnabled(False)
        self.content.setGraphicsEffect(self.blur)
        self.focus_overlay = FocusOverlay(db, self.engine, self.hide_focus, root)
        self._was_running = False

        # ---------- señales ----------
        self.bus.dataChanged.connect(self._data_changed)
        self.bus.navigate.connect(self._navigate)
        self.bus.startPomodoroForTask.connect(self._pomo_task)
        self.engine.tick.connect(self._mini_tick)
        self.engine.stateChanged.connect(self._mini_tick)
        self.engine.stateChanged.connect(self._focus_state)
        self.engine.finished.connect(lambda m: self._data_changed("sessions"))

        # ---------- bandeja ----------
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.windowIcon(), self)
            m = QMenu()
            m.addAction("Mostrar Tidepool", self.show_raise)
            self.tray_toggle = m.addAction("▶  Iniciar pomodoro", self.engine.toggle)
            m.addAction("⏭  Saltar fase", self.engine.skip)
            m.addSeparator()
            m.addAction("Salir", self.quit_app)
            self.tray.setContextMenu(m)
            self.tray.activated.connect(lambda r: self.toggle_visible() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.setToolTip("Tidepool")
            self.tray.show()

        # ---------- recordatorios ----------
        self.rem_timer = QTimer(self, interval=20_000, timeout=self._check_reminders)
        self.rem_timer.start()
        QTimer.singleShot(3000, self._check_reminders)
        self.clock_timer = QTimer(self, interval=15_000, timeout=self._clock)
        self.clock_timer.start()
        self._clock()
        self._last_day = date.today()

        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self.quit_app)
        QShortcut(QKeySequence("Ctrl+B"), self, activated=self.toggle_sidebar)
        QShortcut(QKeySequence("Escape"), self, activated=self.hide_focus)
        self.go("dashboard")
        self._mini_tick()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "focus_overlay"):
            self.focus_overlay.setGeometry(self.centralWidget().rect())
        if hasattr(self, "pages"):
            self.pages["dashboard"].set_compact(self.width() < 1200)

    def toggle_sidebar(self):
        visible = self.navigation_scroll.isHidden()
        self.navigation_scroll.setVisible(visible)
        self.db.set("sidebar_visible", int(visible))

    def open_settings(self):
        for window in QApplication.topLevelWidgets():
            if isinstance(window, SettingsDialog) and window.isVisible():
                window.raise_()
                window.activateWindow()
                return
        dialog = SettingsDialog(self.db, self.bus, self.engine, self)
        dialog.exec()

    def show_focus(self):
        self.blur.setEnabled(self.db.get_int("focus_blur", 12) > 0)
        self.focus_overlay.setGeometry(self.centralWidget().rect())
        self.focus_overlay.refresh()
        self.focus_overlay.show()
        self.focus_overlay.raise_()
        self.focus_overlay.setFocus()

    def hide_focus(self):
        self.focus_overlay.hide()
        self.blur.setEnabled(False)

    def _focus_state(self):
        running = self.engine.running
        if running and not self._was_running and self.db.get("focus_on_start") == "1":
            self.show_focus()
        self._was_running = running

    # ---------- navegación ----------
    def go(self, key, payload=None):
        page = self.pages[key]
        self.nav_btns[key].setChecked(True)
        self.stack.setCurrentWidget(page)
        if key in self._dirty or key in ("dashboard",):
            self._dirty.discard(key)
            page.refresh()

    def _navigate(self, key, payload):
        self.go(key)
        if key == "tasks" and payload:
            self.pages["tasks"].open_task(payload)
        elif key == "projects" and payload:
            self.pages["projects"].open_project(payload)
        elif key == "projects":
            self.pages["projects"].current = None
            self.pages["projects"].refresh()
        elif key == "calendar" and payload == "new":
            self.pages["calendar"].new_event()
        elif key == "calendar" and isinstance(payload, date):
            self.pages["calendar"].anchor = payload
            self.pages["calendar"].month.selected = payload
            self.pages["calendar"].refresh()
        elif key == "special_calendars" and payload == "birthday":
            self.pages["special_calendars"].new_birthday()
        elif key == "special_calendars" and payload == "reminder":
            self.pages["special_calendars"].new_reminder()
        elif key == "tasks" and payload is None:
            self.pages["tasks"].panel.quick.setFocus()

    def _bluetooth_data_received(self, changed):
        current = self.stack.currentWidget()
        self._dirty.update(self.pages)
        if current is self.pages["tasks"] and changed & {"tasks", "projects"}:
            current.refresh("projects" if "projects" in changed else "tasks")
        elif current is self.pages["projects"] and changed & {"tasks", "projects", "sessions"}:
            current.refresh()
        elif current in (self.pages["calendar"], self.pages["special_calendars"]) and changed & {"events", "tasks"}:
            current.refresh()
        elif current in (self.pages["dashboard"], self.pages["pomodoro"]):
            current.refresh()

    def _data_changed(self, what):
        if what == "settings":
            self.centralWidget().update()
            self.blur.setBlurRadius(self.db.get_int("focus_blur", 12))
            if not self.focus_overlay.isHidden():
                self.blur.setEnabled(self.db.get_int("focus_blur", 12) > 0)
        current = self.stack.currentWidget()
        for key, page in self.pages.items():
            if page is current:
                # la página que originó el cambio se refresca sola; otras partes (listas laterales) sí
                if key == "tasks" and what == "projects":
                    page.refresh("projects")
                elif key == "tasks":
                    page._update_counts()
                elif key in ("dashboard", "pomodoro"):
                    page.refresh()
                continue
            self._dirty.add(key)
        if what == "projects":
            self.pages["tasks"].refresh("projects") if self.pages["tasks"] is not current else None

    def _pomo_task(self, tid):
        self.pages["pomodoro"].set_task(tid)
        if self.engine.mode != "work":
            self.engine.set_mode("work")
        if not self.engine.running:
            self.engine.start()
        self.go("pomodoro")

    # ---------- mini timer ----------
    def _mini_tick(self):
        e = self.engine
        self.mini_time.setText(e.text())
        icon = T.phase_style(e.mode != "work")["icon"]
        phase = "DESCANSO" if e.mode != "work" else "TRABAJO"
        self.mini_mode.setText(f"{icon} {phase}" + ("" if e.running else "  ·  PAUSA" if e._started_at else ""))
        self.mini_play.setText("❚❚" if e.running else "▶")
        self._paint_mini(e.mode != "work")
        t = self.db.task(e.task_id) if e.task_id else None
        self.mini_task.setText(t["title"] if t else "")
        self.mini_task.setVisible(bool(t))
        title = "Tidepool"
        if e.running:
            title = f"{e.text()} · {e.label()} — Tidepool"
        if self.windowTitle() != title:
            self.setWindowTitle(title)
        if self.tray:
            self.tray.setToolTip(title)
            self.tray_toggle.setText("❚❚  Pausar pomodoro" if e.running else "▶  Iniciar pomodoro")

    def _paint_mini(self, resting):
        if getattr(self, "_mini_resting", None) == resting:
            return
        self._mini_resting = resting
        s = T.phase_style(resting)
        self.mini.setStyleSheet(f"QFrame#AccentCard {{ background: {s['tint']}; border: 2px solid {s['color']}; }}")
        self.mini_mode.setStyleSheet(f"color: {s['color']}; font-weight: 800;")
        self.mini_time.setStyleSheet(f"color: {s['color']};")

    def _clock(self):
        now = datetime.now()
        self.clock.setText(now.strftime("%H:%M  ·  %d/%m/%Y"))
        if date.today() != getattr(self, "_last_day", date.today()):
            self._last_day = date.today()
            for k in self.pages:
                self._dirty.add(k)
            self.stack.currentWidget().refresh()

    # ---------- recordatorios ----------
    def _check_reminders(self):
        now = datetime.now()
        try:
            # Ocho días para cubrir los avisos de hasta una semana antes.
            occ = self.db.occurrences(date.today() - timedelta(days=1), date.today() + timedelta(days=8))
        except Exception:
            return
        for o in occ:
            mins = o["reminder_minutes"]
            if mins is None or mins < 0:
                continue
            start = o["occ_start"]
            if o["all_day"]:
                start = datetime.combine(start.date(), datetime.min.time()).replace(hour=9)
            fire = start - timedelta(minutes=mins)
            key = start.strftime("%Y-%m-%dT%H:%M")
            expires = start + timedelta(minutes=10)
            is_reminder = o["calendar_kind"] == "reminders"
            if is_reminder and o["all_day"]:
                expires = datetime.combine(start.date(), datetime.max.time())  # vale todo el día
            if fire <= now <= expires and not self.db.reminder_sent(o["id"], key):
                self.db.mark_reminder(o["id"], key)
                when = "Todo el día" if o["all_day"] else start.strftime("%H:%M")
                delta = int((start - now).total_seconds() // 60)
                rel = "ahora" if delta <= 0 else f"en {delta} min"
                if is_reminder:
                    days = (start.date() - now.date()).days
                    if days > 0:
                        rel = "mañana" if days == 1 else f"en {days} días"
                        when = f"{start:%d/%m}" + ("" if o["all_day"] else f" {start:%H:%M}")
                    elif o["all_day"]:
                        rel = "hoy"
                notify(o["title"] if is_reminder else f"📅 {o['title']}", f"{when} ({rel})" + (f"\n{o['location']}" if o["location"] else ""), "critical")
                play_sound("complete")
        # tareas con hora
        today = date.today().isoformat()
        for t in self.db.q("SELECT * FROM tasks WHERE done=0 AND due_date=? AND due_time IS NOT NULL", (today,)):
            dt = datetime.fromisoformat(f"{t['due_date']}T{t['due_time']}")
            key = "task-" + dt.strftime("%Y-%m-%dT%H:%M")
            if dt <= now <= dt + timedelta(minutes=10) and not self.db.reminder_sent(-t["id"], key):
                self.db.mark_reminder(-t["id"], key)
                notify(f"✓ Tarea: {t['title']}", f"Programada para las {t['due_time']}")

    # ---------- ventana ----------
    def show_raise(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def toggle_visible(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.show_raise()

    def quit_app(self):
        self.really_quit = True
        self._save_before_exit()
        QApplication.quit()

    def _save_before_exit(self):
        self.engine.pause()
        self.engine._record(completed=False)
        self.engine.persist()
        for detail in self.findChildren(TaskDetail):
            detail.save()
        self.pages["pomodoro"]._save_sizes()

    def closeEvent(self, e):
        if self.really_quit or not self.tray:
            self._save_before_exit()
            e.accept()
            return
        e.ignore()
        self.hide()
        if self.db.get("tray_hint_shown") != "1":
            self.db.set("tray_hint_shown", "1")
            notify("Tidepool sigue activo", "Está en la bandeja del sistema. Usa «Salir» del menú o Ctrl+Q para cerrarlo.")


def main():
    parser = argparse.ArgumentParser(description="Tidepool: productividad local")
    parser.add_argument("--hidden", action="store_true", help="Arrancar en la bandeja")
    parser.add_argument("--settings", action="store_true", help="Abrir Configuración")
    parser.add_argument("--restart", action="store_true", help="Guardar el estado y cargar el código actualizado")
    parser.add_argument("--status", action="store_true", help="Consultar la instancia abierta sin iniciar otra")
    parser.add_argument("--page", choices=[key for key, _, _ in NAV], default="dashboard", help="Sección inicial")
    options = parser.parse_args()
    QApplication.setApplicationName("Tidepool")
    QApplication.setDesktopFileName("tidepool")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # instancia única
    sock = QLocalSocket()
    sock.connectToServer(SOCKET_NAME)
    if sock.waitForConnected(300):
        command = "status" if options.status else "restart" if options.restart else "settings" if options.settings else "show"
        request = dict(command=command, revision=source_revision(), settings=options.settings)
        sock.write((json.dumps(request) + "\n").encode())
        sock.flush()
        sock.waitForBytesWritten(300)
        while not sock.canReadLine() and sock.waitForReadyRead(1500):
            pass
        if not sock.canReadLine():
            print("La instancia antigua no admite la recarga. Sal de Tidepool con Ctrl+Q o «Salir» en la bandeja y vuelve a abrirlo.", file=sys.stderr)
            return 1
        reply = json.loads(bytes(sock.readLine()).decode())
        if options.status or "error" in reply:
            print(json.dumps(reply))
        return 1 if "error" in reply else 0
    if options.status:
        print(json.dumps({"running": False}))
        return 1
    QLocalServer.removeServer(SOCKET_NAME)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not server.listen(SOCKET_NAME):
        print(f"No se pudo abrir la comunicación de Tidepool: {server.errorString()}", file=sys.stderr)
        return 1

    app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(T.palette())
    app.setStyleSheet(T.QSS)
    app.setWindowIcon(QIcon(str(ASSETS / "tidepool.svg")))

    db = Database()
    win = MainWindow(db)
    bridge = DesktopBridge(server, win, app)
    win.go(options.page)
    if not options.hidden or options.settings:
        win.show()
    if options.settings:
        QTimer.singleShot(0, win.open_settings)
    rc = app.exec()
    win._save_before_exit()
    win.audio.close()
    win.bluetooth.close()
    db.conn.close()
    server.close()
    QLocalServer.removeServer(SOCKET_NAME)
    if bridge.restart_args is not None:
        os.execv(sys.executable, [sys.executable, str(ASSETS.parent / "main.py"), *bridge.restart_args])
    return rc
