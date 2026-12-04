"""Tema AMOLED rojo para Tidepool."""
from pathlib import Path

from PyQt6.QtGui import QColor, QPalette

ASSETS = (Path(__file__).resolve().parent.parent / "assets").as_posix()

BG = "#000000"          # negro puro AMOLED
SURFACE = "#0a0a0a"
SURFACE2 = "#121212"
SURFACE3 = "#1a1a1a"
BORDER = "#1f1f1f"
BORDER2 = "#2a2a2a"
TEXT = "#f2f2f2"
MUTED = "#8a8a8a"
DIM = "#555555"
ACCENT = "#ff1744"
ACCENT_HOVER = "#ff4569"
ACCENT_DARK = "#b2102f"
ACCENT_GLOW = "#40ff1744"
REST = "#1de9c0"        # el descanso se distingue del rojo de trabajo
REST_HOVER = "#64ffda"
REST_DARK = "#0b6e5c"
SUCCESS = "#ff5c7a"     # dentro de la paleta roja

PRIORITY_COLORS = {0: "#555555", 1: "#8a8a8a", 2: "#ff6d00", 3: "#ff1744"}
PRIORITY_NAMES = {0: "Baja", 1: "Normal", 2: "Alta", 3: "Urgente"}

PROJECT_COLORS = ["#ff1744", "#d50000", "#ff5252", "#ff6d00", "#c51162", "#f50057",
                  "#aa00ff", "#ff8a80", "#b71c1c", "#ffab00", "#e040fb", "#9e9e9e"]


def palette() -> QPalette:
    p = QPalette()
    c = QColor
    p.setColor(QPalette.ColorRole.Window, c(BG))
    p.setColor(QPalette.ColorRole.WindowText, c(TEXT))
    p.setColor(QPalette.ColorRole.Base, c(SURFACE))
    p.setColor(QPalette.ColorRole.AlternateBase, c(SURFACE2))
    p.setColor(QPalette.ColorRole.ToolTipBase, c(SURFACE2))
    p.setColor(QPalette.ColorRole.ToolTipText, c(TEXT))
    p.setColor(QPalette.ColorRole.Text, c(TEXT))
    p.setColor(QPalette.ColorRole.Button, c(SURFACE2))
    p.setColor(QPalette.ColorRole.ButtonText, c(TEXT))
    p.setColor(QPalette.ColorRole.BrightText, c(ACCENT))
    p.setColor(QPalette.ColorRole.Highlight, c(ACCENT))
    p.setColor(QPalette.ColorRole.HighlightedText, c("#ffffff"))
    p.setColor(QPalette.ColorRole.Link, c(ACCENT))
    p.setColor(QPalette.ColorRole.PlaceholderText, c(DIM))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, c(DIM))
    return p


