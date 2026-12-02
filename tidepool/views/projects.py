"""Carpetas de proyectos."""
from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QDate, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QFrame,
                             QGridLayout, QHBoxLayout, QLineEdit, QMenu, QMessageBox, QPlainTextEdit,
                             QProgressBar, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .. import theme as T
from ..widgets import ColorRow, EmptyState, button, fmt_duration, label
from .tasks import TaskPanel


class ProjectDialog(QDialog):
    def __init__(self, db, project=None, parent_id=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Editar carpeta" if project else "Nueva carpeta de proyecto")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.addWidget(label(self.windowTitle(), "H2"))
        form = QFormLayout()
        form.setSpacing(10)
        self.name = QLineEdit(project["name"] if project else "")
        self.name.setPlaceholderText("Nombre del proyecto")
        self.desc = QPlainTextEdit(project["description"] if project else "")
        self.desc.setPlaceholderText("Descripción, objetivo…")
        self.desc.setFixedHeight(80)
        self.colors = ColorRow(project["color"] if project else T.ACCENT)
        self.parent_combo = QComboBox()
        self.parent_combo.addItem("— Ninguna (raíz) —", None)
        excluded = set(db.project_tree_ids(project["id"])) if project else set()
        for p in db.projects():
            if p["id"] not in excluded:
                self.parent_combo.addItem("📁  " + p["name"], p["id"])
        cur_parent = project["parent_id"] if project else parent_id
        self.parent_combo.setCurrentIndex(max(0, self.parent_combo.findData(cur_parent)))
        self.has_deadline = QCheckBox("Fecha límite")
        self.deadline = QDateEdit()
        self.deadline.setCalendarPopup(True)
        self.deadline.setDisplayFormat("dd/MM/yyyy")
        if project and project["deadline"]:
            self.has_deadline.setChecked(True)
            self.deadline.setDate(QDate.fromString(project["deadline"], "yyyy-MM-dd"))
        else:
            self.deadline.setDate(QDate.currentDate().addDays(30))
        self.deadline.setEnabled(self.has_deadline.isChecked())
        self.has_deadline.toggled.connect(self.deadline.setEnabled)
        dl = QHBoxLayout()
        dl.addWidget(self.has_deadline)
        dl.addWidget(self.deadline, 1)
        form.addRow("Nombre", self.name)
        form.addRow("Descripción", self.desc)
        form.addRow("Color", self.colors)
        form.addRow("Dentro de", self.parent_combo)
        form.addRow("", dl)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Save).setObjectName("Primary")
        bb.button(QDialogButtonBox.StandardButton.Save).setText("Guardar")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        if not self.name.text().strip():
            self.name.setFocus()
            return
        self.accept()

    def values(self):
        return dict(name=self.name.text().strip(), description=self.desc.toPlainText().strip(),
                    color=self.colors.color, parent_id=self.parent_combo.currentData(),
                    deadline=self.deadline.date().toString("yyyy-MM-dd") if self.has_deadline.isChecked() else None)


class FolderIcon(QWidget):
    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.c = QColor(color)
        self.setFixedSize(40, 32)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.c)
        back = QColor(c)
        back.setAlpha(110)
        path = QPainterPath()
        path.moveTo(2, 6)
        path.quadTo(2, 2, 6, 2)
        path.lineTo(15, 2)
        path.lineTo(19, 7)
        path.lineTo(34, 7)
        path.quadTo(38, 7, 38, 11)
        path.lineTo(38, 26)
        path.quadTo(38, 30, 34, 30)
        path.lineTo(6, 30)
        path.quadTo(2, 30, 2, 26)
        path.closeSubpath()
        p.fillPath(path, back)
        front = QPainterPath()
        front.addRoundedRect(2, 11, 36, 19, 4, 4)
        p.fillPath(front, c)


class ProjectCard(QFrame):
    clicked = pyqtSignal(int)
    menuRequested = pyqtSignal(int, object)

    def __init__(self, db, p):
        super().__init__()
        self.pid = p["id"]
        self.setObjectName("ProjectCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(250, 170)
        self.setMaximumHeight(200)
        st = db.project_stats(p["id"])
        subs = db.q("SELECT COUNT(*) c FROM projects WHERE parent_id=? AND archived=0", (p["id"],))[0]["c"]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(FolderIcon(p["color"]))
        top.addStretch()
        pct = label(f"{int(st['progress'] * 100)}%", "H2")
        pct.setStyleSheet(f"color: {p['color']};")
        top.addWidget(pct)
        lay.addLayout(top)
        name = label(p["name"], "H3")
        name.setWordWrap(True)
        lay.addWidget(name)
        if p["description"]:
            d = label(p["description"][:80] + ("…" if len(p["description"]) > 80 else ""), "Dim", wrap=True)
            lay.addWidget(d)
        lay.addStretch()
        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setValue(int(st["progress"] * 1000))
        bar.setStyleSheet(f"QProgressBar::chunk {{ background: {p['color']}; border-radius: 4px; }}")
        lay.addWidget(bar)
        info = f"{st['done']}/{st['total']} tareas"
        if subs:
            info += f" · {subs} carpeta{'s' if subs > 1 else ''}"
        if st["seconds"]:
            info += f" · ⏱ {fmt_duration(st['seconds'], True)}"
        if p["deadline"]:
            days = (date.fromisoformat(p["deadline"]) - date.today()).days
            info += f" · {'⚠ ' if days < 0 else ''}{'vence hoy' if days == 0 else (f'{days} d' if days > 0 else f'{-days} d tarde')}"
        lay.addWidget(label(info, "Muted"))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.pid)
        elif e.button() == Qt.MouseButton.RightButton:
            self.menuRequested.emit(self.pid, e.globalPosition().toPoint())


