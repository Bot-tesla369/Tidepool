"""Tareas y subtareas."""
from __future__ import annotations

import re
from datetime import date, timedelta

from PyQt6.QtCore import QDate, QTime, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QBrush
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QFormLayout, QFrame, QHBoxLayout,
                             QHeaderView, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                             QPlainTextEdit, QScrollArea, QSplitter, QTimeEdit, QTreeWidget,
                             QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import theme as T
from ..layout import SidePanelController
from ..widgets import EmptyState, button, label, separator

ID = Qt.ItemDataRole.UserRole

DAY_NAMES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def human_date(iso: str | None) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    today = date.today()
    diff = (d - today).days
    if diff == 0:
        return "Hoy"
    if diff == 1:
        return "Mañana"
    if diff == -1:
        return "Ayer"
    if 1 < diff < 7:
        return DAY_NAMES[d.weekday()].capitalize()
    return d.strftime("%d/%m/%Y" if d.year != today.year else "%d %b")


def parse_quick(text: str, projects: list[dict]):
    """Interpreta atajos en el texto rápido:
    hoy / mañana / lunes..domingo  -> fecha
    !1 !2 !3 / !alta / !urgente / !baja -> prioridad
    #proyecto -> proyecto (coincidencia por prefijo)
    """
    due, prio, pid = None, None, None
    words = []
    today = date.today()
    for w in text.split():
        lw = w.lower()
        if lw in ("hoy",):
            due = today
        elif lw in ("mañana", "manana"):
            due = today + timedelta(days=1)
        elif lw in DAY_NAMES or lw in ("miercoles", "sabado"):
            idx = {"miercoles": 2, "sabado": 5}.get(lw, DAY_NAMES.index(lw) if lw in DAY_NAMES else 0)
            delta = (idx - today.weekday()) % 7 or 7
            due = today + timedelta(days=delta)
        elif re.fullmatch(r"!([0-3])", lw):
            prio = int(lw[1])
        elif lw in ("!baja",):
            prio = 0
        elif lw in ("!alta",):
            prio = 2
        elif lw in ("!urgente", "!!"):
            prio = 3
        elif lw.startswith("#") and len(lw) > 1:
            key = lw[1:].replace("_", " ")
            match = next((p for p in projects if p["name"].lower().startswith(key)), None)
            if match:
                pid = match["id"]
            else:
                words.append(w)
        else:
            words.append(w)
    return " ".join(words).strip(), due, prio, pid


