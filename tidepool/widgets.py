"""Widgets reutilizables (tarjetas, gráficos pintados a mano, anillo de progreso)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal, QSize
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QBrush, QLinearGradient
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
                             QSizePolicy, QColorDialog, QGridLayout)

from . import theme as T


def label(text="", obj=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    if wrap:
        l.setWordWrap(True)
    return l


def button(text, obj=None, slot=None, tip=None):
    b = QPushButton(text)
    if obj:
        b.setObjectName(obj)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def separator():
    f = QFrame()
    f.setObjectName("Separator")
    return f


def fmt_duration(seconds: int, short=False) -> str:
    seconds = int(seconds)
    h, m = divmod(seconds // 60, 60)
    if short:
        return f"{h}h {m:02d}m" if h else f"{m}m"
    if h:
        return f"{h} h {m} min"
    return f"{m} min"


class Card(QFrame):
    def __init__(self, title: str | None = None, obj="Card", parent=None):
        super().__init__(parent)
        self.setObjectName(obj)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 16, 18, 16)
        self.lay.setSpacing(10)
        if title:
            head = QHBoxLayout()
            self.title = label(title, "H3")
            head.addWidget(self.title)
            head.addStretch()
            self.head = head
            self.lay.addLayout(head)


class StatCard(Card):
    def __init__(self, caption: str, value: str = "0", sub: str = "", parent=None):
        super().__init__(None, "Card", parent)
        self.cap = label(caption.upper(), "StatLabel")
        self.val = label(value, "StatValue")
        self.sub = label(sub, "Dim")
        self.lay.addWidget(self.cap)
        self.lay.addWidget(self.val)
        self.lay.addWidget(self.sub)
        self.lay.addStretch()
        self.setMinimumHeight(118)

    def set(self, value, sub=None):
        self.val.setText(str(value))
        if sub is not None:
            self.sub.setText(sub)


class ProgressRing(QWidget):
    """Anillo circular con texto central (pomodoro y progreso)."""

    def __init__(self, size=260, thickness=14, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self.thickness = thickness
        self.text = ""
        self.subtext = ""
        self.color = QColor(T.ACCENT)
        self.big_font = 38
        self.setMinimumSize(size, size)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def setValue(self, v: float):
        self._value = max(0.0, min(1.0, v))
        self.update()

    def setText(self, text, sub=""):
        self.text, self.subtext = text, sub
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - self.thickness * 2
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        # pista
        pen = QPen(QColor(T.SURFACE3), self.thickness)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawEllipse(rect)
        # glow
        if self._value > 0:
            glow = QColor(self.color)
            glow.setAlpha(45)
            gpen = QPen(glow, self.thickness * 2.2)
            gpen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(gpen)
            p.drawArc(rect, 90 * 16, int(-self._value * 360 * 16))
            pen = QPen(self.color, self.thickness)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 90 * 16, int(-self._value * 360 * 16))
        # texto
        p.setPen(QColor(T.TEXT))
        f = QFont("Noto Sans Mono")
        f.setPixelSize(max(14, int(side * self.big_font / 260)))
        f.setBold(True)
        p.setFont(f)
        tr = QRectF(rect)
        if self.subtext:
            tr.translate(0, -side * 0.05)
        p.drawText(tr, Qt.AlignmentFlag.AlignCenter, self.text)
        if self.subtext:
            f2 = QFont("Noto Sans")
            f2.setPixelSize(max(10, int(side * 0.055)))
            f2.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2)
            p.setFont(f2)
            p.setPen(QColor(T.MUTED))
            sr = QRectF(rect)
            sr.translate(0, side * 0.16)
            p.drawText(sr, Qt.AlignmentFlag.AlignCenter, self.subtext)


class BarChart(QWidget):
    """Gráfico de barras sencillo con etiquetas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data: list[tuple[str, float, str]] = []  # (label, value, tooltip text)
        self.goal = None
        self.setMinimumHeight(180)
        self.highlight_last = True

    def set_data(self, data, goal=None):
        self.data, self.goal = data, goal
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bottom_pad, top_pad = 26, 22
        ch = h - bottom_pad - top_pad
        if not self.data:
            return
        mx = max([v for _, v, _ in self.data] + [self.goal or 0, 1])
        n = len(self.data)
        slot = w / n
        bw = min(38, slot * 0.55)
        # línea de objetivo
        if self.goal:
            gy = top_pad + ch - ch * self.goal / mx
            pen = QPen(QColor(T.ACCENT_DARK), 1, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(0, gy), QPointF(w, gy))
        small = QFont("Noto Sans")
        small.setPixelSize(11)
        p.setFont(small)
        for i, (lab, val, tip) in enumerate(self.data):
            x = slot * i + (slot - bw) / 2
            bh = ch * val / mx if mx else 0
            r = QRectF(x, top_pad + ch - bh, bw, max(bh, 2))
            grad = QLinearGradient(r.topLeft(), r.bottomLeft())
            last = i == n - 1 and self.highlight_last
            top = QColor(T.ACCENT if (last or val > 0) else T.SURFACE3)
            bottom = QColor(T.ACCENT_DARK if val > 0 else T.SURFACE3)
            if not last and val > 0:
                top.setAlpha(190)
                bottom.setAlpha(120)
            grad.setColorAt(0, top)
            grad.setColorAt(1, bottom)
            path = QPainterPath()
            path.addRoundedRect(r, 5, 5)
            p.fillPath(path, QBrush(grad))
            p.setPen(QColor(T.MUTED if not last else T.TEXT))
            p.drawText(QRectF(slot * i, h - bottom_pad + 4, slot, 18), Qt.AlignmentFlag.AlignCenter, lab)
            if tip and val > 0:
                p.setPen(QColor(T.TEXT))
                p.drawText(QRectF(slot * i, top_pad + ch - bh - 18, slot, 16), Qt.AlignmentFlag.AlignCenter, tip)


class DonutChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.data: list[tuple[str, float, str]] = []  # (name, value, color)
        self.center = ""
        self.setMinimumSize(150, 150)

    def set_data(self, data, center=""):
        self.data, self.center = data, center
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height()) - 20
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        total = sum(v for _, v, _ in self.data)
        th = max(10, side * 0.12)
        if total <= 0:
            p.setPen(QPen(QColor(T.SURFACE3), th))
            p.drawEllipse(rect)
        else:
            start = 90 * 16
            for _, v, col in self.data:
                span = -int(v / total * 360 * 16)
                pen = QPen(QColor(col), th)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawArc(rect, start, span)
                start += span
        f = QFont("Noto Sans")
        f.setPixelSize(max(12, int(side * 0.14)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(T.TEXT))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.center)


class ColorButton(QPushButton):
    colorChanged = pyqtSignal(str)

    def __init__(self, color=T.ACCENT, parent=None):
        super().__init__(parent)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_color(color)
        self.clicked.connect(self._pick)

    def set_color(self, c):
        self.color = c
        self.setStyleSheet(f"QPushButton {{ background: {c}; border: 2px solid {T.BORDER2}; border-radius: 17px; }}"
                           f"QPushButton:hover {{ border-color: white; }}")

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Color")
        if c.isValid():
            self.set_color(c.name())
            self.colorChanged.emit(c.name())


class ColorRow(QWidget):
    """Fila de colores predefinidos + selector libre."""
    colorChanged = pyqtSignal(str)

    def __init__(self, color=T.ACCENT, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.color = color
        self.swatches = []
        for c in T.PROJECT_COLORS[:8]:
            b = QPushButton()
            b.setFixedSize(24, 24)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, c=c: self.set_color(c))
            b.setProperty("c", c)
            lay.addWidget(b)
            self.swatches.append(b)
        self.custom = ColorButton(color)
        self.custom.setFixedSize(24, 24)
        self.custom.colorChanged.connect(self.set_color)
        lay.addWidget(self.custom)
        lay.addStretch()
        self.set_color(color)

    def set_color(self, c):
        self.color = c
        for b in self.swatches:
            sel = b.property("c").lower() == c.lower()
            b.setStyleSheet(f"QPushButton {{ background: {b.property('c')}; border-radius: 12px;"
                            f" border: 2px solid {'white' if sel else 'transparent'}; padding: 0; }}")
        self.custom.color = c
        self.custom.setStyleSheet(f"QPushButton {{ background: {c}; border-radius: 12px; border: 2px dashed {T.MUTED}; padding: 0; }}")
        self.colorChanged.emit(c)


class Dot(QWidget):
    def __init__(self, color, size=10, parent=None):
        super().__init__(parent)
        self.c = QColor(color)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.c)
        p.drawEllipse(self.rect())


class EmptyState(QWidget):
    def __init__(self, icon: str, title: str, sub: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        i = label(icon)
        i.setStyleSheet(f"font-size: 34pt; color: {T.ACCENT_DARK};")
        i.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t = label(title, "H3")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s = label(sub, "Muted", wrap=True)
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(i)
        lay.addWidget(t)
        lay.addWidget(s)


# ---------- Notificaciones y sonido ----------
SOUNDS = [
    "/usr/share/sounds/freedesktop/stereo/complete.oga",
    "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
]


def play_sound(kind="complete"):
    play_file(Path(SOUNDS[1] if kind == "alarm" else SOUNDS[0]))


def play_file(path):
    path = str(path)
    if not Path(path).exists():
        return
    player = shutil.which("paplay") or shutil.which("pw-play") or shutil.which("canberra-gtk-play")
    if not player:
        return
    args = [player, path] if "canberra" not in player else [player, "-f", path]
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def notify(title, body="", urgency="normal"):
    exe = shutil.which("notify-send")
    if not exe:
        return
    icon = Path(__file__).resolve().parent.parent / "assets" / "tidepool.svg"
    args = [exe, "-a", "Tidepool", "-u", urgency]
    if icon.exists():
        args += ["-i", str(icon)]
    args += [title, body]
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
