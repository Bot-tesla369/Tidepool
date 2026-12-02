"""Recordatorios recurrentes: pagos, suscripciones, servicios, citas…"""
from datetime import date

from PyQt6.QtCore import QDate, Qt, QTime
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFormLayout, QHBoxLayout, QLineEdit,
                             QMessageBox, QPlainTextEdit, QRadioButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget,
                             QStackedWidget)

from ..widgets import ColorRow, button, label
from .calendar import WD_SHORT

REPEAT = [("none", "Una sola vez"), ("weekly", "Cada semana"), ("biweekly", "Cada 2 semanas"),
          ("monthly", "Cada mes"), ("yearly", "Cada año")]
NOTICES = [(-1, "Sin aviso"), (0, "El mismo día / a la hora"), (60, "1 hora antes"), (120, "2 horas antes"),
           (1440, "1 día antes"), (4320, "3 días antes"), (10080, "1 semana antes")]
REPEAT_NAMES = dict(REPEAT)


def fmt_date(d: date) -> str:
    return f"{WD_SHORT[d.weekday()].capitalize()} {d:%d/%m/%Y}"


def describe(db, event) -> str:
    """Resumen de una serie para la lista: próxima fecha, repetición y final."""
    upcoming = db.series_dates(event["id"], date.today(), 1)
    parts = [("Próximo: " + fmt_date(upcoming[0])) if upcoming else "Finalizado"]
    if not event["all_day"]:
        parts.append(event["start"][11:16])
    parts.append(REPEAT_NAMES.get(event["recurrence"], event["recurrence"]))
    if event["recurrence_until"]:
        parts.append(f"hasta {date.fromisoformat(event['recurrence_until']):%d/%m/%Y}")
    return " · ".join(parts)


def _date_edit(value: date) -> QDateEdit:
    edit = QDateEdit(QDate(value.year, value.month, value.day))
    edit.setCalendarPopup(True)
    edit.calendarWidget().setFirstDayOfWeek(Qt.DayOfWeek.Sunday)
    edit.setDisplayFormat("dd/MM/yyyy")
    return edit