class TaskTree(QTreeWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setColumnCount(4)
        self.setHeaderLabels(["Tarea", "Proyecto", "Fecha", "Prioridad"])
        self.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c, w in ((1, 140), (2, 90), (3, 80)):
            self.header().setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
            self.setColumnWidth(c, w)
        self.header().setStretchLastSection(False)
        self.setRootIsDecorated(True)
        self.setIndentation(22)
        self.setUniformRowHeights(False)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setAnimated(True)


class TaskDetail(QFrame):
    """Panel lateral para editar una tarea."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.db = panel.db
        self.tid = None
        self._loading = False
        self.setObjectName("Card")
        self.setMinimumWidth(220)
        self.setMaximumWidth(600)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        top = QHBoxLayout()
        self.done = QCheckBox()
        self.done.toggled.connect(self._toggle_done)
        self.title = QLineEdit()
        self.title.setStyleSheet("font-size: 13pt; font-weight: 700; border: none; background: transparent;")
        self.title.editingFinished.connect(self.save)
        top.addWidget(self.done)
        top.addWidget(self.title, 1)
        lay.addLayout(top)

        self.form = grid = QFormLayout()
        grid.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        grid.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.project = QComboBox()
        self.project.currentIndexChanged.connect(self.save)
        self.priority = QComboBox()
        for k, v in T.PRIORITY_NAMES.items():
            self.priority.addItem(v, k)
        self.priority.currentIndexChanged.connect(self.save)
        self.has_due = QCheckBox("Fecha límite")
        self.due = QDateEdit()
        self.due.setCalendarPopup(True)
        self.due.setDisplayFormat("dd/MM/yyyy")
        self.has_time = QCheckBox("Hora")
        self.time = QTimeEdit()
        self.time.setDisplayFormat("HH:mm")
        self.has_due.toggled.connect(self._due_toggled)
        self.has_time.toggled.connect(self._due_toggled)
        self.due.dateChanged.connect(self.save)
        self.time.timeChanged.connect(self.save)
        grid.addRow(label("Proyecto", "Muted"), self.project)
        grid.addRow(label("Prioridad", "Muted"), self.priority)
        grid.addRow(self.has_due, self.due)
        grid.addRow(self.has_time, self.time)
        self.recurrence = QComboBox()
        for name, key in (("Sin repetición", "none"), ("Cada día", "daily"), ("Lunes a viernes", "weekdays"),
                          ("Cada semana", "weekly"), ("Cada dos semanas", "biweekly"),
                          ("Cada mes", "monthly"), ("Cada año", "yearly")):
            self.recurrence.addItem(name, key)
        self.recurrence.currentIndexChanged.connect(self.save)
        self.has_until = QCheckBox("Repetir hasta")
        self.until = QDateEdit(QDate.currentDate().addMonths(1))
        self.until.setDisplayFormat("dd/MM/yyyy")
        self.until.setCalendarPopup(True)
        self.has_until.toggled.connect(self._due_toggled)
        self.until.dateChanged.connect(self.save)
        grid.addRow(label("Repetición", "Muted"), self.recurrence)
        grid.addRow(self.has_until, self.until)
        for combo in (self.project, self.priority, self.recurrence):
            combo.setMinimumContentsLength(6)
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        lay.addLayout(grid)
        lay.addWidget(label("La fecha es un vencimiento; esta tarea no aparece en el calendario. "
                            "Al completar una tarea repetida se crea solo la siguiente, con sus subtareas.", "Dim", wrap=True))
        self.save_btn = button("Guardar tarea", "Primary", self._save_clicked)
        lay.addWidget(self.save_btn)
        self.save_status = label("Los cambios también se guardan automáticamente.", "Dim", wrap=True)
        lay.addWidget(self.save_status)

        lay.addWidget(label("Notas", "Muted"))
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Escribe detalles, enlaces, ideas…")
        self.notes.setMinimumHeight(110)
        self._notes_timer = QTimer(self, singleShot=True, interval=700)
        self._notes_timer.timeout.connect(self.save)
        self.notes.textChanged.connect(lambda: None if self._loading else self._notes_timer.start())
        lay.addWidget(self.notes)

        lay.addWidget(separator())
        sh = QHBoxLayout()
        sh.addWidget(label("Subtareas", "H3"))
        self.sub_count = label("", "Dim")
        sh.addStretch()
        sh.addWidget(self.sub_count)
        lay.addLayout(sh)
        self.subs = QListWidget()
        self.subs.setMinimumHeight(80)
        self.subs.itemChanged.connect(self._sub_changed)
        self.subs.itemDoubleClicked.connect(lambda it: self.panel.select_task(it.data(ID)))
        self.subs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.subs.customContextMenuRequested.connect(self._sub_menu)
        lay.addWidget(self.subs)
        self.sub_add = QLineEdit()
        self.sub_add.setPlaceholderText("+ Añadir subtarea y Enter")
        self.sub_add.returnPressed.connect(self._add_sub)
        lay.addWidget(self.sub_add)

        lay.addWidget(separator())
        self.meta = label("", "Dim", wrap=True)
        lay.addWidget(self.meta)
        btns = QVBoxLayout()
        self.pomo_btn = button("▶  Pomodoro", "Primary", self._pomodoro, "Iniciar un pomodoro con esta tarea")
        self.del_btn = button("Eliminar", "Danger", self._delete)
        btns.addWidget(self.pomo_btn)
        btns.addWidget(self.del_btn)
        lay.addLayout(btns)
        lay.addStretch()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # En el panel estrecho, cada campo ocupa una fila completa bajo su etiqueta.
        policy = (QFormLayout.RowWrapPolicy.WrapAllRows if self.width() < 320
                  else QFormLayout.RowWrapPolicy.WrapLongRows)
        self.form.setRowWrapPolicy(policy)

    def fill_projects(self):
        self._loading = True
        self.project.clear()
        self.project.addItem("📥  Bandeja de entrada", None)
        for p in self.db.projects():
            self.project.addItem("📁  " + p["name"], p["id"])
        self._loading = False

    def load(self, tid):
        if self.tid and tid != self.tid and self._notes_timer.isActive():
            self._notes_timer.stop()
            self.save()
        t = self.db.task(tid) if tid else None
        self.tid = t["id"] if t else None
        self.setEnabled(t is not None)
        self.panel.detail_panel.set_available(t is not None)
        if not t:
            return
        self._notes_timer.stop()
        self._loading = True
        self.fill_projects()
        self._loading = True
        self.done.setChecked(bool(t["done"]))
        self.title.setText(t["title"])
        idx = self.project.findData(t["project_id"])
        self.project.setCurrentIndex(max(0, idx))
        self.priority.setCurrentIndex(self.priority.findData(t["priority"]))
        self.has_due.setChecked(bool(t["due_date"]))
        self.due.setDate(QDate.fromString(t["due_date"], "yyyy-MM-dd") if t["due_date"] else QDate.currentDate())
        self.has_time.setChecked(bool(t["due_time"]))
        self.time.setTime(QTime.fromString(t["due_time"], "HH:mm") if t["due_time"] else QTime(9, 0))
        self.due.setEnabled(self.has_due.isChecked())
        self.time.setEnabled(self.has_due.isChecked() and self.has_time.isChecked())
        self.has_time.setEnabled(self.has_due.isChecked())
        self.recurrence.setCurrentIndex(max(0, self.recurrence.findData(t["recurrence"])))
        self.recurrence.setEnabled(self.has_due.isChecked())
        self.has_until.setChecked(bool(t["recurrence_until"]))
        self.has_until.setEnabled(self.has_due.isChecked())
        self.until.setDate(QDate.fromString(t["recurrence_until"], "yyyy-MM-dd") if t["recurrence_until"] else QDate.currentDate().addMonths(1))
        self.until.setEnabled(self.has_due.isChecked() and self.has_until.isChecked())
        self.notes.setPlainText(t["notes"] or "")
        self._load_subs()
        meta = f"Creada: {t['created_at']}"
        if t["completed_at"]:
            meta += f"\nCompletada: {t['completed_at']}"
        if t["parent_id"]:
            par = self.db.task(t["parent_id"])
            if par:
                meta = f"Subtarea de: {par['title']}\n" + meta
        self.meta.setText(meta)
        self._loading = False

    def soft_reload(self):
        """Actualiza estado sin tocar los campos de texto (no mueve el cursor)."""
        t = self.db.task(self.tid) if self.tid else None
        if not t:
            return
        self._loading = True
        self.done.setChecked(bool(t["done"]))
        self._loading = False
        self._load_subs()

    def _load_subs(self):
        self.subs.blockSignals(True)
        self.subs.clear()
        subs = self.db.subtasks(self.tid)
        for s in subs:
            it = QListWidgetItem(s["title"])
            it.setData(ID, s["id"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
            it.setCheckState(Qt.CheckState.Checked if s["done"] else Qt.CheckState.Unchecked)
            if s["done"]:
                f = it.font()
                f.setStrikeOut(True)
                it.setFont(f)
                it.setForeground(QColor(T.DIM))
            self.subs.addItem(it)
        done = sum(1 for s in subs if s["done"])
        self.sub_count.setText(f"{done}/{len(subs)}" if subs else "")
        self.subs.setFixedHeight(min(240, max(44, 36 * len(subs) + 8)))
        self.subs.blockSignals(False)

    def _due_toggled(self):
        self.due.setEnabled(self.has_due.isChecked())
        self.has_time.setEnabled(self.has_due.isChecked())
        self.time.setEnabled(self.has_due.isChecked() and self.has_time.isChecked())
        self.recurrence.setEnabled(self.has_due.isChecked())
        self.has_until.setEnabled(self.has_due.isChecked())
        self.until.setEnabled(self.has_due.isChecked() and self.has_until.isChecked())
        self.save()

    def _save_clicked(self):
        self._notes_timer.stop()
        self.save()
        self.save_status.setText("Guardado · " + self.title.text().strip())

    def save(self):
        if self._loading or not self.tid:
            return
        t = self.db.task(self.tid)
        if not t:
            return
        title = self.title.text().strip() or t["title"]
        pid = self.project.currentData()
        fields = dict(
            title=title,
            priority=self.priority.currentData(),
            due_date=self.due.date().toString("yyyy-MM-dd") if self.has_due.isChecked() else None,
            due_time=self.time.time().toString("HH:mm") if (self.has_due.isChecked() and self.has_time.isChecked()) else None,
            notes=self.notes.toPlainText(),
            recurrence=self.recurrence.currentData() if self.has_due.isChecked() else "none",
            recurrence_until=self.until.date().toString("yyyy-MM-dd") if self.has_due.isChecked() and self.has_until.isChecked() else None,
        )
        changed = any(t[k] != v for k, v in fields.items()) or t["project_id"] != pid
        if not changed:
            return
        if fields["due_date"] != t["due_date"] or fields["recurrence"] != t["recurrence"]:
            fields.update(recurrence_anchor=fields["due_date"], recurrence_index=0)
        self.db.update_task(self.tid, **fields)
        if t["project_id"] != pid:
            self._move_tree(self.tid, pid)
        self.panel.changed()

    def _move_tree(self, tid, pid):
        self.db.update_task(tid, project_id=pid)
        for st in self.db.subtasks(tid):
            self._move_tree(st["id"], pid)

    def _toggle_done(self, v):
        if self._loading or not self.tid:
            return
        self.db.set_task_done(self.tid, v)
        self.panel.changed()
        self.load(self.tid)

    def _add_sub(self):
        txt = self.sub_add.text().strip()
        if not txt or not self.tid:
            return
        self.db.add_task(txt, parent_id=self.tid)
        self.sub_add.clear()
        self._load_subs()
        self.panel.changed(keep_expanded=self.tid)

    def _sub_changed(self, it: QListWidgetItem):
        sid = it.data(ID)
        s = self.db.task(sid)
        if not s:
            return
        done = it.checkState() == Qt.CheckState.Checked
        if bool(s["done"]) != done:
            self.db.set_task_done(sid, done)
        if it.text().strip() and it.text() != s["title"]:
            self.db.update_task(sid, title=it.text().strip())
        self._load_subs()
        self.panel.changed()

    def _sub_menu(self, pos):
        it = self.subs.itemAt(pos)
        if not it:
            return
        m = QMenu(self)
        m.addAction("Abrir", lambda: self.panel.select_task(it.data(ID)))
        m.addAction("Renombrar", lambda: self.subs.editItem(it))
        m.addSeparator()
        m.addAction("Eliminar", lambda: (self.db.delete_task(it.data(ID)), self._load_subs(), self.panel.changed()))
        m.exec(self.subs.mapToGlobal(pos))

    def _pomodoro(self):
        if self.tid:
            self.panel.bus.startPomodoroForTask.emit(self.tid)

    def _delete(self):
        if not self.tid:
            return
        t = self.db.task(self.tid)
        n = len(self.db.subtasks(self.tid))
        msg = f"¿Eliminar «{t['title']}»" + (f" y sus {n} subtareas" if n else "") + "?"
        if QMessageBox.question(self, "Eliminar tarea", msg) == QMessageBox.StandardButton.Yes:
            self.db.delete_task(self.tid)
            self.load(None)
            self.panel.changed()


class TaskPanel(QWidget):
    """Entrada rápida + árbol de tareas + detalle. filtro: dict(mode=..., project_id=...)."""

    def __init__(self, db, bus, mode="all", project_id=None, show_project_col=True):
        super().__init__()
        self.db, self.bus = db, bus
        self.mode, self.project_id = mode, project_id
        self.show_done = False
        self._expanded: set[int] = set()
        self._first_load = True

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.split = split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(10)
        root.addWidget(split)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(10)
        self.quick = QLineEdit()
        self.quick.setObjectName("QuickAdd")
        self.quick.setPlaceholderText("＋  Nueva tarea…   (atajos: hoy · mañana · viernes · !alta · !urgente · #proyecto)")
        self.quick.returnPressed.connect(self._quick_add)
        quick_row = QHBoxLayout()
        quick_row.addWidget(self.quick, 1)
        quick_row.addWidget(button("Guardar tarea", "Primary", self._quick_add))
        lv.addLayout(quick_row)

        bar = QHBoxLayout()
        self.count = label("", "Muted")
        bar.addWidget(self.count)
        bar.addStretch()
        self.detail_btn = button("Detalles ⇄", "Chip", self._toggle_detail,
                                 "Plegar o mostrar el editor; arrastra el separador para ajustar su ancho")
        bar.addWidget(self.detail_btn)
        lv.addLayout(bar)
        filters = QHBoxLayout()
        self.sort = QComboBox()
        self.sort.addItems(["Orden manual", "Por fecha", "Por prioridad", "Alfabético"])
        self.sort.currentIndexChanged.connect(lambda: self.refresh())
        filters.addWidget(self.sort)
        self.done_btn = button("Mostrar completadas", "Chip")
        self.done_btn.setCheckable(True)
        self.done_btn.toggled.connect(self._toggle_show_done)
        filters.addWidget(self.done_btn)
        filters.addStretch()
        lv.addLayout(filters)

        self.tree = TaskTree(self)
        if not show_project_col:
            self.tree.setColumnHidden(1, True)
        self.tree.itemChanged.connect(self._item_changed)
        self.tree.currentItemChanged.connect(self._current_changed)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemExpanded.connect(lambda it: self._expanded.add(it.data(0, ID)))
        self.tree.itemCollapsed.connect(lambda it: self._expanded.discard(it.data(0, ID)))
        lv.addWidget(self.tree, 1)
        self.empty = EmptyState("✓", "Nada por aquí", "Escribe arriba para crear tu primera tarea.")
        lv.addWidget(self.empty, 1)
        split.addWidget(left)

        self.detail = TaskDetail(self)
        self.detail.setEnabled(False)
        self.detail.hide()
        split.addWidget(self.detail)
        self.detail_panel = SidePanelController(split, self.detail_btn, db, "task_detail")
        self.detail_panel.set_available(False)
        if mode == "done":
            self.done_btn.hide()
            self.show_done = True

    def _toggle_detail(self):
        self.detail.save()
        self.detail_panel.toggle()

    # ---------- datos ----------
    def _rows(self):
        db = self.db
        today = date.today().isoformat()
        done_clause = "" if self.show_done else " AND done=0"
        if self.mode == "project":
            ids = db.project_tree_ids(self.project_id) if self.project_id else []
            if not ids:
                return []
            marks = ",".join("?" * len(ids))
            return db.q(f"SELECT * FROM tasks WHERE project_id IN ({marks}){done_clause}", ids)
        if self.mode == "inbox":
            return db.q(f"SELECT * FROM tasks WHERE project_id IS NULL{done_clause}")
        if self.mode == "today":
            return db.q(f"SELECT * FROM tasks WHERE due_date IS NOT NULL AND due_date<=? {done_clause}", (today,))
        if self.mode == "upcoming":
            end = (date.today() + timedelta(days=7)).isoformat()
            return db.q(f"SELECT * FROM tasks WHERE due_date BETWEEN ? AND ? {done_clause}", (today, end))
        if self.mode == "done":
            return db.q("SELECT * FROM tasks WHERE done=1 ORDER BY completed_at DESC")
        if self.mode == "search":
            return db.search_tasks(self.project_id or "")
        return db.q(f"SELECT * FROM tasks WHERE 1=1{done_clause}")

    def _sort_key(self):
        i = self.sort.currentIndex()
        if self.mode == "done":
            return lambda r: r["completed_at"] or "", True
        if i == 1:
            return lambda r: (r["done"], r["due_date"] or "9999", r["due_time"] or "99", -r["priority"]), False
        if i == 2:
            return lambda r: (r["done"], -r["priority"], r["due_date"] or "9999"), False
        if i == 3:
            return lambda r: (r["done"], r["title"].lower()), False
        return lambda r: (r["done"], r["position"], r["id"]), False

    def refresh(self, select=None):
        if select is None:
            cur = self.tree.currentItem()
            select = cur.data(0, ID) if cur else self.detail.tid
        rows = self._rows()
        projects = {p["id"]: p for p in self.db.projects(include_archived=True)}
        ids = {r["id"] for r in rows}
        children: dict[int, list] = {}
        roots = []
        for r in rows:
            if r["parent_id"] in ids:
                children.setdefault(r["parent_id"], []).append(r)
            else:
                roots.append(r)
        key, rev = self._sort_key()
        self.tree.blockSignals(True)
        self.tree.clear()
        today = date.today().isoformat()
        to_select = None

        def make(r, parent):
            nonlocal to_select
            it = QTreeWidgetItem(parent)
            it.setData(0, ID, r["id"])
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(0, Qt.CheckState.Checked if r["done"] else Qt.CheckState.Unchecked)
            kids = sorted(children.get(r["id"], []), key=key, reverse=rev)
            title = r["title"]
            if kids or self.db.one("SELECT 1 FROM tasks WHERE parent_id=?", (r["id"],)):
                all_subs = self.db.subtasks(r["id"])
                d = sum(1 for s in all_subs if s["done"])
                title += f"   ·  {d}/{len(all_subs)}"
            if r["notes"]:
                title += "  ✎"
            it.setText(0, title)
            p = projects.get(r["project_id"])
            it.setText(1, ("● " + p["name"]) if p else "Bandeja")
            if p:
                it.setForeground(1, QColor(p["color"]))
            else:
                it.setForeground(1, QColor(T.DIM))
            due = human_date(r["due_date"])
            if r["due_time"]:
                due += " " + r["due_time"]
            it.setText(2, due)
            if r["due_date"] and r["due_date"] < today and not r["done"]:
                it.setForeground(2, QColor(T.ACCENT))
            elif r["due_date"] == today:
                it.setForeground(2, QColor("#ff8a80"))
            else:
                it.setForeground(2, QColor(T.MUTED))
            it.setText(3, T.PRIORITY_NAMES[r["priority"]] if r["priority"] != 1 else "")
            it.setForeground(3, QColor(T.PRIORITY_COLORS[r["priority"]]))
            if r["priority"] >= 2:
                f = it.font(0)
                f.setBold(True)
                it.setFont(0, f)
            if r["done"]:
                f = it.font(0)
                f.setStrikeOut(True)
                f.setBold(False)
                it.setFont(0, f)
                for c in range(4):
                    it.setForeground(c, QColor(T.DIM))
            if r["id"] == select:
                to_select = it
            for k in kids:
                make(k, it)
            if r["id"] in self._expanded or (self._first_load and kids):
                it.setExpanded(True)
                self._expanded.add(r["id"])
            return it

        for r in sorted(roots, key=key, reverse=rev):
            make(r, self.tree)
        self._first_load = False
        if to_select:
            self.tree.setCurrentItem(to_select)
        self.tree.blockSignals(False)
        n_pending = sum(1 for r in rows if not r["done"])
        self.count.setText(f"{n_pending} pendientes" + (f" · {len(rows) - n_pending} completadas" if self.show_done else ""))
        has = bool(rows)
        self.tree.setVisible(has)
        self.empty.setVisible(not has)
        if self.detail.tid and not self.db.task(self.detail.tid):
            self.detail.load(None)
        elif to_select and select != self.detail.tid:
            self.detail.load(select)
        elif self.detail.tid:
            self.detail.soft_reload()

    def changed(self, keep_expanded=None):
        if keep_expanded:
            self._expanded.add(keep_expanded)
        self.refresh()
        self.bus.dataChanged.emit("tasks")

    def select_task(self, tid):
        t = self.db.task(tid)
        if not t:
            return
        if t["parent_id"]:
            self._expanded.add(t["parent_id"])
        self.refresh(select=tid)
        self.detail.load(tid)

    # ---------- acciones ----------
    def _quick_add(self):
        raw = self.quick.text().strip()
        if not raw:
            return
        title, due, prio, pid = parse_quick(raw, self.db.projects())
        if not title:
            return
        if pid is None:
            if self.mode == "project":
                pid = self.project_id
        if due is None and self.mode == "today":
            due = date.today()
        tid = self.db.add_task(title, project_id=pid, priority=1 if prio is None else prio,
                               due_date=due.isoformat() if due else None)
        self.quick.clear()
        self.refresh(select=tid)
        self.bus.dataChanged.emit("tasks")

    def _toggle_show_done(self, v):
        self.show_done = v
        self.refresh()

    def _item_changed(self, it, col):
        if col != 0:
            return
        tid = it.data(0, ID)
        done = it.checkState(0) == Qt.CheckState.Checked
        t = self.db.task(tid)
        if t and bool(t["done"]) != done:
            self.db.set_task_done(tid, done)
            QTimer.singleShot(0, self.changed)

    def _current_changed(self, cur, _prev):
        self.detail.save()
        self.detail.load(cur.data(0, ID) if cur else None)

    def _menu(self, pos):
        it = self.tree.itemAt(pos)
        if not it:
            return
        tid = it.data(0, ID)
        t = self.db.task(tid)
        m = QMenu(self)
        m.addAction("＋  Añadir subtarea", lambda: self._prompt_sub(tid))
        m.addAction("▶  Iniciar pomodoro", lambda: self.bus.startPomodoroForTask.emit(tid))
        dm = m.addMenu("📅  Fecha")
        dm.addAction("Hoy", lambda: self._set_due(tid, date.today()))
        dm.addAction("Mañana", lambda: self._set_due(tid, date.today() + timedelta(days=1)))
        dm.addAction("Próxima semana", lambda: self._set_due(tid, date.today() + timedelta(days=7)))
        dm.addAction("Sin fecha", lambda: self._set_due(tid, None))
        pm = m.addMenu("⚑  Prioridad")
        for k, v in T.PRIORITY_NAMES.items():
            pm.addAction(v, lambda k=k: (self.db.update_task(tid, priority=k), self.changed()))
        mv = m.addMenu("📁  Mover a")
        mv.addAction("Bandeja de entrada", lambda: (self.detail._move_tree(tid, None), self.changed()))
        for p in self.db.projects():
            mv.addAction(p["name"], lambda p=p: (self.detail._move_tree(tid, p["id"]), self.changed()))
        if t and t["parent_id"]:
            m.addAction("⇤  Convertir en tarea principal", lambda: (self.db.update_task(tid, parent_id=None), self.changed()))
        m.addAction("⧉  Duplicar", lambda: self._duplicate(tid))
        m.addSeparator()
        m.addAction("🗑  Eliminar", lambda: (self.detail.load(tid), self.detail._delete()))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _prompt_sub(self, tid):
        self.select_task(tid)
        if not self.detail_panel.expanded:
            self.detail_panel.toggle()
        self.detail.sub_add.setFocus()

    def _set_due(self, tid, d):
        self.db.update_task(tid, due_date=d.isoformat() if d else None, **({} if d else {"due_time": None}))
        self.changed()

    def _duplicate(self, tid, parent=None):
        t = self.db.task(tid)
        nid = self.db.add_task(t["title"] + ("" if parent else " (copia)"), project_id=t["project_id"],
                               parent_id=parent if parent else t["parent_id"], priority=t["priority"],
                               due_date=t["due_date"], due_time=t["due_time"], notes=t["notes"],
                               recurrence=t["recurrence"], recurrence_until=t["recurrence_until"])
        for st in self.db.subtasks(tid):
            self._duplicate(st["id"], nid)
        if parent is None:
            self.changed()


SMART_LISTS = [
    ("inbox", "📥", "Bandeja de entrada"),
    ("today", "☀", "Hoy y vencidas"),
    ("upcoming", "🗓", "Próximos 7 días"),
    ("all", "≡", "Todas"),
    ("done", "✓", "Completadas"),
]


class TasksView(QWidget):
    def __init__(self, db, bus):
        super().__init__()
        self.db, self.bus = db, bus
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)
        head = QHBoxLayout()
        self.h1 = label("Tareas", "H1")
        self.h1.setWordWrap(True)
        head.addWidget(self.h1)
        self.lists_btn = button("Listas ⇄", "Chip", self._toggle_lists,
                                "Plegar o mostrar las listas y los proyectos")
        self.lists_btn.setCheckable(True)
        self.lists_btn.setChecked(db.get("task_lists_visible") != "0")
        head.insertWidget(0, self.lists_btn)
        head.addStretch()
        root.addLayout(head)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("🔍  Buscar tareas…")
        self.search.setMaximumWidth(360)
        self.search.textChanged.connect(self._search)
        root.addWidget(self.search)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.lists = QListWidget()
        self.lists.setObjectName("SideList")
        self.lists.setFixedWidth(220)
        self.lists.setVisible(self.lists_btn.isChecked())
        self.lists.currentItemChanged.connect(self._list_changed)
        body.addWidget(self.lists)
        self.panel = TaskPanel(db, bus, "all")
        body.addWidget(self.panel, 1)
        root.addLayout(body, 1)
        self._build_lists()
        self.lists.setCurrentRow(1)

    def _toggle_lists(self):
        self.lists.setVisible(self.lists_btn.isChecked())
        self.db.set("task_lists_visible", int(self.lists_btn.isChecked()))

    def _build_lists(self, keep=None):
        self.lists.blockSignals(True)
        self.lists.clear()
        for key, icon, name in SMART_LISTS:
            it = QListWidgetItem(f"{icon}   {name}")
            it.setData(ID, (key, None))
            self.lists.addItem(it)
        hdr = QListWidgetItem("PROYECTOS")
        hdr.setFlags(Qt.ItemFlag.NoItemFlags)
        hdr.setForeground(QColor(T.DIM))
        f = hdr.font()
        f.setPointSizeF(8)
        f.setBold(True)
        hdr.setFont(f)
        self.lists.addItem(hdr)
        for p in self.db.projects():
            it = QListWidgetItem(f"●   {p['name']}")
            it.setForeground(QColor(p["color"]))
            it.setData(ID, ("project", p["id"]))
            self.lists.addItem(it)
        self._update_counts()
        if keep:
            for i in range(self.lists.count()):
                if self.lists.item(i).data(ID) == keep:
                    self.lists.setCurrentRow(i)
        self.lists.blockSignals(False)

    def _update_counts(self):
        today = date.today().isoformat()
        end = (date.today() + timedelta(days=7)).isoformat()
        counts = {
            "inbox": self.db.one("SELECT COUNT(*) c FROM tasks WHERE project_id IS NULL AND done=0")["c"],
            "today": self.db.one("SELECT COUNT(*) c FROM tasks WHERE due_date<=? AND done=0", (today,))["c"],
            "upcoming": self.db.one("SELECT COUNT(*) c FROM tasks WHERE due_date BETWEEN ? AND ? AND done=0", (today, end))["c"],
            "all": self.db.one("SELECT COUNT(*) c FROM tasks WHERE done=0")["c"],
        }
        for i, (key, icon, name) in enumerate(SMART_LISTS):
            c = counts.get(key)
            self.lists.item(i).setText(f"{icon}   {name}" + (f"   ({c})" if c else ""))

    def _list_changed(self, cur, _):
        if not cur or not cur.data(ID):
            return
        key, pid = cur.data(ID)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.panel.mode, self.panel.project_id = key, pid
        if key == "done":
            self.panel.show_done = True
            self.panel.done_btn.hide()
        else:
            self.panel.show_done = self.panel.done_btn.isChecked()
            self.panel.done_btn.show()
        self.panel.tree.setColumnHidden(1, key == "project")
        self.h1.setText(cur.text().split("   ")[1] if "   " in cur.text() else "Tareas")
        self.panel.refresh()

    def _search(self, text):
        if text.strip():
            self.panel.mode, self.panel.project_id = "search", text.strip()
            self.panel.show_done = True
            self.h1.setText(f"Buscar: {text}")
            self.panel.refresh()
        else:
            self._list_changed(self.lists.currentItem(), None)

    def refresh(self, what="tasks"):
        cur = self.lists.currentItem()
        keep = cur.data(ID) if cur else None
        if what == "projects":
            self._build_lists(keep)
        else:
            self._update_counts()
        self.panel.refresh()

    def open_task(self, tid):
        self.lists.setCurrentRow(3)  # Todas
        self.panel.select_task(tid)
