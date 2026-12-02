"""Panel inicial: avance de proyectos, tiempo trabajado, agenda."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QBoxLayout, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QProgressBar, QScrollArea,
                             QVBoxLayout, QWidget, QSizePolicy)

from .. import theme as T
from ..widgets import BarChart, Card, DonutChart, Dot, StatCard, button, fmt_duration, label
from .calendar import MONTHS, WD_LONG, WD_SHORT, fmt_hm


def clear_layout(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().hide()
            it.widget().deleteLater()
        elif it.layout():
            clear_layout(it.layout())


class ClickFrame(QFrame):
    def __init__(self, cb):
        super().__init__()
        self.cb = cb
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.cb()


class DashboardView(QWidget):
    def __init__(self, db, bus, engine):
        super().__init__()
        self.db, self.bus, self.engine = db, bus, engine
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        root = QVBoxLayout(inner)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(18)

        head = QHBoxLayout()
        self.header_row = head
        hv = QVBoxLayout()
        self.greet = label("", "H1")
        self.date_lbl = label("", "Muted")
        hv.addWidget(self.greet)
        hv.addWidget(self.date_lbl)
        head.addLayout(hv)
        head.addStretch()
        head.addWidget(button("＋ Tarea", None, lambda: self.bus.navigate.emit("tasks", None)))
        head.addWidget(button("＋ Evento", None, lambda: self.bus.navigate.emit("calendar", "new")))
        self.focus_btn = button("▶  Empezar enfoque", "Primary", self._focus)
        head.addWidget(self.focus_btn)
        root.addLayout(head)

        # tarjetas de estadísticas
        stats = QGridLayout()
        self.stats_grid = stats
        stats.setSpacing(14)
        self.c_tasks = StatCard("Tareas completadas hoy")
        self.c_pending = StatCard("Pendientes")
        self.stat_cards = (self.c_tasks, self.c_pending)
        for i, c in enumerate(self.stat_cards):
            stats.addWidget(c, 0, i)
        root.addLayout(stats)

        # fila: gráfico y distribución por proyecto
        row = QHBoxLayout()
        row.setSpacing(14)
        self.chart_card = Card("Tiempo de enfoque · últimos 14 días")
        self.chart = BarChart()
        self.chart.setMinimumHeight(220)
        self.chart_card.lay.addWidget(self.chart)
        self.chart_total = label("", "Dim")
        self.chart_card.head.addWidget(self.chart_total)
        row.addWidget(self.chart_card, 3)

        dist = Card("Enfoque por proyecto · 30 días")
        dl = QHBoxLayout()
        self.donut = DonutChart()
        self.donut.setFixedSize(170, 170)
        dl.addWidget(self.donut)
        self.legend = QVBoxLayout()
        self.legend.setSpacing(6)
        dl.addLayout(self.legend, 1)
        dist.lay.addLayout(dl)
        row.addWidget(dist, 2)
        root.addLayout(row)

        # fila: proyectos + hoy + agenda
        row2 = QHBoxLayout()
        row2.setSpacing(14)
        self.proj_card = Card("Avance de proyectos")
        self.proj_card.head.addWidget(button("Ver todos →", "Ghost", lambda: self.bus.navigate.emit("projects", None)))
        self.proj_list = QVBoxLayout()
        self.proj_list.setSpacing(12)
        self.proj_card.lay.addLayout(self.proj_list)
        self.proj_card.lay.addStretch()
        row2.addWidget(self.proj_card, 3)

        self.today_card = Card("Para hoy")
        self.today_card.head.addWidget(button("Ver tareas →", "Ghost", lambda: self.bus.navigate.emit("tasks", None)))
        self.today_list = QVBoxLayout()
        self.today_list.setSpacing(4)
        self.today_card.lay.addLayout(self.today_list)
        self.today_card.lay.addStretch()
        row2.addWidget(self.today_card, 3)

        self.agenda_card = Card("Agenda · próximos días")
        self.agenda_card.head.addWidget(button("Calendario →", "Ghost", lambda: self.bus.navigate.emit("calendar", None)))
        self.agenda_list = QVBoxLayout()
        self.agenda_list.setSpacing(8)
        self.agenda_card.lay.addLayout(self.agenda_list)
        self.agenda_card.lay.addStretch()
        row2.addWidget(self.agenda_card, 2)
        root.addLayout(row2)
        self.chart_row, self.detail_row = row, row2
        self.special_card = Card("🗓 Calendarios especiales")
        self.special_card.lay.addWidget(label("🇵🇪 Feriados de Perú · 🎂 Cumpleaños familiares · 🔔 Recordatorios", "Muted", wrap=True))
        special_actions = QHBoxLayout()
        special_actions.addWidget(button("Ver calendarios →", "Ghost", lambda: self.bus.navigate.emit("special_calendars", None)))
        special_actions.addWidget(button("＋ Cumpleaños", None, lambda: self.bus.navigate.emit("special_calendars", "birthday")))
        special_actions.addWidget(button("＋ Recordatorio", None, lambda: self.bus.navigate.emit("special_calendars", "reminder")))
        special_actions.addStretch()
        self.special_card.lay.addLayout(special_actions)
        self.special_dates = label("", wrap=True)
        self.special_dates.setTextFormat(Qt.TextFormat.PlainText)
        self.special_dates.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.special_card.lay.addWidget(self.special_dates)
        root.insertWidget(2, self.special_card)
        self._compact = None
        root.addStretch()
        self.refresh()

    def set_compact(self, compact: bool) -> None:
        if self._compact == compact:
            return
        self._compact = compact
        for c in self.stat_cards:
            self.stats_grid.removeWidget(c)
        columns = 2
        for i, c in enumerate(self.stat_cards):
            self.stats_grid.addWidget(c, i // columns, i % columns)
        direction = QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        for row in (self.header_row, self.chart_row, self.detail_row):
            row.setDirection(direction)

    def _focus(self):
        if not self.engine.running:
            if self.engine.mode != "work":
                self.engine.set_mode("work")
            self.engine.start()
        self.bus.navigate.emit("pomodoro", None)

    def refresh(self, what=None):
        db = self.db
        now = datetime.now()
        today = date.today()
        h = now.hour
        self.greet.setText("Buenos días" if 5 <= h < 12 else "Buenas tardes" if h < 20 else "Buenas noches")
        self.date_lbl.setText(f"{WD_LONG[today.weekday()].capitalize()}, {today.day} de {MONTHS[today.month - 1]} de {today.year}")
        self.focus_btn.setText("⏱  Ver pomodoro" if self.engine.running else "▶  Empezar enfoque")

        done_today = db.one("SELECT COUNT(*) c FROM tasks WHERE done=1 AND date(completed_at)=?", (today.isoformat(),))["c"]
        created = db.one("SELECT COUNT(*) c FROM tasks WHERE date(created_at)=?", (today.isoformat(),))["c"]
        self.c_tasks.set(done_today, f"{created} creadas hoy")
        pending = db.one("SELECT COUNT(*) c FROM tasks WHERE done=0")["c"]
        overdue = db.one("SELECT COUNT(*) c FROM tasks WHERE done=0 AND due_date<?", (today.isoformat(),))["c"]
        self.c_pending.set(pending, f"⚠ {overdue} vencidas" if overdue else "nada vencido")
        if overdue:
            self.c_pending.sub.setStyleSheet(f"color: {T.ACCENT};")
        else:
            self.c_pending.sub.setStyleSheet("")
        # gráfico
        data = db.focus_by_day(14)
        self.chart.set_data([(WD_SHORT[d.weekday()][:1] + str(d.day), s / 60,
                              fmt_duration(s, True) if s else "") for d, s in data])
        self.chart_total.setText(f"Total: {fmt_duration(sum(s for _, s in data))}")

        # donut
        rows = db.focus_by_project(30)
        clear_layout(self.legend)
        total = sum(r["s"] for r in rows)
        self.donut.set_data([(r["name"], r["s"], r["color"]) for r in rows], fmt_duration(total, True))
        if not rows:
            self.legend.addWidget(label("Registra pomodoros con una tarea o proyecto para ver la distribución.", "Dim", wrap=True))
        for r in rows[:7]:
            hl = QHBoxLayout()
            hl.addWidget(Dot(r["color"], 10))
            hl.addWidget(label(r["name"]), 1)
            hl.addWidget(label(f"{fmt_duration(r['s'], True)} · {int(r['s'] / total * 100)}%", "Muted"))
            self.legend.addLayout(hl)
        self.legend.addStretch()

        # proyectos
        clear_layout(self.proj_list)
        projs = [p for p in db.projects() if p["parent_id"] is None]
        if not projs:
            self.proj_list.addWidget(label("Crea tu primera carpeta de proyecto para ver su avance aquí.", "Dim", wrap=True))
        stats = [(p, db.project_stats(p["id"])) for p in projs]
        stats.sort(key=lambda x: (x[1]["total"] == 0, -x[1]["pending"]))
        for p, st in stats[:8]:
            f = ClickFrame(lambda pid=p["id"]: self.bus.navigate.emit("projects", pid))
            fl = QVBoxLayout(f)
            fl.setContentsMargins(0, 0, 0, 0)
            fl.setSpacing(4)
            top = QHBoxLayout()
            top.addWidget(Dot(p["color"], 10))
            top.addWidget(label(p["name"], "H3"), 1)
            meta = f"{st['done']}/{st['total']}"
            if st["seconds"]:
                meta += f"  ·  ⏱ {fmt_duration(st['seconds'], True)}"
            if p["deadline"]:
                days = (date.fromisoformat(p["deadline"]) - today).days
                meta += f"  ·  {'⚠ ' if days < 0 else ''}{days} d"
            top.addWidget(label(meta, "Muted"))
            pc = label(f"{int(st['progress'] * 100)}%", "Accent")
            pc.setMinimumWidth(40)
            pc.setAlignment(Qt.AlignmentFlag.AlignRight)
            top.addWidget(pc)
            fl.addLayout(top)
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(int(st["progress"] * 1000))
            bar.setStyleSheet(f"QProgressBar::chunk {{ background: {p['color']}; border-radius: 4px; }}")
            fl.addWidget(bar)
            self.proj_list.addWidget(f)

        # hoy
        clear_layout(self.today_list)
        tasks = db.q("SELECT t.*, p.color pcolor, p.name pname FROM tasks t LEFT JOIN projects p ON p.id=t.project_id "
                     "WHERE t.done=0 AND t.due_date<=? ORDER BY t.due_date, t.due_time, t.priority DESC LIMIT 12",
                     (today.isoformat(),))
        if len(tasks) < 6:
            extra = db.q("SELECT t.*, p.color pcolor, p.name pname FROM tasks t LEFT JOIN projects p ON p.id=t.project_id "
                         "WHERE t.done=0 AND (t.due_date IS NULL OR t.due_date>?) AND t.priority>=2 AND t.parent_id IS NULL "
                         "ORDER BY t.priority DESC, t.due_date LIMIT ?", (today.isoformat(), 6 - len(tasks)))
            tasks += extra
        if not tasks:
            self.today_list.addWidget(label("✓ Nada pendiente para hoy. Disfruta o planifica algo nuevo.", "Dim", wrap=True))
        for t in tasks:
            hl = QHBoxLayout()
            cb = QCheckBox()
            cb.toggled.connect(lambda v, tid=t["id"]: self._done(tid, v))
            hl.addWidget(cb)
            title = label(t["title"])
            title.setCursor(Qt.CursorShape.PointingHandCursor)
            title.mousePressEvent = lambda e, tid=t["id"]: self.bus.navigate.emit("tasks", tid)
            if t["priority"] >= 2:
                title.setStyleSheet(f"font-weight: 700; color: {T.PRIORITY_COLORS[t['priority']]};")
            hl.addWidget(title, 1)
            info = []
            if t["due_date"] and t["due_date"] < today.isoformat():
                info.append("vencida")
            elif t["due_time"]:
                info.append(t["due_time"])
            if t["pname"]:
                info.append(t["pname"])
            il = label("  ·  ".join(info), "Dim")
            if "vencida" in info:
                il.setStyleSheet(f"color: {T.ACCENT};")
            hl.addWidget(il)
            self.today_list.addLayout(hl)

        # agenda
        clear_layout(self.agenda_list)
        occ = [o for o in db.occurrences(today, today + timedelta(days=6))
               if o["calendar_kind"] == "personal" and (o["occ_end"] >= now or o["all_day"])]
        if not occ:
            self.agenda_list.addWidget(label("Sin eventos en los próximos 7 días.", "Dim", wrap=True))
        last_day = None
        for o in occ[:10]:
            d = o["occ_start"].date()
            if d != last_day:
                txt = "Hoy" if d == today else "Mañana" if d == today + timedelta(days=1) else \
                    f"{WD_LONG[d.weekday()].capitalize()} {d.day}"
                self.agenda_list.addWidget(label(txt.upper(), "StatLabel"))
                last_day = d
            f = ClickFrame(lambda: self.bus.navigate.emit("calendar", None))
            hl = QHBoxLayout(f)
            hl.setContentsMargins(0, 0, 0, 0)
            bar = QFrame()
            bar.setFixedSize(3, 32)
            bar.setStyleSheet(f"background: {o['color']}; border-radius: 1px;")
            hl.addWidget(bar)
            v = QVBoxLayout()
            v.setSpacing(0)
            v.addWidget(label(o["title"]))
            v.addWidget(label("Todo el día" if o["all_day"] else f"{fmt_hm(o['occ_start'])} – {fmt_hm(o['occ_end'])}"
                              + (f"  ·  {o['location']}" if o["location"] else ""), "Dim"))
            hl.addLayout(v, 1)
            self.agenda_list.addWidget(f)

        special = db.calendar_occurrences(today, today + timedelta(days=60), special_only=True)
        lines = [f"{event['occ_start']:%d/%m} · {event['title']}"
                 + ("" if event["all_day"] else f" · {fmt_hm(event['occ_start'])}") for event in special[:8]]
        self.special_dates.setText("\n".join(lines) if lines else
                                  "Sin fechas especiales visibles en los próximos 60 días. "
                                  "Añade cumpleaños o recordatorios, o activa sus calendarios.")

    def _done(self, tid, v):
        self.db.set_task_done(tid, v)
        self.bus.dataChanged.emit("tasks")
