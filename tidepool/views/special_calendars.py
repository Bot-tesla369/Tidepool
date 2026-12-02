"""Calendarios de feriados, cumpleaños y recordatorios, independientes de las carpetas de proyectos."""
from datetime import date
import calendar

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout,
                             QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                             QPlainTextEdit, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from ..special_calendars import HOLIDAY_CHECKED, HOLIDAY_SOURCE, peru_holidays
from ..widgets import button, label
from .calendar import MONTHS, WD_LONG, REMINDERS
from .reminders import describe, edit_reminder, remove_reminder


class BirthdayDialog(QDialog):
    def __init__(self, db, event=None, parent=None):
        super().__init__(parent)
        self.db, self.event = db, event
        self.deleted = False
        self.setWindowTitle("Editar cumpleaños" if event else "Añadir cumpleaños")
        self.setMinimumWidth(360)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(12)
        form = QFormLayout()
        self.name = QLineEdit(event["title"] if event else "")
        self.name.setPlaceholderText("Nombre de tu familiar")
        form.addRow("Nombre", self.name)
        original = date.fromisoformat(event["start"][:10]) if event else date.today()
        self.day = QSpinBox()
        self.month = QComboBox()
        self.month.addItems([m.capitalize() for m in MONTHS])
        self.month.setCurrentIndex(original.month - 1)
        self.month.currentIndexChanged.connect(self._month_changed)
        self._month_changed()
        self.day.setValue(original.day)
        birthday = QHBoxLayout()
        birthday.addWidget(self.day)
        birthday.addWidget(self.month, 1)
        form.addRow("Día y mes", birthday)
        self.reminder = QComboBox()
        for minutes, text in REMINDERS:
            self.reminder.addItem(text, minutes)
        self.reminder.setCurrentIndex(max(0, self.reminder.findData(event["reminder_minutes"] if event else -1)))
        form.addRow("Recordatorio", self.reminder)
        self.notes = QPlainTextEdit(event["description"] if event else "")
        self.notes.setPlaceholderText("Ideas de regalo, detalles… (opcional)")
        self.notes.setMaximumHeight(100)
        form.addRow("Notas", self.notes)
        root.addLayout(form)
        root.addWidget(label("Se repite cada año, sin proyecto ni año de nacimiento. "
                             "Los cumpleaños del 29 de febrero aparecen el 28 en años no bisiestos. "
                             "Los recordatorios se calculan para las 09:00 y requieren Tidepool abierto.", "Dim", wrap=True))
        actions = QHBoxLayout()
        if event:
            actions.addWidget(button("Eliminar", "Danger", self._delete))
        actions.addStretch()
        actions.addWidget(button("Cancelar", None, self.reject))
        save = button("Guardar", "Primary", self._ok)
        save.setDefault(True)
        actions.addWidget(save)
        root.addLayout(actions)
        self.name.setFocus()

    def _month_changed(self, *_):
        self.day.setRange(1, calendar.monthrange(2000, self.month.currentIndex() + 1)[1])

    def _ok(self):
        if not self.name.text().strip():
            self.name.setFocus()
            return
        self.accept()

    def _delete(self):
        if QMessageBox.question(self, "Eliminar cumpleaños", f"¿Eliminar el cumpleaños de «{self.event['title']}»?") == QMessageBox.StandardButton.Yes:
            self.db.delete_event(self.event["id"])
            self.deleted = True
            self.accept()

    def values(self):
        return dict(name=self.name.text().strip(), month=self.month.currentIndex() + 1,
                    day=self.day.value(), notes=self.notes.toPlainText(),
                    reminder_minutes=self.reminder.currentData())


def edit_birthday(db, bus, event=None, parent=None):
    dialog = BirthdayDialog(db, event, parent)
    if not dialog.exec():
        return False
    if not dialog.deleted:
        db.save_birthday(**dialog.values(), eid=event["id"] if event else None)
    bus.dataChanged.emit("events")
    return True


