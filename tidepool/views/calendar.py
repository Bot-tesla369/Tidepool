"""Calendario: vistas de mes / semana / día con eventos recurrentes."""
from __future__ import annotations

import calendar as pycal
from datetime import date, datetime, time, timedelta

from PyQt6.QtCore import QDate, QDateTime, QPointF, QRectF, Qt, QTime, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDateTimeEdit, QDialog, QDialogButtonBox,
                             QFormLayout, QFrame, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                             QMessageBox, QPlainTextEdit, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
                             QButtonGroup, QTimeEdit, QSplitter)

from .. import theme as T
from ..layout import SidePanelController
from ..widgets import ColorRow, button, label, separator

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre"]
WD_SHORT = ["LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM"]
WD_LONG = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
WEEK_ORDER = (6, 0, 1, 2, 3, 4, 5)  # Índices de date.weekday(), empezando en domingo.
RECURRENCE = [("none", "No se repite"), ("daily", "Cada día"), ("weekdays", "Días laborables (L-V)"),
              ("weekly", "Cada semana"), ("biweekly", "Cada 2 semanas"), ("monthly", "Cada mes"),
              ("yearly", "Cada año")]
REMINDERS = [(-1, "Sin recordatorio"), (0, "A la hora del evento"), (5, "5 minutos antes"),
             (10, "10 minutos antes"), (15, "15 minutos antes"), (30, "30 minutos antes"),
             (60, "1 hora antes"), (120, "2 horas antes"), (1440, "1 día antes")]


def fmt_hm(dt: datetime):
    return dt.strftime("%H:%M")


def week_start(day: date) -> date:
    return day - timedelta(days=(day.weekday() + 1) % 7)