QSS = f"""
* {{
    font-family: "Noto Sans", "Inter", sans-serif;
    font-size: 10pt;
    color: {TEXT};
    outline: none;
}}
QWidget {{ background: transparent; }}
QMainWindow, QDialog, QMessageBox, QColorDialog, QWidget#Root {{ background: {BG}; }}
QToolTip {{ background: {SURFACE2}; color: {TEXT}; border: 1px solid {ACCENT_DARK}; padding: 4px 8px; border-radius: 6px; }}

/* ---------- Sidebar ---------- */
QFrame#Sidebar {{ background: {BG}; border-right: 1px solid {BORDER}; }}
QLabel#Brand {{ font-size: 18pt; font-weight: 800; color: {ACCENT}; letter-spacing: 1px; }}
QLabel#BrandSub {{ color: {DIM}; font-size: 8pt; letter-spacing: 3px; }}
QPushButton#NavButton {{
    text-align: left; padding: 10px 14px; border: none; border-radius: 10px;
    color: {MUTED}; font-size: 10.5pt; font-weight: 600; background: transparent;
}}
QPushButton#NavButton:hover {{ background: {SURFACE2}; color: {TEXT}; }}
QPushButton#NavButton:checked {{ background: #1a0006; color: {ACCENT}; border-left: 3px solid {ACCENT}; }}
QLabel#MiniTimer {{ color: {ACCENT}; font-size: 14pt; font-weight: 700; font-family: "Noto Sans Mono", monospace; }}

/* ---------- Text ---------- */
QLabel#H1 {{ font-size: 20pt; font-weight: 800; }}
QLabel#H2 {{ font-size: 13pt; font-weight: 700; }}
QLabel#H3 {{ font-size: 11pt; font-weight: 700; color: {TEXT}; }}
QLabel#Muted {{ color: {MUTED}; }}
QLabel#Dim {{ color: {DIM}; font-size: 9pt; }}
QLabel#Accent {{ color: {ACCENT}; font-weight: 700; }}
QLabel#StatValue {{ font-size: 22pt; font-weight: 800; color: {TEXT}; }}
QLabel#StatLabel {{ color: {MUTED}; font-size: 9pt; letter-spacing: 1px; }}

/* ---------- Cards ---------- */
QFrame#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#Card:hover {{ border: 1px solid {BORDER2}; }}
QFrame#AccentCard {{ background: #0d0003; border: 1px solid {ACCENT_DARK}; border-radius: 14px; }}
QFrame#ProjectCard {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#ProjectCard:hover {{ border: 1px solid {ACCENT}; background: #0d0003; }}
QFrame#ProjectCard[selected="true"] {{ border: 1px solid {ACCENT}; background: #14000500; }}
QFrame#Separator {{ background: {BORDER}; max-height: 1px; min-height: 1px; }}

/* ---------- Buttons ---------- */
QPushButton {{
    background: {SURFACE2}; border: 1px solid {BORDER2}; border-radius: 9px;
    padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {ACCENT}; color: #ffffff; }}
QPushButton:pressed {{ background: {SURFACE3}; }}
QPushButton:disabled {{ color: {DIM}; border-color: {BORDER}; }}
QPushButton#Primary {{ background: {ACCENT}; border: 1px solid {ACCENT}; color: #ffffff; }}
QPushButton#Primary:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#Primary:pressed {{ background: {ACCENT_DARK}; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; color: {MUTED}; }}
QPushButton#Ghost:hover {{ color: {ACCENT}; border-color: {BORDER2}; }}
QPushButton#Danger {{ background: transparent; border: 1px solid {ACCENT_DARK}; color: {ACCENT}; }}
QPushButton#Danger:hover {{ background: {ACCENT_DARK}; color: #ffffff; }}
QPushButton#Chip {{ padding: 4px 12px; border-radius: 13px; font-size: 9pt; background: {SURFACE2}; color: {MUTED}; }}
QPushButton#Chip:checked {{ background: #1a0006; color: {ACCENT}; border-color: {ACCENT}; }}
QPushButton#BigRound {{
    background: {ACCENT}; border: none; border-radius: 36px; color: white;
    font-size: 18pt; font-weight: 800; padding: 0; min-width: 72px; min-height: 72px; max-width: 72px; max-height: 72px;
}}
QPushButton#BigRound:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#Round {{
    background: {SURFACE2}; border: 1px solid {BORDER2}; border-radius: 22px;
    padding: 0; min-width: 44px; min-height: 44px; max-width: 44px; max-height: 44px; font-size: 15pt;
}}
QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 4px; color: {MUTED}; }}
QToolButton:hover {{ background: {SURFACE2}; color: {ACCENT}; }}

/* ---------- Inputs ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit, QComboBox {{
    background: {SURFACE}; border: 1px solid {BORDER2}; border-radius: 8px; padding: 6px 9px;
    selection-background-color: {ACCENT}; selection-color: white;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDateEdit:focus,
QTimeEdit:focus, QDateTimeEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QLineEdit#QuickAdd {{ padding: 10px 14px; font-size: 11pt; border-radius: 11px; background: {SURFACE}; }}
QLineEdit#Search {{ border-radius: 16px; padding: 6px 14px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE2}; border: 1px solid {BORDER2}; selection-background-color: {ACCENT}; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 9px; border: 2px solid {DIM}; background: transparent; }}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: none; }}

/* ---------- Lists / trees ---------- */
QTreeWidget, QListWidget, QTableWidget {{
    background: {BG}; border: none; alternate-background-color: {SURFACE};
}}
QTreeWidget::item, QListWidget::item {{ padding: 6px 4px; border-radius: 8px; margin: 1px 0; }}
QTreeWidget::item:hover, QListWidget::item:hover {{ background: {SURFACE2}; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: #1a0006; color: {TEXT}; }}
QTreeWidget::item {{ border-radius: 0; }}
QTreeWidget::indicator, QListWidget::indicator {{
    width: 16px; height: 16px; border-radius: 9px; border: 2px solid {DIM}; background: transparent;
}}
QTreeWidget::indicator:hover, QListWidget::indicator:hover {{ border-color: {ACCENT}; }}
QTreeWidget::indicator:checked, QListWidget::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
QTreeWidget::branch {{ background: transparent; }}
QTreeWidget::branch:selected {{ background: #1a0006; }}
QTreeWidget::branch:has-children:closed {{ image: url({ASSETS}/branch-closed.svg); }}
QTreeWidget::branch:has-children:open {{ image: url({ASSETS}/branch-open.svg); }}
QHeaderView::section {{ background: {BG}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER}; padding: 6px; }}
QListWidget#SideList::item {{ padding: 8px 10px; }}

/* ---------- Scrollbars ---------- */
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDER2}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT_DARK}; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDER2}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- Misc ---------- */
QProgressBar {{ background: {SURFACE3}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QMenu {{ background: {SURFACE2}; border: 1px solid {BORDER2}; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT}; color: white; }}
QMenu::separator {{ height: 1px; background: {BORDER2}; margin: 4px 8px; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 16px; border-bottom: 2px solid transparent; font-weight: 600; }}
QTabBar::tab:selected {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; }}
QSplitter::handle {{ background: transparent; }}
QSplitter::handle:hover {{ background: {BORDER2}; }}
QCalendarWidget QWidget {{ alternate-background-color: {SURFACE}; }}
QCalendarWidget QAbstractItemView:enabled {{ background: {SURFACE}; color: {TEXT}; selection-background-color: {ACCENT}; selection-color: white; }}
QCalendarWidget QToolButton {{ color: {TEXT}; font-weight: 700; }}
QCalendarWidget #qt_calendar_navigationbar {{ background: {SURFACE2}; }}
QSlider::groove:horizontal {{ height: 4px; background: {SURFACE3}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; margin: -5px 0; border-radius: 7px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QMessageBox {{ background: {BG}; }}
"""

# Capa de cristal sobre el fondo al 72 %; los diálogos y menús siguen legibles.
QSS += """
QMainWindow, QWidget#Root { background: transparent; }
QFrame#Sidebar, QFrame#RightPanel, QFrame#TopBar { background: transparent; }
QFrame#Card, QFrame#ProjectCard, QFrame#Bubble { background: rgba(255,255,255,10); }
QTreeWidget, QListWidget, QTreeView, QListView, QTableView { background: transparent; alternate-background-color: rgba(255,255,255,10); }
QHeaderView, QHeaderView::section, QTableCornerButton::section { background: transparent; }
"""


def phase_style(resting: bool) -> dict:
    """Colores y textos que identifican de un vistazo el modo actual."""
    if resting:
        return dict(color=REST, hover=REST_HOVER, dark=REST_DARK, tint="#04211c", on="#00201a",
                    icon="☕", name="MODO DESCANSO", hint="Suelta la pantalla, respira y recupera energía.")
    return dict(color=ACCENT, hover=ACCENT_HOVER, dark=ACCENT_DARK, tint="#26030a", on="#ffffff",
                icon="🔥", name="MODO TRABAJO", hint="Concéntrate en una sola cosa.")