class ReminderDialog(QDialog):
    def __init__(self, db, event=None, day: date | None = None, parent=None):
        super().__init__(parent)
        self.db, self.event = db, event
        self.day = day  # fecha de la serie desde la que se abrió
        self.removed = False
        self.setWindowTitle("Editar recordatorio" if event else "Nuevo recordatorio")
        self.setMinimumWidth(440)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(12)
        form = QFormLayout()
        form.setSpacing(10)
        self.name = QLineEdit(event["title"] if event else "")
        self.name.setPlaceholderText("Claude, YouTube Premium, alquiler, gas, cita médica…")
        form.addRow("Título", self.name)
        first = date.fromisoformat(event["start"][:10]) if event else day or date.today()
        self.date = _date_edit(first)
        form.addRow("Primera fecha" if event else "Fecha", self.date)

        self.has_time = QCheckBox("Con hora")
        self.has_time.setChecked(bool(event and not event["all_day"]))
        self.time = QTimeEdit(QTime.fromString(event["start"][11:16], "HH:mm") if self.has_time.isChecked()
                              else QTime(9, 0))
        self.time.setDisplayFormat("HH:mm")
        self.time.setEnabled(self.has_time.isChecked())
        self.has_time.toggled.connect(self.time.setEnabled)
        time_row = QHBoxLayout()
        time_row.addWidget(self.has_time)
        time_row.addWidget(self.time, 1)
        form.addRow("Hora", time_row)

        self.repeat = QComboBox()
        for key, text in REPEAT:
            self.repeat.addItem(text, key)
        self.repeat.setCurrentIndex(max(0, self.repeat.findData(event["recurrence"] if event else "monthly")))
        form.addRow("Repetir", self.repeat)

        self.end_mode = QComboBox()
        for key, text in (("never", "Nunca"), ("times", "Después de varias veces"), ("until", "En una fecha")):
            self.end_mode.addItem(text, key)
        self.end_value = QStackedWidget()
        self.end_value.addWidget(QWidget())
        self.times = QSpinBox()
        self.times.setRange(1, 600)
        self.times.setValue(12)
        self.times.setSuffix(" veces en total")
        self.end_value.addWidget(self.times)
        saved_until = event["recurrence_until"] if event else None
        self.until = _date_edit(date.fromisoformat(saved_until) if saved_until else first.replace(
            year=first.year + 1, day=min(first.day, 28)))
        self.end_value.addWidget(self.until)
        self.end_mode.currentIndexChanged.connect(self.end_value.setCurrentIndex)
        if saved_until:
            self.end_mode.setCurrentIndex(self.end_mode.findData("until"))
        end_row = QHBoxLayout()
        end_row.addWidget(self.end_mode, 1)
        end_row.addWidget(self.end_value, 1)
        form.addRow("Termina", end_row)
        self.repeat.currentIndexChanged.connect(self._repeat_changed)

        self.notice = QComboBox()
        for minutes, text in NOTICES:
            self.notice.addItem(text, minutes)
        saved_notice = event["reminder_minutes"] if event else 1440
        if self.notice.findData(saved_notice) < 0:
            self.notice.addItem(f"{saved_notice} minutos antes", saved_notice)
        self.notice.setCurrentIndex(self.notice.findData(saved_notice))
        form.addRow("Aviso", self.notice)
        self.colors = ColorRow(event["color"] if event else "#ffab00")
        form.addRow("Color", self.colors)
        self.notes = QPlainTextEdit(event["description"] if event else "")
        self.notes.setPlaceholderText("Monto, tarjeta, dirección… (opcional)")
        self.notes.setFixedHeight(80)
        form.addRow("Notas", self.notes)
        root.addLayout(form)

        skipped = len(db.skipped_dates(event["id"])) if event else 0
        self.restore = QCheckBox(f"Restaurar las fechas quitadas ({skipped})")
        self.restore.setVisible(bool(skipped))
        root.addWidget(self.restore)
        hint = ("Los cambios se aplican a toda la serie; cambiar la primera fecha o la repetición restaura "
                "las fechas quitadas sueltas. " if event else "")
        root.addWidget(label(hint + "Sin hora, los avisos se calculan para las 09:00. Requieren Tidepool abierto, "
                             "incluso en bandeja.", "Dim", wrap=True))
        actions = QHBoxLayout()
        if event:
            self.remove_btn = button("Quitar…", "Danger", self._remove)
            actions.addWidget(self.remove_btn)
        actions.addStretch()
        actions.addWidget(button("Cancelar", None, self.reject))
        save = button("Guardar", "Primary", self._ok)
        save.setDefault(True)
        actions.addWidget(save)
        root.addLayout(actions)
        self._repeat_changed()
        self.name.setFocus()

    def _repeat_changed(self, *_):
        repeats = self.repeat.currentData() != "none"
        self.end_mode.setEnabled(repeats)
        self.end_value.setEnabled(repeats)

    def _ok(self):
        if not self.name.text().strip():
            self.name.setFocus()
            return
        values = self.values()
        if values["until"] and values["until"] < values["day"]:
            QMessageBox.warning(self, "Fechas", "La fecha final no puede ser anterior a la primera fecha.")
            return
        self.accept()

    def _remove(self):
        if remove_reminder(self.db, self.event, self.day, self):
            self.removed = True
            self.accept()

    def values(self):
        repeats = self.repeat.currentData() != "none"
        end = self.end_mode.currentData() if repeats else "never"
        return dict(title=self.name.text().strip(), day=self.date.date().toPyDate(),
                    time=self.time.time().toString("HH:mm") if self.has_time.isChecked() else None,
                    recurrence=self.repeat.currentData(),
                    times=self.times.value() if end == "times" else None,
                    until=self.until.date().toPyDate() if end == "until" else None,
                    reminder_minutes=self.notice.currentData(), color=self.colors.color,
                    notes=self.notes.toPlainText().strip(), restore=self.restore.isChecked())


