"""Ajustes locales compartidos por el panel y el diálogo general."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGridLayout,
                             QHBoxLayout, QSlider, QSpinBox, QVBoxLayout, QWidget)

from ..audio import CUSTOM, OFF, SLOTS
from ..layout import scrollable
from ..widgets import button, label

PRESETS = [("Clásico 25/5", 25, 5), ("Largo 50/10", 50, 10),
           ("Profundo 90/20", 90, 20), ("Corto 15/3", 15, 3)]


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
            ("Descanso", "pomo_short", 1, 60, " min"),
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
        for i, (title, work, short) in enumerate(PRESETS):
            presets.addWidget(button(title, "Chip", lambda _, w=work, s=short: self._preset(w, s)), i // 2, i % 2)
        lay.addLayout(presets)
        for title, key in (
            ("Auto descanso (Pomodoro)", "pomo_auto_breaks"),
            ("Auto trabajo (Pomodoro)", "pomo_auto_work"),
            ("Campanas al cambiar de fase", "pomo_sound"),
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

    def _preset(self, work, short):
        for key, value in (("pomo_work", work), ("pomo_short", short)):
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


class SoundSettings(QWidget):
    """Campanas de cambio de fase y ruido de fondo de cada modo."""

    def __init__(self, db, bus, engine):
        super().__init__()
        self.db, self.bus, self.engine = db, bus, engine
        self.combos = {}
        self.sliders = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        for slot, (title, catalog, _) in SLOTS.items():
            lay.addWidget(label(title, "Muted", wrap=True))
            row = QHBoxLayout()
            combo = QComboBox()
            combo.addItem("Apagado" if slot.startswith("noise") else "Sin sonido", OFF)
            for key, name in catalog.items():
                combo.addItem(name, key)
            combo.addItem("Archivo propio…", CUSTOM)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(14)
            combo.activated.connect(lambda _, s=slot: self._choose(s))
            self.combos[slot] = combo
            row.addWidget(combo, 1)
            row.addWidget(button("▶", "Chip", lambda _, s=slot: self._preview(s), "Probar / detener"))
            lay.addLayout(row)
        form = QFormLayout()
        for title, key in (("Volumen de campanas", "bell_volume"), ("Volumen del fondo", "noise_volume")):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.valueChanged.connect(lambda value, k=key: self._set(k, value))
            self.sliders[key] = slider
            form.addRow(title, slider)
        lay.addLayout(form)
        bus.dataChanged.connect(self._sync)
        self._sync("settings")

    def _set(self, key, value):
        self.db.set(key, value)
        self.bus.dataChanged.emit("settings")

    def _choose(self, slot):
        choice = self.combos[slot].currentData()
        if choice == CUSTOM:
            path, _ = QFileDialog.getOpenFileName(self, SLOTS[slot][0], self.db.get(slot + "_file", ""),
                                                  "Audio (*.wav *.ogg *.oga *.mp3 *.flac *.m4a *.opus)")
            if not path:
                self._sync("settings")
                return
            self.db.set(slot + "_file", path)
        self._set(slot, choice)

    def _preview(self, slot):
        audio = getattr(self.engine, "audio", None)
        if audio:
            audio.preview(slot)

    def _sync(self, what):
        if what != "settings":
            return
        for slot, combo in self.combos.items():
            combo.setCurrentIndex(max(0, combo.findData(self.db.get(slot, OFF))))
            path = self.db.get(slot + "_file", "")
            combo.setToolTip(path if combo.currentData() == CUSTOM else "")
        for key, slider in self.sliders.items():
            slider.blockSignals(True)
            slider.setValue(self.db.get_int(key, 70))
            slider.blockSignals(False)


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
        body.addWidget(label("Sincronización Bluetooth", "H2"))
        if parent is not None and hasattr(parent, "bluetooth"):
            sync = parent.bluetooth
            phone = QComboBox()
            status = label(sync.status, "Dim", wrap=True)

            def update_devices(devices):
                phone.blockSignals(True)
                phone.clear()
                phone.addItem("Desactivada", "")
                for address, name in sorted(devices.items(), key=lambda item: item[1].casefold()):
                    phone.addItem(f"{name} ({address})", address)
                if sync.peer and sync.peer not in devices:
                    phone.addItem(f"Teléfono guardado ({sync.peer})", sync.peer)
                phone.setCurrentIndex(max(0, phone.findData(sync.peer)))
                phone.blockSignals(False)

            body.addWidget(label("Empareja el teléfono en KDE y selecciónalo aquí.", "Dim", wrap=True))
            body.addWidget(phone)
            body.addWidget(button("Actualizar lista de equipos", "Ghost", sync.refresh))
            body.addWidget(status)
            update_devices(sync.devices)
            sync.devices_changed.connect(update_devices)
            sync.status_changed.connect(status.setText)
            phone.currentIndexChanged.connect(lambda _: sync.select(phone.currentData()))
            self.finished.connect(lambda _: sync.devices_changed.disconnect(update_devices))
            sync.refresh()
        body.addWidget(label("Temporizador e intervalos", "H2"))
        body.addWidget(TimerSettings(db, bus, engine))
        body.addWidget(label("Campanas y ruido de fondo", "H2"))
        body.addWidget(SoundSettings(db, bus, engine))
        lay.addWidget(scrollable(content), 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        body.addWidget(label("Los ajustes se guardan al cambiarlos.", "Muted"))

    def _appearance(self, db, bus, key, value):
        db.set(key, value)
        bus.dataChanged.emit("settings")
