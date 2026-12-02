"""Ajustes locales compartidos por el panel y el diálogo general."""
from PyQt6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
                             QSpinBox, QVBoxLayout, QWidget)

from ..layout import scrollable
from ..widgets import button, label

PRESETS = [("Clásico 25/5", 25, 5, 15), ("Largo 50/10", 50, 10, 30),
           ("Profundo 90/20", 90, 20, 30), ("Corto 15/3", 15, 3, 10)]


class TimerSettings(QWidget):
    def __init__(self, db, bus, engine):
        super().__init__()
        self.db, self.bus, self.engine = db, bus, engine
        self.controls = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        for title, key, lo, hi, suffix in (
            ("Trabajo por pomodoro", "pomo_work", 1, 180, " min"),
            ("Descanso corto", "pomo_short", 1, 60, " min"),
            ("Descanso largo", "pomo_long", 1, 90, " min"),
            ("Descanso largo cada", "pomo_long_every", 1, 12, " pomodoros"),
            ("Objetivo diario", "daily_goal_minutes", 10, 960, " min"),
            ("Flow: pomodoros de trabajo", "flow_work_count", 1, 48, ""),
            ("Flow: descansos en la bolsa", "flow_break_count", 1, 48, ""),
        ):
            spin = QSpinBox()
            spin.setRange(lo, hi)
            spin.setSuffix(suffix)
            spin.setValue(db.get_int(key, lo))
            spin.valueChanged.connect(lambda value, key=key: self._set(key, value))
            self.controls[key] = spin
            form.addRow(title, spin)
        lay.addLayout(form)
        self.formula = label("", "Accent", wrap=True)
        lay.addWidget(self.formula)
        lay.addWidget(label("En Flowmodoro eliges cuándo descansar. El trabajo cuenta hacia arriba y las pausas "
                            "consumen una bolsa finita. Los cambios se aplican al siguiente bloque si ya empezaste.", "Dim", wrap=True))
        presets = QGridLayout()
        for i, (title, work, short, long) in enumerate(PRESETS):
            presets.addWidget(button(title, "Chip", lambda _, w=work, s=short, l=long: self._preset(w, s, l)), i // 2, i % 2)
        lay.addLayout(presets)
        for title, key in (
            ("Auto descanso (Pomodoro)", "pomo_auto_breaks"),
            ("Auto trabajo (Pomodoro)", "pomo_auto_work"),
            ("Sonido al terminar", "pomo_sound"),
            ("Notificación del escritorio", "pomo_notify"),
            ("Cubrir ventana al iniciar", "focus_on_start"),
        ):
            check = QCheckBox(title)
            check.setChecked(db.get(key) == "1")
            check.toggled.connect(lambda value, key=key: self._set(key, int(value)))
            self.controls[key] = check
            lay.addWidget(check)
        bus.dataChanged.connect(self._sync)
        self._sync("settings")

    def _set(self, key, value):
        self.db.set(key, value)
        self.engine.reload_durations()
        self.bus.dataChanged.emit("settings")

    def _preset(self, work, short, long):
        for key, value in (("pomo_work", work), ("pomo_short", short), ("pomo_long", long)):
            self.db.set(key, value)
        self.engine.reload_durations()
        self.bus.dataChanged.emit("settings")

    def _sync(self, what):
        if what != "settings":
            return
        for key, control in self.controls.items():
            control.blockSignals(True)
            if isinstance(control, QCheckBox):
                control.setChecked(self.db.get(key) == "1")
            else:
                control.setValue(self.db.get_int(key))
            control.blockSignals(False)
        work = self.db.get_int("flow_work_count") * self.db.get_int("pomo_work")
        rest = self.db.get_int("flow_break_count") * self.db.get_int("pomo_short")
        self.formula.setText(f"Próximo bloque Flow: {work} min de trabajo · {rest} min de descanso")


class SettingsDialog(QDialog):
    def __init__(self, db, bus, engine, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configuración de Tidepool")
        self.resize(550, 700)
        lay = QVBoxLayout(self)
        content = QWidget()
        body = QVBoxLayout(content)
        body.addWidget(label("Apariencia y concentración", "H2"))
        form = QFormLayout()
        for title, key, lo, hi, suffix in (
            ("Opacidad del fondo", "background_opacity", 30, 100, " %"),
            ("Desenfoque en concentración", "focus_blur", 0, 32, " px"),
        ):
            spin = QSpinBox()
            spin.setRange(lo, hi)
            spin.setSuffix(suffix)
            spin.setValue(db.get_int(key))
            spin.valueChanged.connect(lambda value, k=key: self._appearance(db, bus, k, value))
            form.addRow(title, spin)
        body.addLayout(form)
        body.addWidget(label("El desenfoque afecta al contenido de Tidepool detrás del contador. "
                             "No aplica desenfoque al fondo del escritorio ni cambia ajustes globales de KDE.", "Dim", wrap=True))
        body.addWidget(label("Temporizador e intervalos", "H2"))
        body.addWidget(TimerSettings(db, bus, engine))
        lay.addWidget(scrollable(content), 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        body.addWidget(label("Los ajustes se guardan al cambiarlos.", "Muted"))

    def _appearance(self, db, bus, key, value):
        db.set(key, value)
        bus.dataChanged.emit("settings")
