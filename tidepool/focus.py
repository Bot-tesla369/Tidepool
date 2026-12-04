"""Contador sobre la ventana, con contenido de fondo desenfocado."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from .theme import phase_style
from .widgets import ProgressRing, button, fmt_duration, label


class FocusOverlay(QFrame):
    def __init__(self, db, engine, leave, parent):
        super().__init__(parent)
        self.db, self.engine = db, engine
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        shortcut = QShortcut(QKeySequence("Space"), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(engine.toggle)
        self.setObjectName("FocusOverlay")
        self.setStyleSheet("QFrame#FocusOverlay { background: rgba(0,0,0,215); }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        head = QHBoxLayout()
        self.heading = label("Concentración", "H2")
        head.addWidget(self.heading)
        head.addStretch()
        head.addWidget(button("Volver · Esc", None, leave))
        lay.addLayout(head)
        self.task = label("", "Muted", wrap=True)
        self.task.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.task)
        self.ring = ProgressRing(150, 12)
        lay.addWidget(self.ring, 1)
        self.budget = label("", "Accent", wrap=True)
        self.budget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.budget)
        controls = QHBoxLayout()
        controls.addStretch()
        self.play = button("Pausar", "Primary", engine.toggle)
        controls.addWidget(self.play)
        self.phase = button("Cambiar fase", None, engine.skip)
        controls.addWidget(self.phase)
        controls.addStretch()
        lay.addLayout(controls)
        self.hint = label("Puedes volver a la app sin detener el contador.", "Muted")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.hint)
        engine.tick.connect(self.refresh)
        engine.stateChanged.connect(self.refresh)
        self.hide()

    def refresh(self):
        e = self.engine
        s = phase_style(e.mode != "work")
        self.heading.setText(f"{s['icon']}  {s['name']}")
        self.heading.setStyleSheet(f"font-size: 20pt; color: {s['color']};")
        self.setStyleSheet(f"QFrame#FocusOverlay {{ background: qradialgradient(cx:0.5, cy:0.45, radius:0.8, fx:0.5, fy:0.45,"
                           f" stop:0 {s['tint']}, stop:1 rgba(0,0,0,225)); border: 4px solid {s['color']}; }}")
        self.ring.color = QColor(s["color"])
        self.play.setStyleSheet(f"QPushButton {{ background: {s['color']}; border-color: {s['color']}; color: {s['on']}; }}")
        self.budget.setStyleSheet(f"color: {s['color']};")
        self.ring.setValue(e.progress())
        self.ring.setText(e.text(), e.label().upper())
        self.play.setText("Pausar" if e.running else "Continuar")
        self.play.setEnabled(e.remaining > 0)
        t = self.db.task(e.task_id) if e.task_id else None
        self.task.setText(t["title"] if t else "Sin tarea asociada")
        self.budget.setText((f"Trabajo {fmt_duration(e.flow['work_done'])} / {fmt_duration(e.flow['work_goal'])}"
                             f" · Bolsa disponible {fmt_duration(e.flow['break_left'])}") if e.is_flow else "")
        self.phase.setText(("Descansar" if e.mode == "work" else "Trabajar") if e.is_flow else "Saltar fase")
        self.phase.setEnabled(not e.is_flow or e.duration_for("short" if e.mode == "work" else "work") > 0)