class SpecialCalendarsView(QWidget):
    def __init__(self, db, bus):
        super().__init__()
        self.db, self.bus = db, bus
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        root.addWidget(label("🗓 Calendarios especiales", "H1", wrap=True))
        root.addWidget(label("Feriados, cumpleaños y recordatorios de pagos o citas, separados de tus carpetas de proyectos.", "Muted", wrap=True))
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        holidays = QWidget()
        hl = QVBoxLayout(holidays)
        self.holidays_visible = QCheckBox("Mostrar feriados en Calendario y Dashboard")
        self.holidays_visible.toggled.connect(lambda v: self._visibility("peru_holidays", v))
        hl.addWidget(self.holidays_visible)
        year_row = QHBoxLayout()
        year_row.addWidget(label("Año", "Muted"))
        self.year = QSpinBox()
        self.year.setRange(2024, 2100)
        self.year.setValue(date.today().year)
        self.year.valueChanged.connect(self._fill_holidays)
        year_row.addWidget(self.year)
        year_row.addStretch()
        hl.addLayout(year_row)
        self.holidays = QListWidget()
        self.holidays.itemDoubleClicked.connect(self._open_holiday)
        hl.addWidget(self.holidays, 1)
        hl.addWidget(label("16 feriados nacionales por año, incluida Semana Santa. "
                           "No incluye días no laborables extraordinarios ni feriados regionales. "
                           "Doble clic en una fecha para verla en el calendario.", "Dim", wrap=True))
        source = label(f'<a href="{HOLIDAY_SOURCE}">Fuente: DL 713 y Ley 31822</a> · Consultado: {HOLIDAY_CHECKED}', "Dim", wrap=True)
        source.setOpenExternalLinks(True)
        hl.addWidget(source)
        hl.addWidget(label("Cálculo local con las normas consultadas; sin actualización automática de cambios legales.", "Dim", wrap=True))
        self.tabs.addTab(holidays, "🇵🇪 Feriados de Perú")

        birthdays = QWidget()
        bl = QVBoxLayout(birthdays)
        self.birthdays_visible = QCheckBox("Mostrar cumpleaños en Calendario y Dashboard")
        self.birthdays_visible.toggled.connect(lambda v: self._visibility("birthdays", v))
        bl.addWidget(self.birthdays_visible)
        self.birthday_list = QListWidget()
        self.birthday_list.itemDoubleClicked.connect(lambda *_: self.edit_selected())
        self.birthday_list.currentItemChanged.connect(lambda *_: self._selection_changed())
        bl.addWidget(self.birthday_list, 1)
        actions = QHBoxLayout()
        self.add_btn = button("＋ Cumpleaños", "Primary", self.new_birthday)
        self.edit_btn = button("Editar", None, self.edit_selected)
        actions.addWidget(self.add_btn)
        actions.addWidget(self.edit_btn)
        actions.addStretch()
        bl.addLayout(actions)
        bl.addWidget(label("Anota el nombre, el día y el mes. Cada cumpleaños se repite automáticamente todos los años.", "Dim", wrap=True))
        self.tabs.addTab(birthdays, "🎂 Cumpleaños")

        reminders = QWidget()
        rl = QVBoxLayout(reminders)
        self.reminders_visible = QCheckBox("Mostrar recordatorios en Calendario y Dashboard")
        self.reminders_visible.toggled.connect(lambda v: self._visibility("reminders", v))
        rl.addWidget(self.reminders_visible)
        self.reminder_list = QListWidget()
        self.reminder_list.itemDoubleClicked.connect(lambda *_: self.edit_selected_reminder())
        self.reminder_list.currentItemChanged.connect(lambda *_: self._selection_changed())
        rl.addWidget(self.reminder_list, 1)
        row = QHBoxLayout()
        self.add_reminder_btn = button("＋ Recordatorio", "Primary", self.new_reminder)
        self.edit_reminder_btn = button("Editar", None, self.edit_selected_reminder)
        self.remove_reminder_btn = button("Quitar…", "Danger", self.remove_selected_reminder)
        for widget in (self.add_reminder_btn, self.edit_reminder_btn, self.remove_reminder_btn):
            row.addWidget(widget)
        row.addStretch()
        rl.addLayout(row)
        rl.addWidget(label("Pagos, suscripciones, alquiler, servicios o citas. Con «Quitar…» puedes dejar de "
                           "renovar desde una fecha o saltarte algunas.", "Dim", wrap=True))
        self.tabs.addTab(reminders, "🔔 Recordatorios")
        self.refresh()

    def _visibility(self, kind, visible):
        self.db.set(f"calendar_{kind}_visible", int(visible))
        self.bus.dataChanged.emit("calendars")

    def _fill_holidays(self, *_):
        self.holidays.clear()
        for holiday in peru_holidays(self.year.value()):
            d = holiday["occ_start"].date()
            item = QListWidgetItem(f"{d:%d/%m} · {WD_LONG[d.weekday()].capitalize()} — {holiday['title']}")
            item.setData(Qt.ItemDataRole.UserRole, d)
            self.holidays.addItem(item)

    def _open_holiday(self, item):
        self.bus.navigate.emit("calendar", item.data(Qt.ItemDataRole.UserRole))

    def _selection_changed(self):
        item = self.birthday_list.currentItem()
        self.edit_btn.setEnabled(bool(item and item.data(Qt.ItemDataRole.UserRole)))
        if hasattr(self, "reminder_list"):
            selected = bool(self._selected_reminder())
            self.edit_reminder_btn.setEnabled(selected)
            self.remove_reminder_btn.setEnabled(selected)

    def _selected_reminder(self):
        item = self.reminder_list.currentItem()
        eid = item.data(Qt.ItemDataRole.UserRole) if item else None
        return self.db.event(eid) if eid else None

    def new_reminder(self):
        self.tabs.setCurrentIndex(2)
        if edit_reminder(self.db, self.bus, parent=self):
            self.refresh()

    def edit_selected_reminder(self):
        event = self._selected_reminder()
        if event and edit_reminder(self.db, self.bus, event, parent=self):
            self.refresh()

    def remove_selected_reminder(self):
        event = self._selected_reminder()
        if event and remove_reminder(self.db, event, parent=self):
            self.bus.dataChanged.emit("events")
            self.refresh()

    def new_birthday(self):
        self.tabs.setCurrentIndex(1)
        if edit_birthday(self.db, self.bus, parent=self):
            self.refresh()

    def edit_selected(self):
        item = self.birthday_list.currentItem()
        eid = item.data(Qt.ItemDataRole.UserRole) if item else None
        if eid and edit_birthday(self.db, self.bus, self.db.event(eid), self):
            self.refresh()

    def refresh(self, what=None):
        for checkbox, kind in ((self.holidays_visible, "peru_holidays"), (self.birthdays_visible, "birthdays"),
                               (self.reminders_visible, "reminders")):
            checkbox.blockSignals(True)
            checkbox.setChecked(self.db.get(f"calendar_{kind}_visible") != "0")
            checkbox.blockSignals(False)
        self._fill_holidays()
        current = self.birthday_list.currentItem()
        selected = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.birthday_list.clear()
        for birthday in self.db.birthdays():
            d = date.fromisoformat(birthday["start"][:10])
            item = QListWidgetItem(f"🎂 {birthday['title']} · {d.day} de {MONTHS[d.month - 1]}")
            item.setData(Qt.ItemDataRole.UserRole, birthday["id"])
            self.birthday_list.addItem(item)
            if birthday["id"] == selected:
                self.birthday_list.setCurrentItem(item)
        if not self.birthday_list.count():
            item = QListWidgetItem("Añade el primer cumpleaños de tu familia con «＋ Cumpleaños».")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.birthday_list.addItem(item)
        self._fill_reminders()
        self._selection_changed()

    def _fill_reminders(self):
        current = self.reminder_list.currentItem()
        selected = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.reminder_list.clear()
        # Primero las series vigentes, por su próxima fecha; al final las finalizadas.
        today = date.today()
        rows = sorted(self.db.reminders(),
                      key=lambda r: (self.db.series_dates(r["id"], today, 1) or [date.max])[0])
        for reminder in rows:
            item = QListWidgetItem(f"🔔 {reminder['title']}\n     {describe(self.db, reminder)}")
            item.setData(Qt.ItemDataRole.UserRole, reminder["id"])
            self.reminder_list.addItem(item)
            if reminder["id"] == selected:
                self.reminder_list.setCurrentItem(item)
        if not self.reminder_list.count():
            item = QListWidgetItem("Añade tu primer pago o cita con «＋ Recordatorio».")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.reminder_list.addItem(item)
