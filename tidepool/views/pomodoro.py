"""Pomodoro con duraciones personalizadas."""
from __future__ import annotations

from datetime import date, datetime

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QHBoxLayout,
                             QListWidget, QListWidgetItem, QVBoxLayout, QWidget, QSplitter, QMessageBox)

from .. import theme as T
from ..core import MODES
from ..layout import scrollable
from .settings import TimerSettings
from ..widgets import Card, ProgressRing, button, fmt_duration, label

class PomodoroView(QWidget):
    def __init__(self, db, bus, engine):
        super().__init__()
        self.db, self.bus, self.engine = db, bus, engine
        root = QHBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(18)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setHandleWidth(8)
        root.addWidget(self.splitter)
        self.main_widget = QWidget()
        self.splitter.addWidget(self.main_widget)
        # ---------- columna principal ----------
        main = QVBoxLayout(self.main_widget)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(14)
        head = QHBoxLayout()
        self.technique = QComboBox()
        self.technique.addItem("Pomodoro", "pomodoro")
        self.technique.addItem("Flowmodoro", "flow")
        self.technique.setCurrentIndex(max(0, self.technique.findData(engine.technique)))
        self.technique.currentIndexChanged.connect(lambda: engine.set_technique(self.technique.currentData()))
        head.addWidget(self.technique)
        head.addStretch()
        self.settings_btn = button("⚙ Ajustes ⇄", "Chip", self._toggle_settings, "Ocultar o mostrar el panel derecho")
        head.addWidget(self.settings_btn)
        main.addLayout(head)
        phases = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.mode_btns = {}
        for key, (name, _) in MODES.items():
            b = button(name, "Chip")
            b.setCheckable(True)
            b.clicked.connect(lambda _, k=key: self.engine.set_mode(k))
            self.mode_group.addButton(b)
            self.mode_btns[key] = b
            phases.addWidget(b)
        main.addLayout(phases)

        ring_card = QFrame()
        ring_card.setObjectName("Card")
        rl = QVBoxLayout(ring_card)
        rl.setContentsMargins(24, 24, 24, 24)
        rl.setSpacing(16)
        self.ring = ProgressRing(220, 12)
        rl.addWidget(self.ring, 1)
        self.cycle_lbl = label("", "Muted")
        self.cycle_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cycle_lbl.setWordWrap(True)
        rl.addWidget(self.cycle_lbl)
        self.flow_summary = label("", "Accent", wrap=True)
        self.flow_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rl.addWidget(self.flow_summary)

        ctr = QHBoxLayout()
        ctr.addStretch()
        self.reset_btn = button("↺", "Round", self._reset, "Reiniciar (R)")
        self.play_btn = button("▶", "BigRound", self.engine.toggle, "Iniciar / pausar (Espacio)")
        self.skip_btn = button("⏭", "Round", self.engine.skip, "Saltar (S)")
        ctr.addWidget(self.reset_btn)
        ctr.addSpacing(18)
        ctr.addWidget(self.play_btn)
        ctr.addSpacing(18)
        ctr.addWidget(self.skip_btn)
        ctr.addStretch()
        rl.addLayout(ctr)

        tl = QHBoxLayout()
        tl.addStretch()
        tl.addWidget(label("Trabajando en:", "Muted"))
        self.task_combo = QComboBox()
        self.task_combo.setMinimumWidth(160)
        self.task_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.task_combo.currentIndexChanged.connect(self._task_changed)
        tl.addWidget(self.task_combo)
        self.done_task_btn = button("✓ Completar tarea", "Ghost", self._complete_task)

        tl.addStretch()
        rl.addLayout(tl)
        rl.addWidget(self.done_task_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        main.addWidget(ring_card, 1)

        stats = QHBoxLayout()
        self.s_today = self._mini("POMODOROS HOY")
        self.s_focus = self._mini("ENFOQUE HOY")
        self.s_goal = self._mini("OBJETIVO DIARIO")
        for c in (self.s_today, self.s_focus, self.s_goal):
            stats.addWidget(c[0])
        main.addLayout(stats)
        # Panel plegable y redimensionable; el temporizador conserva el espacio restante.
        side_widget = QWidget()
        side = QVBoxLayout(side_widget)
        side.setContentsMargins(0, 0, 0, 0)
        cfg = Card("Configuración")
        self.timer_settings = TimerSettings(db, bus, engine)
        cfg.lay.addWidget(self.timer_settings)
        side.addWidget(cfg)
        hist = Card("Historial reciente")
        self.history = QListWidget()
        self.history.setMinimumHeight(150)
        hist.lay.addWidget(self.history)
        side.addWidget(hist, 1)
        self.side_panel = scrollable(side_widget)
        self.side_panel.setMinimumWidth(260)
        self.splitter.addWidget(self.side_panel)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.splitter.setCollapsible(0, False)
        self.splitter.setSizes([db.get_int("pomo_main_width", 650), db.get_int("pomo_side_width", 340)])
        self.side_panel.setVisible(db.get("pomo_settings_visible") == "1")
        self.splitter.splitterMoved.connect(self._save_sizes)

        for key, slot in ((Qt.Key.Key_Space, self.engine.toggle), (Qt.Key.Key_R, self._reset),
                          (Qt.Key.Key_S, self.engine.skip)):
            sc = QShortcut(QKeySequence(key), self)
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            sc.activated.connect(slot)

        engine.tick.connect(self._tick)
        engine.stateChanged.connect(self._state)
        self.refresh()
        self._state()
        self._tick()

    # ---------- helpers ----------
    def _mini(self, cap):
        f = QFrame()
        f.setObjectName("Card")
        l = QVBoxLayout(f)
        l.setContentsMargins(16, 12, 16, 12)
        c = label(cap, "StatLabel")
        v = label("0", "H2")
        l.addWidget(c)
        l.addWidget(v)
        return f, v

    def _toggle_settings(self):
        visible = self.side_panel.isHidden() or self.splitter.sizes()[1] == 0
        self.side_panel.setVisible(visible)
        if visible:
            self.splitter.setSizes([self.db.get_int("pomo_main_width", 650), self.db.get_int("pomo_side_width", 340)])
        self.db.set("pomo_settings_visible", int(visible))

    def _save_sizes(self, *_):
        main, side = self.splitter.sizes()
        if side:
            self.db.set("pomo_main_width", main)
            self.db.set("pomo_side_width", side)

    def _reset(self):
        if self.engine.is_flow and (self.engine.flow["work_done"] or self.engine.flow["break_left"] < self.engine.flow["break_budget"]):
            if QMessageBox.question(self, "Nuevo bloque Flowmodoro", "¿Cerrar el bloque actual y reiniciar sus bolsas de trabajo y descanso? El historial se conserva.") != QMessageBox.StandardButton.Yes:
                return
        self.engine.reset()

    # ---------- engine ----------
    def _tick(self):
        e = self.engine
        self.ring.setValue(e.progress())
        self.ring.setText(e.text(), e.label().upper())
        self.flow_summary.setVisible(e.is_flow)
        if e.is_flow:
            self.flow_summary.setText(f"Trabajo {fmt_duration(e.flow['work_done'])} / {fmt_duration(e.flow['work_goal'])}"
                                     f" · Descanso disponible {fmt_duration(e.flow['break_left'])}")

    def _state(self):
        e = self.engine
        self.technique.blockSignals(True)
        self.technique.setCurrentIndex(self.technique.findData(e.technique))
        self.technique.blockSignals(False)
        self.mode_btns["long"].setVisible(not e.is_flow)
        self.mode_btns["work"].setText("Trabajar" if e.is_flow else "Enfoque")
        self.mode_btns["short"].setText("Descansar" if e.is_flow else "Descanso corto")
        for key in ("work", "short"):
            self.mode_btns[key].setEnabled(not e.is_flow or e.duration_for(key) > 0)
        self.mode_btns[e.mode].setChecked(True)
        self.play_btn.setEnabled(e.remaining > 0)
        self.skip_btn.setToolTip("Alternar trabajo y descanso" if e.is_flow else "Saltar fase (S)")
        self.play_btn.setText("❚❚" if e.running else "▶")
        self.ring.color = QColor(T.ACCENT if e.mode == "work" else "#ff8a80")
        every = max(1, self.db.get_int("pomo_long_every", 4))
        n = e.cycle % every
        dots = "●" * n + "○" * (every - n)
        self.cycle_lbl.setText(("Bloque terminado · Reinicia para crear otro" if not e.flow["break_left"] and e.flow["work_done"] >= e.flow["work_goal"] else
                                "Cambia de fase cuando lo necesites; pausa detiene ambos contadores") if e.is_flow else
                               f"Ciclo  {dots}   ·   {e.cycle} completados en esta sesión")
        self._tick()
        self.ring.update()

    # ---------- tareas ----------
    def fill_tasks(self):
        cur = self.engine.task_id
        self.task_combo.blockSignals(True)
        self.task_combo.clear()
        self.task_combo.addItem("— Sin tarea —", None)
        rows = self.db.q("SELECT t.id, t.title, p.name pname FROM tasks t LEFT JOIN projects p ON p.id=t.project_id "
                         "WHERE t.done=0 ORDER BY CASE WHEN t.due_date IS NULL THEN 1 ELSE 0 END, t.due_date, "
                         "t.priority DESC, t.id LIMIT 300")
        for r in rows:
            self.task_combo.addItem(f"{r['title']}" + (f"   · {r['pname']}" if r["pname"] else ""), r["id"])
        if cur and self.task_combo.findData(cur) < 0:
            t = self.db.task(cur)
            if t:
                self.task_combo.addItem(t["title"], cur)
        self.task_combo.setCurrentIndex(max(0, self.task_combo.findData(cur)))
        self.task_combo.blockSignals(False)
        self.done_task_btn.setVisible(cur is not None)

    def set_task(self, tid):
        if self.engine.task_id != tid:
            self.engine.checkpoint()
        self.engine.task_id = tid
        t = self.db.task(tid) if tid else None
        self.engine.project_id = t["project_id"] if t else None
        self.fill_tasks()

    def _task_changed(self):
        self.set_task(self.task_combo.currentData())

    def _complete_task(self):
        if self.engine.task_id:
            self.engine.checkpoint()
            self.db.set_task_done(self.engine.task_id, True)
            self.set_task(None)
            self.bus.dataChanged.emit("tasks")

    # ---------- refresco ----------
    def refresh_stats(self):
        today = date.today()
        secs = self.db.focus_seconds_on(today)
        goal = self.db.get_int("daily_goal_minutes", 120)
        self.s_today[1].setText(str(self.db.pomodoros_on(today)))
        self.s_focus[1].setText(fmt_duration(secs))
        pct = int(min(999, secs / 60 / goal * 100)) if goal else 0
        self.s_goal[1].setText(f"{pct}%  de {fmt_duration(goal * 60)}")

    def refresh(self, what=None):
        self.fill_tasks()
        self.refresh_stats()
        self.history.clear()
        names = {"flow_work": "⏱ Flowmodoro", "work": "🍅 Enfoque", "short": "☕ Descanso", "long": "🌙 Descanso largo"}
        sessions = self.db.recent_sessions(30)
        if not sessions:
            it = QListWidgetItem("Aún no hay sesiones registradas")
            it.setForeground(QColor(T.DIM))
            self.history.addItem(it)
        for s in sessions:
            st = datetime.fromisoformat(s["started_at"])
            when = st.strftime("%H:%M") if st.date() == date.today() else st.strftime("%d/%m %H:%M")
            extra = s["task_title"] or s["project_name"] or ""
            txt = f"{names.get(s['kind'], s['kind'])}  ·  {fmt_duration(s['seconds'])}  ·  {when}"
            if extra:
                txt += f"\n     {extra}"
            if not s["completed"]:
                txt += "   (interrumpido)"
            it = QListWidgetItem(txt)
            it.setForeground(QColor(T.TEXT if s["kind"] in ("work", "flow_work") else T.MUTED))
            self.history.addItem(it)
