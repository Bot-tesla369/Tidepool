"""Contenedores que mantienen el contenido accesible sin imponer tamaño a KWin."""
from __future__ import annotations

from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QFrame, QScrollArea, QStackedWidget, QWidget


class SidePanelController(QObject):
    """Visibilidad y ancho persistentes del segundo panel de un separador."""

    def __init__(self, splitter, toggle, db, key, default_width=280):
        super().__init__(splitter)
        self.splitter, self.toggle_button = splitter, toggle
        self.side = splitter.widget(1)
        self.db, self.key = db, key
        self.width = db.get_int(key + "_width", default_width)
        self.expanded = db.get(key + "_visible") != "0"
        self.available = True
        splitter.setCollapsible(0, False)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setHandleWidth(10)
        splitter.handle(1).setToolTip("Arrastra para ajustar el panel; llévalo al borde para plegarlo")
        toggle.setCheckable(True)
        splitter.splitterMoved.connect(self._moved)
        self._apply()

    def _apply(self):
        visible = self.expanded and self.available
        self.side.setVisible(visible)
        self.toggle_button.setEnabled(self.available)
        self.toggle_button.setChecked(visible)
        if visible:
            total = max(1, self.splitter.width() - self.splitter.handleWidth())
            self.splitter.setSizes([max(1, total - self.width), self.width])

    def set_available(self, available):
        if self.available != available:
            self.available = available
            self._apply()

    def toggle(self):
        if not self.available:
            return
        if self.expanded:
            self._remember_width()
        self.expanded = not self.expanded
        self.db.set(self.key + "_visible", int(self.expanded))
        self._apply()

    def _remember_width(self):
        size = self.splitter.sizes()[1]
        if size > 0:
            self.width = size
            self.db.set(self.key + "_width", size)

    def _moved(self, *_):
        if not self.available:
            return
        self.expanded = self.splitter.sizes()[1] > 0
        self._remember_width()
        self.db.set(self.key + "_visible", int(self.expanded))
        # Al plegar con el ratón, el botón sigue permitiendo recuperarlo.
        self.side.setVisible(self.expanded)
        self.toggle_button.setChecked(self.expanded)


def scrollable(content: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setMinimumSize(0, 0)
    area.setWidget(content)
    return area


class ScrollStack(QStackedWidget):
    """Páginas desplazables conservando la API de navegación de QStackedWidget.

    Los mínimos de formularios y tablas quedan dentro del viewport. Una página
    grande u oculta no amplía la ventana ni invade los otros mosaicos.
    """

    def addWidget(self, page: QWidget) -> int:
        return super().addWidget(scrollable(page))

    def widget(self, index: int) -> QWidget | None:
        area = super().widget(index)
        return area.widget() if area is not None else None

    def currentWidget(self) -> QWidget | None:
        return self.widget(self.currentIndex())

    def indexOf(self, page: QWidget) -> int:
        return next((i for i in range(self.count()) if self.widget(i) is page), -1)

    def setCurrentWidget(self, page: QWidget) -> None:
        index = self.indexOf(page)
        if index >= 0:
            self.setCurrentIndex(index)