class ProjectGrid(QWidget):
    def __init__(self, view):
        super().__init__()
        self.view = view
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        self._cards = []

    def populate(self, projects):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._cards = []
        for p in projects:
            c = ProjectCard(self.view.db, p)
            c.clicked.connect(self.view.open_project)
            c.menuRequested.connect(self.view.project_menu)
            self._cards.append(c)
        self.relayout()

    def relayout(self):
        cols = max(1, (self.width() + 14) // 280)
        for i, c in enumerate(self._cards):
            self.grid.addWidget(c, i // cols, i % cols)
        for col in range(6):
            self.grid.setColumnStretch(col, 1 if col < cols else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()


class ProjectsView(QWidget):
    def __init__(self, db, bus):
        super().__init__()
        self.db, self.bus = db, bus
        self.current = None  # id del proyecto abierto
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 20)
        root.setSpacing(14)

        head = QHBoxLayout()
        self.back = button("←", "Ghost", self.go_up, "Volver")
        self.back.setFixedWidth(40)
        head.addWidget(self.back)
        self.h1 = label("Proyectos", "H1")
        head.addWidget(self.h1)
        self.crumb = label("", "Muted")
        head.addWidget(self.crumb)
        head.addStretch()
        self.archived_btn = button("Archivados", "Chip")
        self.archived_btn.setCheckable(True)
        self.archived_btn.toggled.connect(lambda: self.refresh())
        head.addWidget(self.archived_btn)
        self.edit_btn = button("Editar", None, lambda: self.edit_project(self.current))
        head.addWidget(self.edit_btn)
        self.new_btn = button("＋  Nueva carpeta", "Primary", lambda: self.new_project())
        head.addWidget(self.new_btn)
        root.addLayout(head)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # Página 0: cuadrícula de carpetas
        self.grid_page = QScrollArea()
        self.grid_page.setWidgetResizable(True)
        gw = QWidget()
        gl = QVBoxLayout(gw)
        gl.setContentsMargins(0, 0, 6, 0)
        self.grid = ProjectGrid(self)
        gl.addWidget(self.grid)
        self.empty = EmptyState("📁", "Aún no tienes proyectos", "Crea una carpeta para agrupar tareas, tiempo y eventos.")
        gl.addWidget(self.empty)
        gl.addStretch()
        self.grid_page.setWidget(gw)
        self.stack.addWidget(self.grid_page)

        # Página 1: detalle de proyecto
        self.detail_page = QWidget()
        dl = QVBoxLayout(self.detail_page)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(12)
        self.summary = QFrame()
        self.summary.setObjectName("AccentCard")
        sl = QHBoxLayout(self.summary)
        sl.setContentsMargins(18, 14, 18, 14)
        self.sum_desc = label("", "Muted", wrap=True)
        self.sum_bar = QProgressBar()
        self.sum_bar.setRange(0, 1000)
        self.sum_bar.setFixedWidth(220)
        self.sum_stats = label("", "Accent")
        sl.addWidget(self.sum_desc, 1)
        sv = QVBoxLayout()
        sv.addWidget(self.sum_stats, 0, Qt.AlignmentFlag.AlignRight)
        sv.addWidget(self.sum_bar)
        sl.addLayout(sv)
        dl.addWidget(self.summary)

        self.sub_head = QHBoxLayout()
        self.sub_title = label("Subcarpetas", "H3")
        self.sub_head.addWidget(self.sub_title)
        self.sub_head.addStretch()
        self.sub_add = button("＋ Subcarpeta", "Ghost", lambda: self.new_project(self.current))
        self.sub_head.addWidget(self.sub_add)
        dl.addLayout(self.sub_head)
        self.sub_scroll = QScrollArea()
        self.sub_scroll.setWidgetResizable(True)
        self.sub_scroll.setFixedHeight(190)
        self.sub_grid = ProjectGrid(self)
        self.sub_scroll.setWidget(self.sub_grid)
        dl.addWidget(self.sub_scroll)
        dl.addWidget(label("Tareas", "H3"))
        self.tasks = TaskPanel(db, bus, "project", None, show_project_col=True)
        dl.addWidget(self.tasks, 1)
        self.stack.addWidget(self.detail_page)
        self.refresh()

    # ---------- navegación ----------
    def open_project(self, pid):
        self.current = pid
        self.refresh()

    def go_up(self):
        if self.current:
            p = self.db.project(self.current)
            self.current = p["parent_id"] if p else None
        self.refresh()

    def refresh(self, what=None):
        if self.current and not self.db.project(self.current):
            self.current = None
        if self.current is None:
            self.stack.setCurrentIndex(0)
            self.back.hide()
            self.edit_btn.hide()
            self.archived_btn.show()
            self.crumb.setText("")
            self.h1.setText("Proyectos")
            self.h1.setStyleSheet("")
            self.new_btn.setText("＋  Nueva carpeta")
            if self.archived_btn.isChecked():
                projs = [p for p in self.db.projects(True) if p["archived"]]
            else:
                projs = [p for p in self.db.projects() if p["parent_id"] is None]
            self.grid.populate(projs)
            self.empty.setVisible(not projs)
            return
        p = self.db.project(self.current)
        self.stack.setCurrentIndex(1)
        self.back.show()
        self.edit_btn.show()
        self.archived_btn.hide()
        self.new_btn.setText("＋  Subcarpeta")
        self.h1.setText(p["name"])
        self.h1.setStyleSheet(f"color: {p['color']};")
        # ruta
        trail, cur = [], p["parent_id"]
        while cur:
            pp = self.db.project(cur)
            if not pp:
                break
            trail.insert(0, pp["name"])
            cur = pp["parent_id"]
        self.crumb.setText(("  ·  " + " / ".join(trail)) if trail else "")
        st = self.db.project_stats(self.current)
        self.sum_desc.setText(p["description"] or "Sin descripción.")
        extra = f" · vence {date.fromisoformat(p['deadline']).strftime('%d/%m/%Y')}" if p["deadline"] else ""
        self.sum_stats.setText(f"{int(st['progress'] * 100)}%  ·  {st['done']}/{st['total']} tareas  ·  "
                               f"⏱ {fmt_duration(st['seconds'])}{extra}")
        self.sum_bar.setValue(int(st["progress"] * 1000))
        self.sum_bar.setStyleSheet(f"QProgressBar::chunk {{ background: {p['color']}; border-radius: 4px; }}")
        subs = self.db.q("SELECT * FROM projects WHERE parent_id=? AND archived=0 ORDER BY name", (self.current,))
        self.sub_grid.populate(subs)
        self.sub_scroll.setVisible(bool(subs))
        self.sub_title.setText(f"Subcarpetas ({len(subs)})" if subs else "Subcarpetas")
        if self.tasks.project_id != self.current:
            self.tasks.project_id = self.current
            self.tasks._first_load = True
            self.tasks.detail.load(None)
        self.tasks.refresh()

    def showEvent(self, e):
        super().showEvent(e)
        if self.current is None:
            self.h1.setStyleSheet("")

    # ---------- CRUD ----------
    def new_project(self, parent_id=None):
        if parent_id is None and self.current is not None:
            parent_id = self.current
        dlg = ProjectDialog(self.db, None, parent_id, self)
        if dlg.exec():
            v = dlg.values()
            self.db.add_project(**v)
            self.bus.dataChanged.emit("projects")
            self.refresh()

    def edit_project(self, pid):
        p = self.db.project(pid)
        if not p:
            return
        dlg = ProjectDialog(self.db, p, None, self)
        if dlg.exec():
            self.db.update_project(pid, **dlg.values())
            self.bus.dataChanged.emit("projects")
            self.refresh()

    def project_menu(self, pid, gpos):
        p = self.db.project(pid)
        m = QMenu(self)
        m.addAction("Abrir", lambda: self.open_project(pid))
        m.addAction("Editar…", lambda: self.edit_project(pid))
        m.addAction("＋ Subcarpeta", lambda: self.new_project(pid))
        m.addSeparator()
        if p["archived"]:
            m.addAction("Desarchivar", lambda: self._archive(pid, 0))
        else:
            m.addAction("Archivar", lambda: self._archive(pid, 1))
        m.addAction("Eliminar…", lambda: self._delete(pid))
        m.exec(gpos)

    def _archive(self, pid, v):
        self.db.update_project(pid, archived=v)
        self.bus.dataChanged.emit("projects")
        self.refresh()

    def _delete(self, pid):
        p = self.db.project(pid)
        st = self.db.project_stats(pid)
        if QMessageBox.question(self, "Eliminar carpeta",
                                f"¿Eliminar «{p['name']}», sus subcarpetas y {st['total']} tareas?\n"
                                "Esta acción no se puede deshacer.") == QMessageBox.StandardButton.Yes:
            self.db.delete_project(pid)
            if self.current == pid:
                self.current = p["parent_id"]
            self.bus.dataChanged.emit("projects")
            self.refresh()