class RemoveDialog(QDialog):
    """Quitar una serie repetida: desde una fecha en adelante, varias fechas o completa."""

    def __init__(self, db, event, day: date | None = None, parent=None):
        super().__init__(parent)
        self.db, self.event = db, event
        self.setWindowTitle("Quitar recordatorio")
        self.setMinimumWidth(420)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(10)
        root.addWidget(label(f"¿Qué quieres quitar de «{event['title']}»?", "H2", wrap=True))
        form = QFormLayout()
        self.since = QComboBox()
        today = date.today()
        # Fechas pasadas solo si se abrió una de ellas; después, las 36 siguientes.
        dates = db.series_dates(event["id"], min(day or today, today), 5000)
        dates = dates[:sum(d < today for d in dates) + 36]
        if not dates:
            dates = db.series_dates(event["id"], date.min, 5000)[-1:]
        for d in dates:
            self.since.addItem(fmt_date(d), d)
        wanted = day or next((d for d in dates if d >= today), dates[-1] if dates else None)
        self.since.setCurrentIndex(dates.index(wanted) if wanted in dates else 0)
        form.addRow("Desde la fecha", self.since)
        root.addLayout(form)
        self.following = QRadioButton("Esta fecha y todas las siguientes (no renovar)")
        self.following.setChecked(True)
        root.addWidget(self.following)
        row = QHBoxLayout()
        self.some = QRadioButton("Solo esta cantidad de fechas:")
        self.count = QSpinBox()
        self.count.setRange(1, 600)
        row.addWidget(self.some)
        row.addWidget(self.count)
        row.addStretch()
        root.addLayout(row)
        self.everything = QRadioButton("Toda la serie, incluidas las fechas anteriores")
        root.addWidget(self.everything)
        if day is None and not db.series_dates(event["id"], today, 1):
            self.everything.setChecked(True)  # serie finalizada
        self.preview = label("", "Muted", wrap=True)
        self.preview.setMinimumHeight(44)
        root.addWidget(self.preview)
        for signal in (self.since.currentIndexChanged, self.count.valueChanged,
                       self.following.toggled, self.some.toggled, self.everything.toggled):
            signal.connect(self._update_preview)
        self.count.valueChanged.connect(lambda *_: self.some.setChecked(True))
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("Cancelar", None, self.reject))
        actions.addWidget(button("Quitar", "Danger", self.accept))
        root.addLayout(actions)
        self._update_preview()

    def _update_preview(self, *_):
        day = self.since.currentData()
        if self.everything.isChecked():
            text = "Se eliminará el recordatorio completo."
        elif self.some.isChecked():
            dates = self.db.series_dates(self.event["id"], day, self.count.value())
            if len(dates) == 1:
                text = f"Se quitará solo el {dates[0]:%d/%m/%Y}."
            else:
                text = f"Se quitarán {len(dates)} fechas: del {dates[0]:%d/%m/%Y} al {dates[-1]:%d/%m/%Y}."
            after = self.db.series_dates(self.event["id"], dates[-1], 2)[1:]
            text += f" La serie continúa el {after[0]:%d/%m/%Y}." if after else " No quedan fechas posteriores."
        else:
            text = f"Desde el {day:%d/%m/%Y} ya no aparecerá. Las fechas anteriores se conservan."
        self.preview.setText(text)

    def apply(self):
        eid, day = self.event["id"], self.since.currentData()
        if self.everything.isChecked():
            self.db.delete_event(eid)
        elif self.some.isChecked():
            self.db.skip_dates(eid, day, self.count.value())
        else:
            self.db.end_series_from(eid, day)


def remove_reminder(db, event, day=None, parent=None) -> bool:
    if event["recurrence"] == "none":
        answer = QMessageBox.question(parent, "Quitar recordatorio", f"¿Eliminar «{event['title']}»?")
        if answer != QMessageBox.StandardButton.Yes:
            return False
        db.delete_event(event["id"])
        return True
    dialog = RemoveDialog(db, event, day, parent)
    if not dialog.exec():
        return False
    dialog.apply()
    return True


def edit_reminder(db, bus, event=None, day=None, parent=None) -> bool:
    dialog = ReminderDialog(db, event, day, parent)
    if not dialog.exec():
        return False
    if not dialog.removed:
        db.save_reminder(**dialog.values(), eid=event["id"] if event else None)
    bus.dataChanged.emit("events")
    return True