# ------------------------------------------------------------------ diálogo
class EventDialog(QDialog):
    def __init__(self, db, event=None, start: datetime | None = None, all_day=False, parent=None):
        super().__init__(parent)
        self.db = db
        self.event = event
        self.deleted = False
        self.setWindowTitle("Editar evento" if event else "Nuevo evento")
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        self.title = QLineEdit(event["title"] if event else "")
        self.title.setPlaceholderText("Añade un título")
        self.title.setStyleSheet("font-size: 14pt; font-weight: 700; padding: 10px;")
        lay.addWidget(self.title)

        form = QFormLayout()
        form.setSpacing(10)
        if event:
            s = datetime.fromisoformat(event["start"])
            e = datetime.fromisoformat(event["end"])
            all_day = bool(event["all_day"])
        else:
            s = start or datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            e = s + timedelta(hours=1)
        self.all_day = QCheckBox("Todo el día")
        self.all_day.setChecked(all_day)
        self.all_day.toggled.connect(self._ad_toggled)
        self.start = QDateTimeEdit(QDateTime(QDate(s.year, s.month, s.day), QTime(s.hour, s.minute)))
        self.end = QDateTimeEdit(QDateTime(QDate(e.year, e.month, e.day), QTime(e.hour, e.minute)))
        for w in (self.start, self.end):
            w.setCalendarPopup(True)
            w.calendarWidget().setFirstDayOfWeek(Qt.DayOfWeek.Sunday)
            w.setDisplayFormat("ddd dd/MM/yyyy   HH:mm")
        self.start.dateTimeChanged.connect(self._start_changed)
        self._last_start = self.start.dateTime()
        form.addRow("", self.all_day)
        form.addRow("Inicio", self.start)
        form.addRow("Fin", self.end)

        self.rec = QComboBox()
        for k, v in RECURRENCE:
            self.rec.addItem(v, k)
        self.rec.setCurrentIndex(max(0, self.rec.findData(event["recurrence"] if event else "none")))
        self.has_until = QCheckBox("Hasta")
        self.until = QDateEdit()
        self.until.setCalendarPopup(True)
        self.until.calendarWidget().setFirstDayOfWeek(Qt.DayOfWeek.Sunday)
        self.until.setDisplayFormat("dd/MM/yyyy")
        if event and event["recurrence_until"]:
            self.has_until.setChecked(True)
            self.until.setDate(QDate.fromString(event["recurrence_until"], "yyyy-MM-dd"))
        else:
            self.until.setDate(QDate(s.year, s.month, s.day).addMonths(3))
        rl = QHBoxLayout()
        rl.addWidget(self.rec, 1)
        rl.addWidget(self.has_until)
        rl.addWidget(self.until)
        self.rec.currentIndexChanged.connect(self._rec_changed)
        self.has_until.toggled.connect(self._rec_changed)
        form.addRow("Repetir", rl)

        self.rem = QComboBox()
        for k, v in REMINDERS:
            self.rem.addItem(v, k)
        self.rem.setCurrentIndex(max(0, self.rem.findData(event["reminder_minutes"] if event else 10)))
        form.addRow("Recordatorio", self.rem)

        self.project = QComboBox()
        self.project.addItem("— Ninguno —", None)
        for p in db.projects():
            self.project.addItem("📁  " + p["name"], p["id"])
        if event:
            self.project.setCurrentIndex(max(0, self.project.findData(event["project_id"])))
        form.addRow("Proyecto", self.project)
        self.location = QLineEdit(event["location"] if event else "")
        self.location.setPlaceholderText("Ubicación o enlace de videollamada")
        form.addRow("Lugar", self.location)
        self.colors = ColorRow(event["color"] if event else T.ACCENT)
        form.addRow("Color", self.colors)
        self.desc = QPlainTextEdit(event["description"] if event else "")
        self.desc.setPlaceholderText("Descripción")
        self.desc.setFixedHeight(90)
        form.addRow("Notas", self.desc)
        lay.addLayout(form)
        if event and event["recurrence"] != "none":
            lay.addWidget(label("ℹ  Los cambios se aplican a toda la serie.", "Dim"))

        bl = QHBoxLayout()
        if event:
            bl.addWidget(button("Eliminar", "Danger", self._delete))
        bl.addStretch()
        bl.addWidget(button("Cancelar", None, self.reject))
        ok = button("Guardar", "Primary", self._ok)
        ok.setDefault(True)
        bl.addWidget(ok)
        lay.addLayout(bl)
        self._ad_toggled(all_day)
        self._rec_changed()
        self.title.setFocus()

    def _ad_toggled(self, v):
        fmt = "ddd dd/MM/yyyy" if v else "ddd dd/MM/yyyy   HH:mm"
        self.start.setDisplayFormat(fmt)
        self.end.setDisplayFormat(fmt)

    def _rec_changed(self):
        rec = self.rec.currentData() != "none"
        self.has_until.setEnabled(rec)
        self.until.setEnabled(rec and self.has_until.isChecked())

    def _start_changed(self, new):
        # mover el fin conservando la duración
        delta = self._last_start.secsTo(new)
        self.end.setDateTime(self.end.dateTime().addSecs(delta))
        self._last_start = new

    def _ok(self):
        if not self.title.text().strip():
            self.title.setFocus()
            return
        if self.end.dateTime() < self.start.dateTime():
            QMessageBox.warning(self, "Fechas", "El fin no puede ser anterior al inicio.")
            return
        self.accept()

    def _delete(self):
        if QMessageBox.question(self, "Eliminar evento", f"¿Eliminar «{self.event['title']}»"
                                + (" y todas sus repeticiones" if self.event["recurrence"] != "none" else "") + "?") \
                == QMessageBox.StandardButton.Yes:
            self.db.delete_event(self.event["id"])
            self.deleted = True
            self.accept()

    def values(self):
        ad = self.all_day.isChecked()
        s = self.start.dateTime().toPyDateTime()
        e = self.end.dateTime().toPyDateTime()
        if ad:
            s = datetime.combine(s.date(), time(0, 0))
            e = datetime.combine(e.date(), time(23, 59))
        return dict(title=self.title.text().strip(), start=s.strftime("%Y-%m-%dT%H:%M"),
                    end=e.strftime("%Y-%m-%dT%H:%M"), all_day=1 if ad else 0,
                    recurrence=self.rec.currentData(),
                    recurrence_until=self.until.date().toString("yyyy-MM-dd")
                    if (self.rec.currentData() != "none" and self.has_until.isChecked()) else None,
                    reminder_minutes=self.rem.currentData(), project_id=self.project.currentData(),
                    location=self.location.text().strip(), color=self.colors.color,
                    description=self.desc.toPlainText().strip())


# ------------------------------------------------------------------ vista mes
class MonthGrid(QWidget):
    daySelected = pyqtSignal(object)        # date
    dayDoubleClicked = pyqtSignal(object)   # date
    eventClicked = pyqtSignal(int, object)  # id, fecha de esa repetición

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.year, self.month = date.today().year, date.today().month
        self.selected = date.today()
        self.setMouseTracking(True)
        self._hits = []  # (QRectF, kind, (id, fecha))
        self._cells = []  # (QRectF, date)
        self.occ = []
        self.hover = None
        self.setMinimumHeight(420)

    def set_month(self, y, m):
        self.year, self.month = y, m
        self.reload()

    def days(self):
        first = date(self.year, self.month, 1)
        start = week_start(first)
        return [start + timedelta(days=i) for i in range(42)]

    def reload(self):
        ds = self.days()
        self.occ = self.db.calendar_occurrences(ds[0], ds[-1])
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        head = 28
        cw, ch = w / 7, (h - head) / 6
        self._hits, self._cells = [], []
        f = QFont("Noto Sans")
        f.setPixelSize(11)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(f)
        for i, weekday in enumerate(WEEK_ORDER):
            p.setPen(QColor(T.ACCENT if weekday >= 5 else T.MUTED))
            p.drawText(QRectF(i * cw, 0, cw, head), Qt.AlignmentFlag.AlignCenter, WD_SHORT[weekday])
        today = date.today()
        by_day: dict[date, list] = {}
        for o in self.occ:
            d = o["occ_start"].date()
            end_d = o["occ_end"].date()
            while d <= end_d:
                by_day.setdefault(d, []).append(("event", o))
                d += timedelta(days=1)
        small = QFont("Noto Sans")
        small.setPixelSize(11)
        num = QFont("Noto Sans")
        num.setPixelSize(13)
        num.setBold(True)
        for i, d in enumerate(self.days()):
            r = QRectF((i % 7) * cw, head + (i // 7) * ch, cw, ch).adjusted(2, 2, -2, -2)
            self._cells.append((r, d))
            in_month = d.month == self.month
            path = QPainterPath()
            path.addRoundedRect(r, 8, 8)
            bg = QColor(T.SURFACE if in_month else T.BG)
            if d == self.selected:
                bg = QColor("#14000a")
            elif self.hover == d:
                bg = QColor(T.SURFACE2)
            p.fillPath(path, bg)
            p.setPen(QPen(QColor(T.ACCENT if d == self.selected else T.BORDER), 1))
            p.drawPath(path)
            # número
            p.setFont(num)
            nr = QRectF(r.left() + 6, r.top() + 5, 26, 22)
            if d == today:
                circ = QPainterPath()
                circ.addEllipse(QRectF(nr.left() - 1, nr.top(), 24, 22))
                p.fillPath(circ, QColor(T.ACCENT))
                p.setPen(QColor("white"))
            else:
                p.setPen(QColor(T.TEXT if in_month else T.DIM))
            p.drawText(QRectF(nr.left() - 1, nr.top(), 24, 22), Qt.AlignmentFlag.AlignCenter, str(d.day))
            # chips
            p.setFont(small)
            items = by_day.get(d, [])
            y = r.top() + 30
            line_h = 18
            max_lines = max(0, int((r.bottom() - y - 2) // (line_h + 2)))
            shown = items if len(items) <= max_lines else items[:max(0, max_lines - 1)]
            for kind, obj in shown:
                cr = QRectF(r.left() + 4, y, r.width() - 8, line_h)
                if kind == "event":
                    col = QColor(obj["color"] or T.ACCENT)
                    bgc = QColor(col)
                    bgc.setAlpha(60 if not obj["all_day"] else 150)
                    cp = QPainterPath()
                    cp.addRoundedRect(cr, 4, 4)
                    p.fillPath(cp, bgc)
                    p.fillRect(QRectF(cr.left(), cr.top(), 3, cr.height()), col)
                    txt = obj["title"] if obj["all_day"] else f"{fmt_hm(obj['occ_start'])} {obj['title']}"
                    p.setPen(QColor(T.TEXT))
                    self._hits.append((cr, "event", (obj["id"], obj["occ_start"].date())))
                el = p.fontMetrics().elidedText(txt, Qt.TextElideMode.ElideRight, int(cr.width() - 10))
                p.drawText(cr.adjusted(7, 0, -3, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, el)
                y += line_h + 2
            if len(items) > len(shown):
                p.setPen(QColor(T.ACCENT))
                p.drawText(QRectF(r.left() + 8, y, r.width() - 10, line_h), Qt.AlignmentFlag.AlignVCenter,
                           f"+{len(items) - len(shown)} más")

    def _day_at(self, pos):
        for r, d in self._cells:
            if r.contains(QPointF(pos)):
                return d
        return None

    def mouseMoveEvent(self, e):
        d = self._day_at(e.position())
        if d != self.hover:
            self.hover = d
            self.update()
        on_chip = any(r.contains(e.position()) for r, _, _ in self._hits)
        self.setCursor(Qt.CursorShape.PointingHandCursor if on_chip else Qt.CursorShape.ArrowCursor)

    def leaveEvent(self, e):
        self.hover = None
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        for r, kind, i in self._hits:
            if r.contains(e.position()):
                self.eventClicked.emit(*i)
                return
        d = self._day_at(e.position())
        if d:
            self.selected = d
            self.update()
            self.daySelected.emit(d)

    def mouseDoubleClickEvent(self, e):
        if any(r.contains(e.position()) for r, _, _ in self._hits):
            return
        d = self._day_at(e.position())
        if d:
            self.dayDoubleClicked.emit(d)


# ------------------------------------------------------------------ vista semana / día
class TimeGrid(QWidget):
    slotDoubleClicked = pyqtSignal(object, bool)  # datetime, all_day
    eventClicked = pyqtSignal(int, object)  # id, fecha de esa repetición
    daySelected = pyqtSignal(object)

    HOUR_H = 52
    GUTTER = 70
    HEAD = 50

    def __init__(self, db, ndays=7):
        super().__init__()
        self.db = db
        self.ndays = ndays
        self.start = week_start(date.today()) if ndays == 7 else date.today()
        self.occ = []
        self._hits = []
        self._allday_hits = []
        self.sticky = 0
        self.allday_h = 26
        self.setMouseTracking(True)
        self._now_timer = QTimer(self, interval=60_000, timeout=self.update)
        self._now_timer.start()

    def set_start(self, d):
        self.start = d
        self.reload()

    def days(self):
        return [self.start + timedelta(days=i) for i in range(self.ndays)]

    def reload(self):
        ds = self.days()
        self.occ = self.db.calendar_occurrences(ds[0], ds[-1])
        n_all = 0
        for d in ds:
            c = sum(1 for o in self.occ if (o["all_day"] or o["occ_start"].date() != o["occ_end"].date())
                    and o["occ_start"].date() <= d <= o["occ_end"].date())
            n_all = max(n_all, c)
        self.allday_h = max(26, n_all * 20 + 6)
        self.setMinimumHeight(self.top() + 24 * self.HOUR_H + 10)
        self.update()

    def top(self):
        return self.HEAD + self.allday_h + 6

    def col_w(self):
        return (self.width() - self.GUTTER) / self.ndays

    def set_sticky(self, v):
        self.sticky = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._hits = []
        self._allday_hits = []
        cw = self.col_w()
        top = self.top()
        oy = self.sticky
        today = date.today()
        small = QFont("Noto Sans")
        small.setPixelSize(11)
        # ---- rejilla de horas ----
        for hr in range(25):
            y = top + hr * self.HOUR_H
            p.setPen(QPen(QColor(T.BORDER), 1))
            p.drawLine(QPointF(self.GUTTER, y), QPointF(self.width(), y))
            p.setPen(QPen(QColor("#0d0d0d"), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(self.GUTTER, y + self.HOUR_H / 2), QPointF(self.width(), y + self.HOUR_H / 2))
            if 0 < hr < 24:
                p.setFont(small)
                p.setPen(QColor(T.DIM))
                p.drawText(QRectF(0, y - 8, self.GUTTER - 8, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{hr:02d}:00")
        for i in range(self.ndays + 1):
            x = self.GUTTER + i * cw
            p.setPen(QPen(QColor(T.BORDER), 1))
            p.drawLine(QPointF(x, top), QPointF(x, top + 24 * self.HOUR_H))
        # ---- eventos con hora ----
        for i, d in enumerate(self.days()):
            x = self.GUTTER + i * cw
            items = [o for o in self.occ if not o["all_day"] and o["occ_start"].date() == d == o["occ_end"].date()]
            items.sort(key=lambda o: o["occ_start"])
            cols_end: list[datetime] = []
            placed = []
            for o in items:
                col = next((ci for ci, ce in enumerate(cols_end) if ce <= o["occ_start"]), None)
                if col is None:
                    cols_end.append(o["occ_end"])
                    col = len(cols_end) - 1
                else:
                    cols_end[col] = o["occ_end"]
                placed.append((o, col))
            ncols = max(1, len(cols_end))
            for o, col in placed:
                s, e = o["occ_start"], o["occ_end"]
                y1 = top + (s.hour + s.minute / 60) * self.HOUR_H
                y2 = top + (e.hour + e.minute / 60) * self.HOUR_H
                sub = (cw - 6) / ncols
                r = QRectF(x + 3 + col * sub, y1 + 1, sub - 2, max(20, y2 - y1 - 2))
                colr = QColor(o["color"] or T.ACCENT)
                bg = QColor(colr)
                bg.setAlpha(70)
                path = QPainterPath()
                path.addRoundedRect(r, 6, 6)
                p.fillPath(path, bg)
                p.fillRect(QRectF(r.left(), r.top() + 2, 3, r.height() - 4), colr)
                bf = QFont("Noto Sans")
                bf.setPixelSize(11)
                bf.setBold(True)
                p.setFont(bf)
                p.setPen(QColor(T.TEXT))
                tr = r.adjusted(8, 2, -4, -2)
                el = p.fontMetrics().elidedText(o["title"], Qt.TextElideMode.ElideRight, int(tr.width()))
                p.drawText(QRectF(tr.left(), tr.top(), tr.width(), 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, el)
                if r.height() > 32:
                    p.setFont(small)
                    p.setPen(QColor(T.MUTED))
                    sub_t = f"{fmt_hm(s)} – {fmt_hm(e)}" + (f"  ·  {o['location']}" if o["location"] else "")
                    el = p.fontMetrics().elidedText(sub_t, Qt.TextElideMode.ElideRight, int(tr.width()))
                    p.drawText(QRectF(tr.left(), tr.top() + 15, tr.width(), 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, el)
                self._hits.append((r, "event", (o["id"], o["occ_start"].date())))
        # ---- línea de ahora ----
        if self.days()[0] <= today <= self.days()[-1]:
            i = (today - self.days()[0]).days
            now = datetime.now()
            y = top + (now.hour + now.minute / 60) * self.HOUR_H
            x = self.GUTTER + i * cw
            p.setPen(QPen(QColor(T.ACCENT), 2))
            p.drawLine(QPointF(x, y), QPointF(x + cw, y))
            p.setBrush(QColor(T.ACCENT))
            p.drawEllipse(QPointF(x, y), 5, 5)
        # ---- cabecera fija (se pinta encima, desplazada con el scroll) ----
        p.fillRect(QRectF(0, oy, self.width(), top), QColor(T.BG))
        for i, d in enumerate(self.days()):
            x = self.GUTTER + i * cw
            f = QFont("Noto Sans")
            f.setPixelSize(10)
            f.setBold(True)
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
            p.setFont(f)
            p.setPen(QColor(T.ACCENT if d == today else T.MUTED))
            p.drawText(QRectF(x, oy + 2, cw, 16), Qt.AlignmentFlag.AlignCenter, WD_SHORT[d.weekday()])
            f2 = QFont("Noto Sans")
            f2.setPixelSize(18)
            f2.setBold(True)
            p.setFont(f2)
            nr = QRectF(x + cw / 2 - 16, oy + 18, 32, 28)
            if d == today:
                c = QPainterPath()
                c.addEllipse(nr.adjusted(1, -1, -1, 1))
                p.fillPath(c, QColor(T.ACCENT))
                p.setPen(QColor("white"))
            else:
                p.setPen(QColor(T.TEXT))
            p.drawText(nr, Qt.AlignmentFlag.AlignCenter, str(d.day))
        p.setPen(QPen(QColor(T.BORDER), 1))
        p.drawLine(QPointF(0, oy + self.HEAD), QPointF(self.width(), oy + self.HEAD))
        p.setFont(small)
        p.setPen(QColor(T.DIM))
        p.drawText(QRectF(0, oy + self.HEAD, self.GUTTER - 6, self.allday_h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "todo el día")
        for i, d in enumerate(self.days()):
            x = self.GUTTER + i * cw
            y = oy + self.HEAD + 3
            for o in self.occ:
                if (o["all_day"] or o["occ_start"].date() != o["occ_end"].date()) and o["occ_start"].date() <= d <= o["occ_end"].date():
                    r = QRectF(x + 2, y, cw - 4, 18)
                    self._chip(p, r, o["title"], o["color"], solid=True)
                    self._allday_hits.append((r, "event", (o["id"], o["occ_start"].date())))
                    y += 20
        for i in range(self.ndays + 1):
            x = self.GUTTER + i * cw
            p.setPen(QPen(QColor(T.BORDER), 1))
            p.drawLine(QPointF(x, oy + self.HEAD), QPointF(x, oy + top))
        p.setPen(QPen(QColor(T.BORDER2), 1))
        p.drawLine(QPointF(0, oy + top - 1), QPointF(self.width(), oy + top - 1))

    def _hit(self, pos: QPointF):
        if pos.y() < self.sticky + self.top():
            for r, kind, i in self._allday_hits:
                if r.contains(pos):
                    return kind, i
            return None
        for r, kind, i in reversed(self._hits):
            if r.contains(pos):
                return kind, i
        return None

    def _chip(self, p, r, text, color, solid):
        col = QColor(color)
        bg = QColor(col)
        bg.setAlpha(150 if solid else 35)
        path = QPainterPath()
        path.addRoundedRect(r, 4, 4)
        p.fillPath(path, bg)
        if not solid:
            p.setPen(QPen(col, 1))
            p.drawPath(path)
        f = QFont("Noto Sans")
        f.setPixelSize(11)
        p.setFont(f)
        p.setPen(QColor(T.TEXT))
        el = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(r.width() - 10))
        p.drawText(r.adjusted(6, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, el)

    def _slot_at(self, pos: QPointF):
        cw = self.col_w()
        if pos.x() < self.GUTTER:
            return None, False
        i = int((pos.x() - self.GUTTER) // cw)
        if not 0 <= i < self.ndays:
            return None, False
        d = self.days()[i]
        rel = pos.y() - self.sticky
        if rel < self.HEAD:
            return datetime.combine(d, time(9, 0)), None
        if rel < self.top():
            return datetime.combine(d, time(0, 0)), True
        mins = (pos.y() - self.top()) / self.HOUR_H * 60
        mins = int(mins // 30 * 30)
        mins = max(0, min(23 * 60 + 30, mins))
        return datetime.combine(d, time(mins // 60, mins % 60)), False

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        h = self._hit(e.position())
        if h:
            self.eventClicked.emit(*h[1])
            return
        dt, ad = self._slot_at(e.position())
        if dt:
            self.daySelected.emit(dt.date())

    def mouseDoubleClickEvent(self, e):
        if self._hit(e.position()):
            return
        dt, ad = self._slot_at(e.position())
        if dt and ad is not None:
            self.slotDoubleClicked.emit(dt, ad)

    def mouseMoveEvent(self, e):
        on = self._hit(e.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor)


# ------------------------------------------------------------------ vista principal
class CalendarView(QWidget):
    def __init__(self, db, bus):
        super().__init__()
        self.db, self.bus = db, bus
        self.view = "month"
        self.anchor = date.today()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        self.h1 = label("", "H1")
        self.h1.setWordWrap(True)
        head.addWidget(self.h1, 1)
        head.addSpacing(10)
        head.addWidget(button("‹", "Round", lambda: self.shift(-1), "Anterior"))
        head.addWidget(button("Hoy", None, self.go_today))
        head.addWidget(button("›", "Round", lambda: self.shift(1), "Siguiente"))
        root.addLayout(head)
        controls = QHBoxLayout()
        self.group = QButtonGroup(self)
        for key, txt in (("month", "Mes"), ("week", "Semana"), ("day", "Día")):
            b = button(txt, "Chip")
            b.setCheckable(True)
            b.setChecked(key == "month")
            b.clicked.connect(lambda _, k=key: self.set_view(k))
            self.group.addButton(b)
            controls.addWidget(b)
        controls.addStretch()
        root.addLayout(controls)
        special = QHBoxLayout()
        self.special_btn = button("🗓 Especiales", "Chip", lambda: self.bus.navigate.emit("special_calendars", None))
        special.addWidget(self.special_btn)
        self.special_toggles = {}
        for kind, title in (("peru_holidays", "🇵🇪 Feriados"), ("birthdays", "🎂 Cumpleaños"),
                            ("reminders", "🔔 Recordatorios")):
            checkbox = QCheckBox(title)
            checkbox.toggled.connect(lambda v, k=kind: self._special_visibility(k, v))
            self.special_toggles[kind] = checkbox
            special.addWidget(checkbox)
        special.addStretch()
        root.addLayout(special)
        actions = QHBoxLayout()
        self.agenda_btn = button("Panel derecho ⇄", "Chip", lambda: self.side_panel.toggle(),
                                  "Mostrar u ocultar el panel derecho con el día y los próximos eventos")
        actions.addWidget(self.agenda_btn)
        actions.addStretch()
        actions.addWidget(button("＋  Nuevo evento", "Primary", lambda: self.new_event()))
        root.addLayout(actions)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.stack = QStackedWidget()
        self.month = MonthGrid(db)
        self.month.daySelected.connect(self._select_day)
        self.month.dayDoubleClicked.connect(lambda d: self.new_event(datetime.combine(d, time(9, 0))))
        self.month.eventClicked.connect(self.edit_event)
        self.stack.addWidget(self.month)
        self.week = TimeGrid(db, 7)
        self.day = TimeGrid(db, 1)
        self.scrolls = []
        for g in (self.week, self.day):
            g.slotDoubleClicked.connect(lambda dt, ad: self.new_event(dt, ad))
            g.eventClicked.connect(self.edit_event)
            g.daySelected.connect(self._select_day)
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setWidget(g)
            sc.verticalScrollBar().valueChanged.connect(g.set_sticky)
            self.scrolls.append(sc)
            self.stack.addWidget(sc)
        self.splitter.addWidget(self.stack)

        # panel lateral: agenda del día
        self.agenda_panel = side = QFrame()
        side.setObjectName("Card")
        side.setMinimumWidth(200)
        side.setMaximumWidth(600)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 16, 16, 16)
        self.compact_agenda_btn = button("Compactar panel ›", "Chip", lambda: self.side_panel.toggle(),
                                         "Plegar todo este panel y ampliar el calendario")
        sl.addWidget(self.compact_agenda_btn)
        self.side_title = label("", "H2")
        self.side_title.setWordWrap(True)
        self.side_sub = label("", "Muted")
        sl.addWidget(self.side_title)
        sl.addWidget(self.side_sub)
        sl.addWidget(separator())
        self.agenda = QListWidget()
        self.agenda.itemClicked.connect(self._agenda_clicked)
        sl.addWidget(self.agenda, 1)
        sl.addWidget(button("＋  Evento este día", None,
                            lambda: self.new_event(datetime.combine(self.anchor, time(9, 0)))))
        self.add_reminder_btn = button("🔔  Recordatorio", None, self.new_reminder,
                                       "Pago, suscripción o cita en este día, con repetición")
        sl.addWidget(self.add_reminder_btn)
        sl.addWidget(separator())
        sl.addWidget(label("Próximos 7 días", "H3"))
        self.upcoming = QListWidget()
        self.upcoming.setMaximumHeight(220)
        self.upcoming.itemClicked.connect(self._agenda_clicked)
        sl.addWidget(self.upcoming)
        self.splitter.addWidget(side)
        self.side_panel = SidePanelController(self.splitter, self.agenda_btn, db, "calendar_agenda", 260)
        root.addWidget(self.splitter, 1)
        self.refresh()
        QTimer.singleShot(50, self._scroll_to_now)

    # ---------- navegación ----------
    def set_view(self, v):
        self.view = v
        self.stack.setCurrentIndex({"month": 0, "week": 1, "day": 2}[v])
        for b in self.group.buttons():
            b.setChecked(b.text() == {"month": "Mes", "week": "Semana", "day": "Día"}[v])
        self.refresh()
        if v != "month":
            QTimer.singleShot(30, self._scroll_to_now)

    def _scroll_to_now(self):
        for sc in self.scrolls:
            sc.verticalScrollBar().setValue(int(max(0, (datetime.now().hour - 2) * TimeGrid.HOUR_H)))

    def shift(self, n):
        a = self.anchor
        if self.view == "month":
            m = a.month - 1 + n
            y = a.year + m // 12
            m = m % 12 + 1
            self.anchor = date(y, m, min(a.day, pycal.monthrange(y, m)[1]))
        elif self.view == "week":
            self.anchor = a + timedelta(weeks=n)
        else:
            self.anchor = a + timedelta(days=n)
        self.month.selected = self.anchor
        self.refresh()

    def go_today(self):
        self.anchor = date.today()
        self.month.selected = self.anchor
        self.refresh()
        self._scroll_to_now()

    def _select_day(self, d):
        self.anchor = d
        self.month.selected = d
        self._update_side()
        if self.view == "day":
            self.refresh()

    def refresh(self, what=None):
        for kind, checkbox in self.special_toggles.items():
            checkbox.blockSignals(True)
            checkbox.setChecked(self.db.get(f"calendar_{kind}_visible") != "0")
            checkbox.blockSignals(False)
        a = self.anchor
        if self.view == "month":
            self.h1.setText(f"{MONTHS[a.month - 1].capitalize()} {a.year}")
            self.month.set_month(a.year, a.month)
        elif self.view == "week":
            start = week_start(a)
            end = start + timedelta(days=6)
            if start.month == end.month:
                self.h1.setText(f"{start.day} – {end.day} {MONTHS[end.month - 1]} {end.year}")
            else:
                self.h1.setText(f"{start.day} {MONTHS[start.month - 1][:3]} – {end.day} {MONTHS[end.month - 1][:3]} {end.year}")
            self.week.set_start(start)
        else:
            self.h1.setText(f"{WD_LONG[a.weekday()].capitalize()}, {a.day} de {MONTHS[a.month - 1]}")
            self.day.set_start(a)
        self._update_side()

    def _update_side(self):
        a = self.anchor
        self.side_title.setText(f"{WD_LONG[a.weekday()].capitalize()} {a.day}")
        self.side_sub.setText(f"{MONTHS[a.month - 1]} {a.year}" + ("  ·  hoy" if a == date.today() else ""))
        self._fill_list(self.agenda, a, a, show_date=False)
        self._fill_list(self.upcoming, date.today(), date.today() + timedelta(days=7), show_date=True)

    def _fill_list(self, lw, d1, d2, show_date):
        lw.clear()
        occ = self.db.calendar_occurrences(d1, d2)
        rows = []
        for o in occ:
            when = "Todo el día" if o["all_day"] else f"{fmt_hm(o['occ_start'])} – {fmt_hm(o['occ_end'])}"
            if o["calendar_kind"] == "reminders" and not o["all_day"]:
                when = fmt_hm(o["occ_start"])
            if show_date:
                when = f"{WD_SHORT[o['occ_start'].weekday()].capitalize()} {o['occ_start'].day} · " + when
            rows.append((o["occ_start"], f"●  {o['title']}\n     {when}", o["color"], ("event", o["id"], o["occ_start"].date())))
        rows.sort(key=lambda r: r[0])
        if not rows:
            it = QListWidgetItem("Sin eventos" if not show_date else "Nada programado")
            it.setForeground(QColor(T.DIM))
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            lw.addItem(it)
        for _, txt, col, data in rows[:40]:
            it = QListWidgetItem(txt)
            it.setForeground(QColor(col))
            it.setData(Qt.ItemDataRole.UserRole, data)
            lw.addItem(it)

    def _agenda_clicked(self, it):
        data = it.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        _, i, day = data
        self.edit_event(i, day)

    def _special_visibility(self, kind, visible):
        self.db.set(f"calendar_{kind}_visible", int(visible))
        self.bus.dataChanged.emit("calendars")
        self.refresh()

    # ---------- CRUD ----------
    def new_event(self, start: datetime | None = None, all_day=False):
        if start is None:
            base = datetime.combine(self.anchor, datetime.now().time()).replace(minute=0, second=0, microsecond=0)
            start = base + timedelta(hours=1)
        dlg = EventDialog(self.db, None, start, all_day, self)
        if dlg.exec():
            self.db.add_event(**dlg.values())
            self.bus.dataChanged.emit("events")
            self.refresh()

    def new_reminder(self):
        from .reminders import edit_reminder
        if edit_reminder(self.db, self.bus, day=self.anchor, parent=self):
            self.refresh()

    def edit_event(self, eid, day: date | None = None):
        if eid < 0:
            from ..special_calendars import HOLIDAY_SOURCE, peru_holidays
            d = date.fromordinal(-eid)
            holiday = next((h for h in peru_holidays(d.year) if h["id"] == eid), None)
            if holiday:
                QMessageBox.information(self, "Feriado de Perú", f"{holiday['title']}\n{d:%d/%m/%Y}\n\n"
                                        f"Feriado nacional de consulta.\nFuente: {HOLIDAY_SOURCE}")
            return
        ev = self.db.event(eid)
        if not ev:
            return
        if ev["calendar_kind"] == "birthdays":
            from .special_calendars import edit_birthday
            if edit_birthday(self.db, self.bus, ev, self):
                self.refresh()
            return
        if ev["calendar_kind"] == "reminders":
            from .reminders import edit_reminder
            if edit_reminder(self.db, self.bus, ev, day, self):
                self.refresh()
            return
        dlg = EventDialog(self.db, ev, parent=self)
        if dlg.exec():
            if not dlg.deleted:
                self.db.update_event(eid, **dlg.values())
            self.bus.dataChanged.emit("events")
            self.refresh()

