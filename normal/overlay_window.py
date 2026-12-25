import math
import os
import random
import re
import shutil
import uuid
from typing import Optional
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal, QRect
from PySide6.QtGui import (
    QPixmapCache,
    QImage,
    QColor,
    QFont,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QShortcut,
    QTextCursor,
    QCursor,
)
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGraphicsPathItem,
    QGraphicsProxyWidget,
    QGraphicsScene,
    QGraphicsView,
    QGraphicsItem,
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QListWidget,
    QMessageBox,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from board_items import NOTE_PALETTES, STROKE_COLORS, PhotoItem, PostItItem, StringConnectorItem
from config import BoardConfig
from storage import BoardStorage


class NoteEditorDialog(QDialog):
    def __init__(self, title: str, body: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Editar Post-it")
        self.setModal(True)
        self.resize(380, 260)
        self.setStyleSheet(
            """
            QDialog { background-color: #16161A; color: #EAEAEA; }
            QLineEdit, QPlainTextEdit {
                background-color: #0F0F13;
                color: #F3F4F6;
                border: 1px solid #2D2D37;
                padding: 6px;
                font-family: Consolas;
                font-size: 10pt;
            }
            QPushButton {
                background-color: #262630;
                color: #EAEAEA;
                border: none;
                padding: 6px 14px;
            }
            QPushButton:hover { background-color: #363644; }
            """
        )
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_input = QLineEdit(title)
        self.body_input = QPlainTextEdit(body)
        form.addRow("Título:", self.title_input)
        form.addRow("Nota:", self.body_input)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[str, str]:
        return self.title_input.text().strip(), self.body_input.toPlainText()


class InvestigationScene(QGraphicsScene):
    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor("#1D1713"))

        # Textura pontilhada de cortiça/quadro escuro
        # Muito afastado os pontos somem; não vale desenhar milhares deles
        if painter.worldTransform().m11() < 0.5:
            return
        step = 36
        left = math.floor(rect.left() / step) * step
        top = math.floor(rect.top() / step) * step

        painter.setPen(QPen(QColor(255, 235, 205, 18), 1.2))
        x = left
        while x <= rect.right():
            y = top
            while y <= rect.bottom():
                painter.drawPoint(QPointF(x, y))
                y += step
            x += step

        # Vinheta fixa no centro da cena (não estica com o rect sujo)
        bounds = self.sceneRect()
        if bounds.isEmpty():
            bounds = rect
        center = bounds.center()
        radius = max(bounds.width(), bounds.height()) * 0.55
        if radius > 0:
            grad = QRadialGradient(center, radius)
            grad.setColorAt(0.0, QColor(0, 0, 0, 0))
            grad.setColorAt(1.0, QColor(0, 0, 0, 110))
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(grad)
            painter.drawRect(rect)
            painter.restore()


class BoardView(QGraphicsView):
    def _accepts(self, mime) -> bool:
        return mime.hasImage() or any(u.isLocalFile() for u in mime.urls())

    def dragEnterEvent(self, event) -> None:
        if self._accepts(event.mimeData()):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if self._accepts(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.owner.add_photos_from_mime(
            event.mimeData(), self.mapToScene(event.position().toPoint())
        )
        event.acceptProposedAction()

    def __init__(self, scene: QGraphicsScene, owner: "UmbraBoardWindow"):
        super().__init__(scene)
        self.owner = owner
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)

        self._drawing_stroke = False
        self._current_stroke_points: list[tuple[float, float]] = []
        self._current_stroke_item: Optional[QGraphicsPathItem] = None
        self._panning = False
        self._pan_moved = False
        self._pan_last_pos = QPointF()
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

        self._eraser_radius = 24.0
        self._hover_scene_pos: Optional[QPointF] = None
        self.setMouseTracking(True)

        self._cutting_gesture = False
        self._cut_trail: list[QPointF] = []

    @staticmethod
    def build_stroke_path(points: list[tuple[float, float]]) -> QPainterPath:
        path = QPainterPath()
        if not points:
            return path
        path.moveTo(QPointF(points[0][0], points[0][1]))
        for x, y in points[1:]:
            path.lineTo(QPointF(x, y))
        return path

    def _cut_wires_along(self, p1: QPointF, p2: QPointF) -> None:
        scene = self.scene()
        if scene is None:
            return
        for item in list(scene.items()):
            if isinstance(item, StringConnectorItem):
                if item._cut_state is not None or item._cutting_done:
                    continue
                if item.hits_segment(p1, p2):
                    item.trigger_cut(p2)

    def mousePressEvent(self, event) -> None:
        scene_pos = self.mapToScene(event.position().toPoint())

        if (
            event.button() == Qt.MouseButton.LeftButton
            and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            and self.owner.mode != "erase"
        ):
            self._cutting_gesture = True
            self._cut_trail = [scene_pos]
            self._cut_wires_along(scene_pos, scene_pos)
            self.setCursor(Qt.CursorShape.CrossCursor)
            self.viewport().update()
            event.accept()
            return

        # Pan: botão direito no quadro vazio, ou botão do meio em qualquer lugar
        button = event.button()
        if button == Qt.MouseButton.MiddleButton or (
            button == Qt.MouseButton.RightButton
            and self._find_interactive_item(scene_pos) is None
        ):
            self._panning = True
            self._pan_moved = False
            self._pan_button = button
            self._pan_origin = self._pan_last_pos = event.position().toPoint()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        mode = self.owner.mode
        if event.button() == Qt.MouseButton.LeftButton:
            if mode == "draw":
                if self._current_stroke_item is not None:
                    self.scene().removeItem(self._current_stroke_item)
                    self._current_stroke_item = None

                self._drawing_stroke = True
                start = (round(scene_pos.x(), 1), round(scene_pos.y(), 1))
                self._current_stroke_points = [start]

                item = self.owner._make_stroke_item(
                    self._current_stroke_points, self.owner.stroke_color
                )
                self._current_stroke_item = item
                return

            if mode == "erase":
                self.owner.erase_strokes_near(scene_pos)
                return

            if mode == "connect":
                # O fio pode estar por cima: procura o post-it mais alto no ponto
                note = next(
                    (n for i in self.scene().items(scene_pos) if (n := self._parent_note(i))),
                    None,
                )
                if note is not None:
                    self.owner.handle_connect_click(note)
                    return

        if event.button() == Qt.MouseButton.LeftButton and mode == "select":
            item = self._find_interactive_item(scene_pos)
            if item is None and getattr(self.owner, "_active_editor_proxy", None) is not None:
                self.owner._commit_inline_edit(force=True)
        super().mousePressEvent(event)

    def _find_interactive_item(self, scene_pos: QPointF):
        for item in self.scene().items(
            scene_pos,
            Qt.ItemSelectionMode.IntersectsItemShape,
            Qt.SortOrder.DescendingOrder,
            self.transform(),
        ):
            if isinstance(item, (PostItItem, StringConnectorItem)):
                return item
            note = self._parent_note(item)
            if note is not None:
                return note
        return None

    def mouseMoveEvent(self, event) -> None:
        scene_pos = self.mapToScene(event.position().toPoint())
        self._hover_scene_pos = scene_pos

        if self._cutting_gesture:
            prev = self._cut_trail[-1] if self._cut_trail else scene_pos
            self._cut_trail.append(scene_pos)
            if len(self._cut_trail) > 40:
                self._cut_trail.pop(0)
            self._cut_wires_along(prev, scene_pos)
            self.viewport().update()
            event.accept()
            return

        if self.owner.mode == "erase":
            self.viewport().update()

        if self._panning:
            pos = event.position().toPoint()
            # Distância desde o clique (não entre eventos), senão arraste lento vira clique
            if not self._pan_moved and (pos - self._pan_origin).manhattanLength() > 4:
                self._pan_moved = True
            if self._pan_moved:
                delta = pos - self._pan_last_pos
                self._pan_last_pos = pos
                h_bar = self.horizontalScrollBar()
                v_bar = self.verticalScrollBar()
                h_bar.setValue(h_bar.value() - delta.x())
                v_bar.setValue(v_bar.value() - delta.y())
                self.owner.ensure_infinite_rect(self.mapToScene(self.viewport().rect()).boundingRect())
            event.accept()
            return

        if self._drawing_stroke and self._current_stroke_item is not None:
            pt = (round(scene_pos.x(), 1), round(scene_pos.y(), 1))
            if not self._current_stroke_points or self._current_stroke_points[-1] != pt:
                self._current_stroke_points.append(pt)
                self._current_stroke_item.setPath(self.build_stroke_path(self._current_stroke_points))
            return

        if self.owner.mode == "erase" and (event.buttons() & Qt.MouseButton.LeftButton):
            self.owner.erase_strokes_near(scene_pos)
            return

        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_scene_pos = None
        if self._cutting_gesture:
            self._cutting_gesture = False
            self._cut_trail.clear()
        self.viewport().update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        if self.viewport().width() <= 0 or self.viewport().height() <= 0:
            return
        super().paintEvent(event)

    def drawForeground(self, painter: QPainter, rect) -> None:
        super().drawForeground(painter, rect)

        if self._cutting_gesture and len(self._cut_trail) >= 2:
            painter.save()
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                pen = QPen(QColor("#EF4444"), 2.4, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
                painter.setPen(pen)
                for i in range(len(self._cut_trail) - 1):
                    painter.drawLine(self._cut_trail[i], self._cut_trail[i + 1])
            finally:
                painter.restore()

        if getattr(self.owner, "mode", None) != "erase":
            return
        hover_pos = getattr(self, "_hover_scene_pos", None)
        if hover_pos is None:
            return

        radius = float(getattr(self, "_eraser_radius", 24.0))
        painter.save()
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(255, 255, 255, 200), 1.4, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            painter.setPen(pen)
            painter.setBrush(QColor(225, 29, 72, 28))
            painter.drawEllipse(hover_pos, radius, radius)
        finally:
            painter.restore()

    def mouseReleaseEvent(self, event) -> None:
        if self._cutting_gesture and event.button() == Qt.MouseButton.LeftButton:
            self._cutting_gesture = False
            self._cut_trail.clear()
            self.setCursor(
                Qt.CursorShape.CrossCursor if self.owner.mode == "draw" else Qt.CursorShape.ArrowCursor
            )
            self.viewport().update()
            event.accept()
            return

        if self._panning and event.button() == self._pan_button:
            was_drag = self._pan_moved
            scene_pos = self.mapToScene(event.position().toPoint())
            self._panning = False
            self._pan_moved = False
            self.setCursor(
                Qt.CursorShape.CrossCursor if self.owner.mode == "draw" else Qt.CursorShape.ArrowCursor
            )
            if not was_drag and event.button() == Qt.MouseButton.RightButton:
                self.owner.show_canvas_context_menu(event.globalPosition().toPoint(), scene_pos)
            return

        if self._drawing_stroke and event.button() == Qt.MouseButton.LeftButton:
            self._drawing_stroke = False
            if self._current_stroke_item is not None and len(self._current_stroke_points) > 1:
                self._current_stroke_item.setPath(self.build_stroke_path(self._current_stroke_points))
                self.owner.register_stroke(self._current_stroke_points, self._current_stroke_item)
            elif self._current_stroke_item is not None:
                self.scene().removeItem(self._current_stroke_item)
            self._current_stroke_item = None
            self._current_stroke_points = []
            return

        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        if self.owner.mode == "erase" and (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            delta = 4.0 if event.angleDelta().y() > 0 else -4.0
            self._eraser_radius = max(8.0, min(90.0, self._eraser_radius + delta))
            self.viewport().update()
            self.owner.status_lbl.setText(f"Borracha: {int(self._eraser_radius)}px")
            return

        factor = 1.12 if event.angleDelta().y() > 0 else 1 / 1.12
        self.scale(factor, factor)
        self.owner.schedule_save()

    @staticmethod
    def _parent_note(item) -> Optional[PostItItem]:
        cur = item
        while cur is not None:
            if isinstance(cur, PostItItem):
                return cur
            cur = cur.parentItem()
        return None

class UmbraBoardWindow(QWidget):
    quit_requested = Signal()

    def __init__(self, config: BoardConfig, storage: BoardStorage):
        super().__init__()
        self.config = config
        self.storage = storage
        self.mode = "select"  # select | draw | erase | connect
        self.stroke_color = "red"
        self._order = 0
        self._drop_target: Optional[PostItItem] = None
        self._drop_armed = False
        self._hold_pos = QPoint()
        self._moving_group = False
        self._connect_source: Optional[PostItItem] = None
        self._is_pinned = False
        self._drag_offset: Optional[QPointF] = None
        self._resizing = False
        self._resize_start_pos = QPointF()
        self._resize_start_size = (config.default_width, config.default_height)

        self._notes: dict[int, PostItItem] = {}
        self._links: list[StringConnectorItem] = []
        self._strokes: list[tuple[list[tuple[float, float]], QGraphicsPathItem]] = []
        self._next_id = 1

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(self.config.debounce_ms)
        self._save_timer.timeout.connect(self.save_now)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setInterval(600)
        self._hold_timer.timeout.connect(self._arm_drop)

        self._wire_timer = QTimer(self)
        self._wire_timer.setInterval(16)
        self._wire_timer.timeout.connect(self._step_wire_physics)

        QPixmapCache.setCacheLimit(256 * 1024)  # KB
        self._setup_window()
        self._dialog_open = False
        self._restore_last_board()
        self._build_ui()
        self._load_board_data()
        self._bind_shortcuts()

        self._normal_geometry = None

    def _setup_window(self) -> None:
        self.setWindowTitle("Umbra Board")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.resize(self.config.default_width, self.config.default_height)
        self.setMinimumSize(self.config.min_width, self.config.min_height)

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(1, 1, 1, 1)
        root_layout.setSpacing(0)
        self.setStyleSheet("QWidget { background-color: #141312; color: #EAEAEA; }")

        # Barra superior flutuante
        topbar = QWidget()
        self.topbar = topbar
        topbar.setFixedHeight(38)
        topbar.setStyleSheet("background-color: #1A1918; border-bottom: 1px solid #2D2A27;")
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(10, 4, 10, 4)
        top_layout.setSpacing(6)

        title = QLabel("UMBRA")
        title.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        title.setStyleSheet("color: #E5A93C;")
        top_layout.addWidget(title)

        self.btn_panel = self._make_btn("☰", self.toggle_panel)
        self.btn_select = self._make_btn("Mover", lambda: self.set_mode("select"))
        self.btn_add = self._make_btn("+ Post-it", self.add_note)
        self.btn_connect = self._make_btn("Conectar", lambda: self.toggle_mode("connect"))
        self.btn_draw = self._make_btn("Riscar", lambda: self.toggle_mode("draw"))
        self.btn_erase = self._make_btn("Borracha", lambda: self.toggle_mode("erase"))
        for btn in (self.btn_panel, self.btn_select, self.btn_add, self.btn_connect, self.btn_draw, self.btn_erase):
            top_layout.addWidget(btn)

        top_layout.addStretch()

        self.status_lbl = QLabel("Salvo")
        self.status_lbl.setFont(QFont("Consolas", 8))
        self.status_lbl.setStyleSheet("color: #6EE7B7;")
        top_layout.addWidget(self.status_lbl)

        self.btn_quit = self._make_btn("Sair", self.quit_requested.emit)
        top_layout.addWidget(self.btn_quit)

        root_layout.addWidget(topbar)

        # Cena investigativa
        self.scene = InvestigationScene(self)
        self.scene.setSceneRect(-50000, -50000, 100000, 100000)
        self.scene.setItemIndexMethod(QGraphicsScene.ItemIndexMethod.NoIndex)
        self.view = BoardView(self.scene, self)
        self.view.setAcceptDrops(True)
        body = QHBoxLayout()
        body.setSpacing(0)
        body.addWidget(self._build_panel())
        body.addWidget(self.view)
        root_layout.addLayout(body)

        # Rodapé com alça de redimensionar
        footer = QWidget()
        footer.setFixedHeight(16)
        footer.setStyleSheet("background-color: #161514;")
        foot_layout = QHBoxLayout(footer)
        foot_layout.setContentsMargins(0, 0, 6, 0)
        foot_layout.addStretch()
        self.grip_lbl = QLabel("◢")
        self.grip_lbl.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.grip_lbl.setStyleSheet("color: #71717A; font-size: 10px;")
        foot_layout.addWidget(self.grip_lbl)
        root_layout.addWidget(footer)

        topbar.mousePressEvent = self._topbar_press
        topbar.mouseMoveEvent = self._topbar_move
        topbar.mouseDoubleClickEvent = self._topbar_double_click
        self.grip_lbl.mousePressEvent = self._grip_press
        self.grip_lbl.mouseMoveEvent = self._grip_move

        self._refresh_mode_buttons()

    def wake_wire_physics(self) -> None:
        if not self._wire_timer.isActive():
            self._wire_timer.start()

    def _step_wire_physics(self) -> None:
        any_active = False
        for link in list(self._links):
            if link.step_physics(0.016):
                any_active = True
        if not any_active:
            self._wire_timer.stop()

    def ensure_infinite_rect(self, visible_rect: QRectF) -> None:
        current = self.scene.sceneRect()
        margin = 10000.0
        expanded = QRectF(current)
        changed = False
        if visible_rect.left() - margin < expanded.left():
            expanded.setLeft(visible_rect.left() - margin)
            changed = True
        if visible_rect.right() + margin > expanded.right():
            expanded.setRight(visible_rect.right() + margin)
            changed = True
        if visible_rect.top() - margin < expanded.top():
            expanded.setTop(visible_rect.top() - margin)
            changed = True
        if visible_rect.bottom() + margin > expanded.bottom():
            expanded.setBottom(visible_rect.bottom() + margin)
            changed = True
        if changed:
            self.scene.setSceneRect(expanded)

    def center_board_view(self) -> None:
        self.view.resetTransform()
        self.view.centerOn(0, 0)
        self.schedule_save()

    def add_note_at(self, pos: QPointF) -> None:
        note_id = self._next_id
        self._next_id += 1
        self._create_note_item(
            {
                "id": note_id,
                "x": pos.x() - 115,
                "y": pos.y() - 80,
                "w": 230,
                "h": 160,
                "color": "yellow",
                "title": f"PISTA {note_id:02d}",
                "body": "",
            }
        )
        self.set_mode("select")
        self.schedule_save()

    def show_canvas_context_menu(self, global_pos, scene_pos: QPointF) -> None:
        from PySide6.QtWidgets import QMenu
        menu = QMenu(self)
        add_here = menu.addAction("Novo post-it aqui")
        center_act = menu.addAction("Voltar ao centro (0, 0)")
        chosen = menu.exec(global_pos)
        if chosen == add_here:
            self.add_note_at(scene_pos)
        elif chosen == center_act:
            self.center_board_view()

    def _make_btn(self, text: str, slot) -> QPushButton:
        btn = QPushButton(text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setFont(QFont("Consolas", 8))
        btn.setStyleSheet(
            """
            QPushButton {
                background-color: #252321;
                color: #D4D4D8;
                border: 1px solid #35322F;
                padding: 4px 8px;
            }
            QPushButton:hover { background-color: #33302D; color: #FFFFFF; }
            """
        )
        btn.clicked.connect(slot)
        return btn

    def _refresh_mode_buttons(self) -> None:
        mapping = {
            "select": self.btn_select,
            "connect": self.btn_connect,
            "draw": self.btn_draw,
            "erase": self.btn_erase,
        }
        for key, btn in mapping.items():
            active = self.mode == key
            btn.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: {"#7F1D1D" if active else "#252321"};
                    color: {"#FFFFFF" if active else "#D4D4D8"};
                    border: 1px solid {"#EF4444" if active else "#35322F"};
                    padding: 4px 8px;
                }}
                """
            )

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self._connect_source = None
        self._refresh_mode_buttons()
        if mode == "draw":
            self.view.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.view.setCursor(Qt.CursorShape.ArrowCursor)

    def _bind_shortcuts(self) -> None:
        keys = {
            "A": lambda: self.set_mode("select"),
            "N": self.add_note,
            "I": self.choose_image,
            "Ctrl+V": self.paste_image,
            "Delete": self.delete_selected,
            "Backspace": self.delete_selected,
            "C": lambda: self.toggle_mode("connect"),
            "D": lambda: self.toggle_mode("draw"),
            "B": lambda: self.toggle_mode("erase"),
            "Ctrl+Z": self.undo_stroke,
            "Home": self.center_board_view,
            "P": self.toggle_pin,
            "F": self.toggle_maximize,
            "H": self.show_help,
            "Tab": self.toggle_panel,
            "Escape": self._on_escape,
        }
        for number, color in enumerate(STROKE_COLORS, start=1):
            keys[str(number)] = lambda c=color: self.set_stroke_color(c)

        self._shortcuts = []
        for key, slot in keys.items():
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(slot)
            self._shortcuts.append(shortcut)

    def _set_shortcuts_enabled(self, enabled: bool) -> None:
        for shortcut in self._shortcuts:
            shortcut.setEnabled(enabled)

    def _on_escape(self) -> None:
        if self.mode != "select":
            self.set_mode("select")
        else:
            self.hide_overlay()

    def _topbar_press(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._drag_from_maximized = self.isMaximized()
            event.accept()

    def _topbar_move(self, event) -> None:
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        drag_pos = getattr(self, "_drag_pos", None)
        if drag_pos is None:
            return

        global_pos = event.globalPosition().toPoint()

        if getattr(self, "_drag_from_maximized", False) and self.isMaximized():
            anchor_scene_pos = self.view.mapToScene(self.view.viewport().rect().center())

            target_rect = self._normal_geometry
            if target_rect is None:
                avail = self.screen().availableGeometry() if self.screen() else self.geometry()
                target_rect = QRect(0, 0, min(1280, avail.width()), min(820, avail.height()))

            # Mantém o cursor proporcionalmente na barra superior ao restaurar
            ratio_x = max(0.05, min(0.95, event.position().x() / max(1, self.width())))
            new_x = global_pos.x() - int(target_rect.width() * ratio_x)
            new_y = global_pos.y() - int(event.position().y())

            self._drag_from_maximized = False
            self.showNormal()
            self.setGeometry(new_x, new_y, target_rect.width(), target_rect.height())
            self._drag_pos = global_pos - self.frameGeometry().topLeft()

            QTimer.singleShot(0, lambda pos=anchor_scene_pos: self.view.centerOn(pos))
            return

        self.move(global_pos - drag_pos)

    def _grip_press(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.isMaximized():
                return
            self._grip_start_global = event.globalPosition().toPoint()
            self._grip_start_rect = self.geometry()
            event.accept()

    def _grip_move(self, event) -> None:
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            return
        if self.isMaximized():
            return
        start_global = getattr(self, "_grip_start_global", None)
        start_rect = getattr(self, "_grip_start_rect", None)
        if start_global is None or start_rect is None:
            self._grip_start_global = event.globalPosition().toPoint()
            self._grip_start_rect = self.geometry()
            return

        delta = event.globalPosition().toPoint() - start_global
        new_w = max(self.minimumWidth(), start_rect.width() + delta.x())
        new_h = max(self.minimumHeight(), start_rect.height() + delta.y())
        if new_w != self.width() or new_h != self.height():
            self.resize(new_w, new_h)

    def toggle_pin(self) -> None:
        self._is_pinned = not self._is_pinned
        self.btn_pin.setText("Fixado  [P]" if self._is_pinned else "Fixar  [P]")

    def center_on_screen(self) -> None:
        screen = self.screen() or self.app_screen_fallback()
        if not screen:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + (geo.height() - self.height()) // 2
        self.move(x, y)

    def app_screen_fallback(self):
        from PySide6.QtWidgets import QApplication
        return QApplication.primaryScreen()

    def show_overlay(self) -> None:
        if not self.isVisible():
            self.center_on_screen()
        self.show()
        self.raise_()
        self.activateWindow()

    def hide_overlay(self) -> None:
        self._save_timer.stop()
        self._wire_timer.stop()
        self.save_now()
        self.hide()

    def toggle_overlay(self) -> None:
        if self.isVisible():
            self.hide_overlay()
        else:
            self.show_overlay()

    def add_photo(self, image: QImage, pos: QPointF | None = None) -> None:
        if image.isNull():
            return
        if pos is None:
            pos = self.view.mapToScene(self.view.viewport().rect().center())
        if max(image.width(), image.height()) > 1600:
            image = image.scaled(
                1600, 1600,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        folder = os.path.join(self.storage.board_dir, "images")
        os.makedirs(folder, exist_ok=True)
        name = f"{uuid.uuid4().hex}.png"
        if not image.save(os.path.join(folder, name)):
            return
        # Largura inicial: no máximo 320 (ou menos para fotos muito altas)
        width = max(120.0, min(320.0, 320.0 * image.width() / image.height()))
        w, h = PhotoItem.size_for(image.width(), image.height(), round(width, 1))
        note_id = self._next_id
        self._next_id += 1
        self._create_note_item(
            {
                "id": note_id, "type": "photo", "image": name,
                "x": pos.x() - w / 2, "y": pos.y() - h / 2, "w": w, "h": h,
                "angle": random.choice((-1, 1)) * random.uniform(2.0, 6.0),
                "title": "", "body": "",
            }
        )
        self.set_mode("select")
        self.schedule_save()

    def add_photos_from_mime(self, mime, pos: QPointF | None = None) -> None:
        paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        if paths:
            for i, path in enumerate(paths):
                shifted = None if pos is None else pos + QPointF(i * 30, i * 30)
                self.add_photo(QImage(path), shifted)
        elif mime.hasImage():
            self.add_photo(QImage(mime.imageData()), pos)

    def paste_image(self) -> None:
        cursor = self.view.viewport().mapFromGlobal(QCursor.pos())
        inside = self.view.viewport().rect().contains(cursor)
        self.add_photos_from_mime(
            QApplication.clipboard().mimeData(),
            self.view.mapToScene(cursor) if inside else None,
        )

    def choose_image(self) -> None:
        self._dialog_open = True  # não esconder a janela enquanto escolhe
        try:
            paths, _ = QFileDialog.getOpenFileNames(
                self, "Adicionar imagem", "", "Imagens (*.png *.jpg *.jpeg *.bmp *.webp *.gif)"
            )
        finally:
            self._dialog_open = False
        for path in paths:
            self.add_photo(QImage(path))

    def delete_selected(self) -> None:
        for item in list(self.scene.selectedItems()):
            if isinstance(item, PostItItem):
                self._delete_note(item)

    def add_note(self) -> None:
        note_id = self._next_id
        self._next_id += 1
        center = self.view.mapToScene(self.view.viewport().rect().center())
        offset = (note_id % 5) * 24
        self._create_note_item(
            {
                "id": note_id,
                "x": center.x() - 115 + offset,
                "y": center.y() - 80 + offset,
                "w": 230,
                "h": 160,
                "color": "yellow",
                "title": f"PISTA {note_id:02d}",
                "body": "",
            }
        )
        self.set_mode("select")
        self.schedule_save()

    def _create_note_item(self, data: dict) -> PostItItem:
        item_class, extra = PostItItem, {}
        if data.get("type") == "photo":
            item_class = PhotoItem
            extra = {
                "image_path": os.path.join(
                    self.storage.board_dir, "images", str(data.get("image", ""))
                ),
                "angle": float(data.get("angle", 0)),
            }
        note = item_class(
            **extra,
            note_id=int(data["id"]),
            x=float(data.get("x", 0)),
            y=float(data.get("y", 0)),
            w=float(data.get("w", 230)),
            h=float(data.get("h", 160)),
            color_key=str(data.get("color", "yellow")),
            title=str(data.get("title", "NOTA")),
            body=str(data.get("body", "")),
            on_moved=self._on_note_moved,
            on_edit_requested=self._edit_note,
            on_connect_requested=self._start_connect_from_note,
            on_delete_requested=self._delete_note,
            on_changed=self.schedule_save,
        )
        note.layer = int(data.get("layer", 0))
        note.group = data.get("group")
        note.on_pressed = self._bring_to_front
        note.on_drag = self._on_note_drag
        note.on_drop = self._on_note_drop
        note.on_ungroup = self._ungroup
        note.on_reset_layer = self._reset_layer
        note.setCacheMode(QGraphicsItem.CacheMode.DeviceCoordinateCache)
        self.scene.addItem(note)
        self._notes[note.note_id] = note
        self._order += 1
        note.order = self._order
        self._restack()
        return note

    def _group_of(self, note: PostItItem) -> list[PostItItem]:
        if note.group is None:
            return [note]
        return [n for n in self._notes.values() if n.group == note.group]

    def _restack(self) -> None:
        # A camada manda; dentro da mesma camada vale a ordem de clique
        ordered = sorted(self._notes.values(), key=lambda n: (n.layer, n.order))
        for i, n in enumerate(ordered):
            n.setZValue(10 + i * 0.01)
        for link in self._links:
            a, b = link.source_note, link.target_note
            raised = a.layer > 0 or b.layer > 0
            link.setZValue(max(a.zValue(), b.zValue()) + 0.005 if raised else 5)

    def _bring_to_front(self, note: PostItItem, save: bool = True) -> None:
        # O grupo sobe junto, com o clicado por cima
        for n in sorted(self._group_of(note), key=lambda n: (n is note, n.order)):
            self._order += 1
            n.order = self._order
        self._restack()
        if save:
            self.schedule_save()

    def _clear_drop_target(self) -> None:
        self._hold_timer.stop()
        if self._drop_target is not None:
            self._drop_target.drop_target = False
            self._drop_target.update()
        self._drop_target = None
        self._drop_armed = False

    def _on_note_drag(self, note: PostItItem) -> None:
        mine = note.mapRectToScene(QRectF(0, 0, note.w, note.h))
        group = self._group_of(note)

        def overlap(n: PostItItem) -> QRectF:
            return mine.intersected(n.mapRectToScene(QRectF(0, 0, n.w, n.h)))

        # Vale qualquer parte, com pelo menos 8px de sobreposição
        under = [
            n for n in self._notes.values()
            if n not in group and min(overlap(n).width(), overlap(n).height()) >= 8
        ]
        # Se encostar em vários, pega o de maior área em comum
        target = max(
            under, key=lambda n: overlap(n).width() * overlap(n).height(), default=None
        )

        # O tempo só conta com o post-it parado (tolerância de 4px)
        pos = QCursor.pos()
        same = target is self._drop_target
        if same and (self._drop_armed or (pos - self._hold_pos).manhattanLength() <= 4):
            return
        self._clear_drop_target()
        self._drop_target = target
        self._hold_pos = pos
        if target is not None:
            self._hold_timer.start()

    def _arm_drop(self) -> None:
        if self._drop_target is not None:
            self._drop_armed = True
            self._drop_target.drop_target = True
            self._drop_target.update()

    def _on_note_drop(self, note: PostItItem) -> None:
        target = self._drop_target if self._drop_armed else None
        self._clear_drop_target()
        if target is not None:
            # Abre o menu depois que o Qt terminar de soltar o mouse
            QTimer.singleShot(0, lambda: self._ask_drop_action(note, target))

    def _ask_drop_action(self, note: PostItItem, target: PostItItem) -> None:
        menu = QMenu(self)
        stick = menu.addAction("Grudar")
        over = menu.addAction("Sobrepor")
        chosen = menu.exec(QCursor.pos())
        if chosen == stick:
            self.stick_notes(note, target)
        elif chosen == over:
            self.overlap_notes(note, target)

    def stick_notes(self, note: PostItItem, target: PostItItem) -> None:
        members = self._group_of(note) + self._group_of(target)
        group = max((n.group or 0 for n in self._notes.values()), default=0) + 1
        layer = max(n.layer for n in members)
        for n in members:
            n.group, n.layer = group, layer
        self._bring_to_front(note)

    def overlap_notes(self, note: PostItItem, target: PostItItem) -> None:
        for n in self._group_of(note):
            n.layer = target.layer + 1
        self._bring_to_front(note)

    def _ungroup(self, note: PostItItem) -> None:
        members = self._group_of(note)
        note.group = None
        if len(members) == 2:
            for n in members:
                n.group = None
        self.schedule_save()

    def _reset_layer(self, note: PostItItem) -> None:
        for n in self._group_of(note):
            n.layer = 0
        self._bring_to_front(note)

    def _on_note_moved(self, note: PostItItem, delta: Optional[QPointF] = None) -> None:
        # Leva junto quem está grudado (os selecionados o Qt já move)
        if delta is not None and not delta.isNull() and not self._moving_group:
            self._moving_group = True
            for other in self._group_of(note):
                if other is not note and not other.isSelected():
                    other.moveBy(delta.x(), delta.y())
            self._moving_group = False

        for link in self._links:
            if link.source_note is note or link.target_note is note:
                if delta is not None and hasattr(link, "kick_from_move"):
                    link.kick_from_move(note, delta)
                else:
                    link.update_geometry()
        self.wake_wire_physics()
        self.schedule_save()

    def _edit_note(self, note: PostItItem) -> None:
        # Evita abrir dois editores ao mesmo tempo
        if getattr(self, "_active_editor_proxy", None) is not None:
            self._commit_inline_edit(force=True)

        bg, _, ink = NOTE_PALETTES.get(note.color_key, NOTE_PALETTES["yellow"])

        container = QFrame()
        container.setFixedSize(int(note.w - 16), int(note.h - 38))
        container.setStyleSheet(
            f"""
            QFrame {{
                background-color: {bg.name()};
                border: 1px solid rgba(0, 0, 0, 60);
                border-radius: 2px;
            }}
            QLineEdit {{
                background-color: rgba(255, 255, 255, 45);
                color: {ink.name()};
                border: none;
                border-bottom: 1px solid rgba(0, 0, 0, 45);
                font-family: Consolas;
                font-size: 9pt;
                font-weight: bold;
                padding: 2px 4px;
            }}
            QTextEdit {{
                background-color: transparent;
                color: {ink.name()};
                border: none;
                font-family: Consolas;
                font-size: 9pt;
                padding: 2px 4px;
            }}
            """
        )

        layout = QVBoxLayout(container)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        title_edit = QLineEdit(note.title)
        body_edit = QTextEdit()
        body_edit.setPlainText(note.body)
        body_edit.setAcceptRichText(False)

        layout.addWidget(title_edit)
        layout.addWidget(body_edit)

        proxy = QGraphicsProxyWidget(note)
        proxy.setWidget(container)
        proxy.setPos(8, 30)
        proxy.setZValue(20)

        self._set_shortcuts_enabled(False)
        note.set_editing(True)
        self._active_editor_proxy = proxy
        self._active_editor_note = note
        self._active_title_edit = title_edit
        self._active_body_edit = body_edit

        if not hasattr(self, "_edit_commit_timer"):
            self._edit_commit_timer = QTimer(self)
            self._edit_commit_timer.setSingleShot(True)
            self._edit_commit_timer.setInterval(120)
            self._edit_commit_timer.timeout.connect(self._commit_inline_edit)
        self._edit_commit_timer.stop()

        for w in (title_edit, body_edit):
            w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            w.installEventFilter(self)
        body_edit.textChanged.connect(self._reset_inline_commit_timer)

        proxy.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        # Foco no corpo (ou no título se estiver vazio)
        if not note.title.strip():
            title_edit.setFocus()
        else:
            body_edit.setFocus()
            body_edit.moveCursor(QTextCursor.MoveOperation.End)
        proxy.setFocus(Qt.FocusReason.MouseFocusReason)

    def _reset_inline_commit_timer(self) -> None:
        if hasattr(self, "_edit_commit_timer") and self._edit_commit_timer.isActive():
            self._edit_commit_timer.stop()

    def _schedule_inline_commit(self) -> None:
        if not hasattr(self, "_edit_commit_timer"):
            return
        if self._editor_has_focus():
            self._edit_commit_timer.stop()
            return
        self._edit_commit_timer.start()

    def _editor_has_focus(self) -> bool:
        editors = (
            getattr(self, "_active_title_edit", None),
            getattr(self, "_active_body_edit", None),
        )
        return any(w is not None and w.hasFocus() for w in editors)

    def _build_panel(self) -> QWidget:
        self.panel = QWidget()
        self.panel.setFixedWidth(210)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(3)

        def add(text: str, slot) -> QPushButton:
            btn = self._make_btn(text, slot)
            layout.addWidget(btn)
            return btn

        add("Mover  [A]", lambda: self.set_mode("select"))
        add("Novo post-it  [N]", self.add_note)
        add("Adicionar imagem  [I]", self.choose_image)
        add("Conectar  [C]", lambda: self.toggle_mode("connect"))
        add("Riscar  [D]", lambda: self.toggle_mode("draw"))
        add("Borracha  [B]", lambda: self.toggle_mode("erase"))
        self.btn_color = add("Cor: Vermelho  [1-4]", self.choose_stroke_color)
        add("Desfazer risco  [Ctrl+Z]", self.undo_stroke)
        add("Centralizar  [Home]", self.center_board_view)
        self.btn_pin = add("Fixar  [P]", self.toggle_pin)
        add("Maximizar  [F]", self.toggle_maximize)
        add("Ajuda  [H]", self.show_help)

        layout.addWidget(QLabel("Mostrar/esconder: Ctrl+Alt+\\"))
        layout.addWidget(QLabel("Quadros"))
        self.board_list = QListWidget()
        self.board_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.board_list.itemClicked.connect(lambda item: self.switch_board(item.text()))
        layout.addWidget(self.board_list)
        self.board_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.board_list.customContextMenuRequested.connect(self._board_context_menu)
        add("+ Novo quadro", self.create_board)

        self._refresh_board_list()
        self.panel.hide()
        return self.panel

    def toggle_panel(self) -> None:
        self.panel.setVisible(not self.panel.isVisible())

    def toggle_mode(self, mode: str) -> None:
        # Repetir a mesma ferramenta volta ao modo normal
        self.set_mode("select" if self.mode == mode else mode)

    def set_stroke_color(self, key: str) -> None:
        self.stroke_color = key
        self.btn_color.setText(f"Cor: {STROKE_COLORS[key][0]}  [1-4]")
        self.set_mode("draw")

    def show_help(self) -> None:
        QMessageBox.information(
            self,
            "Ajuda",
            "Ctrl+Alt+\\  mostrar/esconder o Umbra (funciona mesmo com ele escondido)\n\n"
            "A  mover\nN  novo post-it\nI  adicionar imagem\nCtrl+V  colar print/imagem\nDel/Backspace  apagar selecionado\nC  conectar\nD  riscar\nB  borracha\n1-4  cor do risco\n"
            "Ctrl+Z  desfazer risco\nHome  centralizar\nP  fixar janela\nF  maximizar\n"
            "Tab  painel\nH  ajuda\nEsc  sair da ferramenta / esconder\n\n"
            "Duplo clique: editar\nShift+arrastar: cortar fios\n"
            "Shift+scroll na borracha: tamanho\nScroll: zoom\n"
            "Botão direito no vazio ou botão do meio: mover a tela\n"
            "Canto inferior direito do post-it: redimensionar\n"
            "Segurar um post-it sobre outro: grudar ou sobrepor",
        )

    def _refresh_board_list(self) -> None:
        root = self.storage.boards_dir
        names = sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n)))
        self.board_list.clear()
        self.board_list.addItems(names)
        self.board_list.setCurrentRow(names.index(self.storage.board_name))

    def create_board(self) -> None:
        name, ok = QInputDialog.getText(self, "Novo quadro", "Nome:")
        name = re.sub(r'[<>:"/\\|?*]', "", name).strip(" .")
        if not ok or not name:
            return
        storage = BoardStorage(self.storage.boards_dir, name)
        # Quadro novo começa vazio; se o nome já existe, só abre
        if not os.path.exists(storage.board_file):
            data = storage.default_data()
            data.update(notes=[], next_id=1)
            storage.save(data)
        self.switch_board(name)

    def _board_context_menu(self, pos) -> None:
        item = self.board_list.itemAt(pos)
        if item is None:
            return
        name = item.text()
        menu = QMenu(self)
        rename = menu.addAction("Editar nome")
        delete = menu.addAction("Deletar")
        delete.setEnabled(self.board_list.count() > 1)  # sempre sobra um quadro
        chosen = menu.exec(self.board_list.viewport().mapToGlobal(pos))
        if chosen == rename:
            self.rename_board(name)
        elif chosen == delete:
            self.delete_board(name)

    def rename_board(self, old: str) -> None:
        new, ok = QInputDialog.getText(self, "Editar nome", "Novo nome:", QLineEdit.EchoMode.Normal, old)
        new = re.sub(r'[<>:"/\\|?*]', "", new).strip(" .")
        if not ok or not new or new == old:
            return
        root = self.storage.boards_dir
        old_dir, new_dir = os.path.join(root, old), os.path.join(root, new)
        # samefile permite mudar só maiúsculas/minúsculas no Windows
        if os.path.exists(new_dir) and not os.path.samefile(old_dir, new_dir):
            QMessageBox.warning(self, "Editar nome", "Já existe um quadro com esse nome.")
            return
        current = old == self.storage.board_name
        if current:
            self._commit_inline_edit(force=True)
            self._save_timer.stop()
            self.save_now()
        try:
            os.rename(old_dir, new_dir)
        except OSError as err:
            QMessageBox.warning(self, "Editar nome", f"Não foi possível renomear: {err}")
            return
        if current:
            self.storage = BoardStorage(root, new)
            self._remember_board()
        self._refresh_board_list()

    def delete_board(self, name: str) -> None:
        answer = QMessageBox.question(
            self, "Deletar quadro", f'Deletar "{name}"? Não dá para desfazer.'
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        root = self.storage.boards_dir
        if name == self.storage.board_name:
            # Abre outro antes de apagar o atual
            others = [
                self.board_list.item(i).text()
                for i in range(self.board_list.count())
                if self.board_list.item(i).text() != name
            ]
            if not others:
                return
            self.switch_board(others[0])
        try:
            shutil.rmtree(os.path.join(root, name))
        except OSError as err:
            QMessageBox.warning(self, "Deletar quadro", f"Não foi possível deletar: {err}")
        self._refresh_board_list()

    def switch_board(self, name: str) -> None:
        if name == self.storage.board_name:
            return
        self._commit_inline_edit(force=True)
        self._clear_drop_target()
        self._save_timer.stop()
        self._wire_timer.stop()
        self.save_now()

        self._connect_source = None
        self._links.clear()
        self._notes.clear()
        self._strokes.clear()
        self.scene.clear()

        self.storage = BoardStorage(self.storage.boards_dir, name)
        self._load_board_data()
        self.center_board_view()
        self._remember_board()
        self._refresh_board_list()

    def _last_board_file(self) -> str:
        return os.path.join(self.storage.boards_dir, "ultimo.txt")

    def _remember_board(self) -> None:
        with open(self._last_board_file(), "w", encoding="utf-8") as f:
            f.write(self.storage.board_name)

    def _restore_last_board(self) -> None:
        try:
            with open(self._last_board_file(), encoding="utf-8") as f:
                name = f.read().strip()
        except OSError:
            return
        if name and os.path.isdir(os.path.join(self.storage.boards_dir, name)):
            self.storage = BoardStorage(self.storage.boards_dir, name)

    def eventFilter(self, obj, event) -> bool:
        title_edit = getattr(self, "_active_title_edit", None)
        body_edit = getattr(self, "_active_body_edit", None)

        if obj in (title_edit, body_edit):
            if event.type() == event.Type.FocusIn:
                if hasattr(self, "_edit_commit_timer"):
                    self._edit_commit_timer.stop()
                return False

            if event.type() == event.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                if hasattr(self, "_edit_commit_timer"):
                    self._edit_commit_timer.stop()
                self._commit_inline_edit(force=True)
                return True

            if event.type() == event.Type.FocusOut:
                QTimer.singleShot(0, self._schedule_inline_commit)
                return False

        return super().eventFilter(obj, event)

    def _topbar_double_click(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_maximize()
            event.accept()

    def toggle_maximize(self) -> None:
        # Captura o ponto exato da cena que está no centro da tela agora
        vp_center = self.view.viewport().rect().center()
        anchor_scene_pos = self.view.mapToScene(vp_center)

        if self.isMaximized():
            self.showNormal()
            if self._normal_geometry is not None:
                self.setGeometry(self._normal_geometry)
        else:
            self._normal_geometry = self.geometry()
            # Usa availableGeometry() pra não engolir a barra de tarefas no Odyssey G5
            avail = self.screen().availableGeometry() if self.screen() else None
            self.showMaximized()
            if avail is not None and self.geometry() != avail:
                self.setGeometry(avail)

        def _restore_anchor() -> None:
            self.view.centerOn(anchor_scene_pos)
            self.ensure_infinite_rect(
                self.view.mapToScene(self.view.viewport().rect()).boundingRect()
            )
            self.schedule_save()

        QTimer.singleShot(0, _restore_anchor)

    def _commit_inline_edit(self, force: bool = False) -> None:
        if getattr(self, "_committing_inline_edit", False):
            return

        proxy = getattr(self, "_active_editor_proxy", None)
        note = getattr(self, "_active_editor_note", None)
        title_edit = getattr(self, "_active_title_edit", None)
        body_edit = getattr(self, "_active_body_edit", None)

        if proxy is None or note is None:
            return

        container = proxy.widget() if hasattr(proxy, "widget") else None

        if not force and self._editor_has_focus():
            return

        if hasattr(self, "_edit_commit_timer"):
            self._edit_commit_timer.stop()

        self._committing_inline_edit = True
        try:
            if title_edit is not None:
                note.title = title_edit.text().strip() or f"NOTA {note.note_id}"
            if body_edit is not None:
                note.body = body_edit.toPlainText()

            for w in (title_edit, body_edit):
                if w is not None:
                    w.removeEventFilter(self)

            self._active_editor_proxy = None
            self._active_editor_note = None
            self._active_title_edit = None
            self._active_body_edit = None

            proxy.hide()
            proxy.setParentItem(None)
            if proxy.scene() is self.scene:
                self.scene.removeItem(proxy)
            proxy.deleteLater()

            note.set_editing(False)
            self._set_shortcuts_enabled(True)
            note.update()
            self.schedule_save()
        finally:
            self._committing_inline_edit = False

    def _start_connect_from_note(self, note: PostItItem) -> None:
        self.mode = "connect"
        self._connect_source = note
        self._refresh_mode_buttons()
        self.status_lbl.setText(f"Ligar #{note.note_id} -> clique no alvo")

    def handle_connect_click(self, note: PostItItem) -> None:
        if self._connect_source is None:
            self._connect_source = note
            self.status_lbl.setText(f"Ligar #{note.note_id} -> clique no alvo")
            return
        if self._connect_source is note:
            return
        self._create_link_item(self._connect_source, note, "crimson")
        self._connect_source = None
        self.status_lbl.setText("Conectado")
        self.set_mode("select")
        self.schedule_save()

    def _create_link_item(
        self,
        source_note: PostItItem,
        target_note: PostItItem,
        color_key: str = "crimson",
        link_id: Optional[int] = None,
    ) -> StringConnectorItem:
        if link_id is None:
            link_id = max((lnk.link_id for lnk in self._links), default=0) + 1

        link = StringConnectorItem(
            link_id=link_id,
            source_note=source_note,
            target_note=target_note,
            color_key=color_key,
            on_changed=self.schedule_save,
            on_remove=self._remove_link_item,
            on_physics_wake=self.wake_wire_physics,
        )
        self.scene.addItem(link)
        self._links.append(link)
        self._restack()
        self.wake_wire_physics()
        return link

    def _remove_link_item(self, link: StringConnectorItem) -> None:
        if link in self._links:
            self._links.remove(link)
        if link.scene() is not None:
            link.hide()
            link.scene().removeItem(link)
            link.deleteLater()
        self.schedule_save()

    def _remove_link(self, link: StringConnectorItem) -> None:
        if link in self._links:
            self._links.remove(link)
        self.scene.removeItem(link)
        self.schedule_save()

    def _delete_note(self, note: PostItItem) -> None:
        if isinstance(note, PhotoItem) and os.path.isfile(note.image_path):
            try:
                os.remove(note.image_path)
            except OSError:
                pass
        remaining = []
        for link in self._links:
            if link.source_note is note or link.target_note is note:
                self.scene.removeItem(link)
            else:
                remaining.append(link)
        self._links = remaining
        self._notes.pop(note.note_id, None)
        self.scene.removeItem(note)
        self.schedule_save()

    def register_stroke(self, points: list[tuple[float, float]], item: QGraphicsPathItem) -> None:
        self._strokes.append((points, item))
        self.schedule_save()

    def undo_stroke(self) -> None:
        if not self._strokes:
            return
        _, item = self._strokes.pop()
        self.scene.removeItem(item)
        self.schedule_save()

    def _make_stroke_item(
        self, points: list[tuple[float, float]], color_key: str = "red"
    ) -> QGraphicsPathItem:
        if color_key not in STROKE_COLORS:
            color_key = "red"
        item = QGraphicsPathItem()
        item.setPen(
            QPen(
                QColor(STROKE_COLORS[color_key][1]),
                3.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        item.setData(0, color_key)
        item.setZValue(3)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        item.setPath(self.view.build_stroke_path(points))
        self.scene.addItem(item)
        return item

    def choose_stroke_color(self) -> None:
        menu = QMenu(self)
        actions = {menu.addAction(label): key for key, (label, _) in STROKE_COLORS.items()}
        chosen = menu.exec(QCursor.pos())
        if chosen in actions:
            self.set_stroke_color(actions[chosen])

    def erase_strokes_near(self, pos: QPointF) -> None:
        radius = self.view._eraser_radius
        r2 = radius * radius
        px_c, py_c = pos.x(), pos.y()

        new_strokes: list[tuple[list[tuple[float, float]], QGraphicsPathItem]] = []
        changed = False

        for points, old_item in self._strokes:
            segments: list[list[tuple[float, float]]] = []
            current_seg: list[tuple[float, float]] = []
            stroke_hit = False

            for x, y in points:
                inside = (x - px_c) ** 2 + (y - py_c) ** 2 <= r2
                if inside:
                    stroke_hit = True
                    if len(current_seg) > 1:
                        segments.append(current_seg)
                    current_seg = []
                else:
                    current_seg.append((x, y))

            if len(current_seg) > 1:
                segments.append(current_seg)

            if not stroke_hit:
                new_strokes.append((points, old_item))
                continue

            changed = True
            self.scene.removeItem(old_item)
            for seg in segments:
                new_item = self._make_stroke_item(seg, old_item.data(0))
                new_strokes.append((seg, new_item))

        self._strokes = new_strokes
        if changed:
            self.schedule_save()

    def _load_board_data(self) -> None:
        data = self.storage.load()
        self._next_id = int(data.get("next_id", 2))

        for n in data.get("notes", []):
            self._create_note_item(n)
            self._next_id = max(self._next_id, int(n.get("id", 0)) + 1)

        for l in data.get("links", []):
            src = self._notes.get(int(l.get("from", -1)))
            dst = self._notes.get(int(l.get("to", -1)))
            if src and dst:
                self._create_link_item(src, dst, str(l.get("color", "crimson")))

        for stroke in data.get("strokes", []):
            # Formato antigo: lista de pontos. Novo: {"color", "points"}
            if isinstance(stroke, dict):
                color, raw = stroke.get("color", "red"), stroke.get("points", [])
            else:
                color, raw = "red", stroke
            pts = [(float(p[0]), float(p[1])) for p in raw if len(p) == 2]
            if len(pts) > 1:
                self._strokes.append((pts, self._make_stroke_item(pts, color)))

    def schedule_save(self) -> None:
        self.status_lbl.setText("Salvando...")
        self.status_lbl.setStyleSheet("color: #FBBF24;")
        self._save_timer.start()

    def save_now(self) -> None:
        proxy = getattr(self, "_active_editor_proxy", None)
        note = getattr(self, "_active_editor_note", None)
        title_edit = getattr(self, "_active_title_edit", None)
        body_edit = getattr(self, "_active_body_edit", None)
        if proxy is not None and note is not None:
            if title_edit is not None:
                note.title = title_edit.text().strip() or f"NOTA {note.note_id}"
            if body_edit is not None:
                note.body = body_edit.toPlainText()
        payload = {
            "next_id": self._next_id,
            "notes": [n.to_dict() for n in sorted(self._notes.values(), key=lambda n: n.zValue())],
            "links": [
                {
                    "from": link.source_note.note_id,
                    "to": link.target_note.note_id,
                    "color": link.color_key,
                }
                for link in self._links
                if link._cut_state is None
            ],
            "strokes": [{"color": item.data(0), "points": pts} for pts, item in self._strokes],
        }
        self.storage.save(payload)
        self.status_lbl.setText("Salvo")
        self.status_lbl.setStyleSheet("color: #6EE7B7;")

    def changeEvent(self, event) -> None:
        if event.type() == event.Type.ActivationChange and not self.isActiveWindow():
            if self.isVisible() and not self._is_pinned:
                QTimer.singleShot(140, self._check_focus_hide)
        super().changeEvent(event)

    def _check_focus_hide(self) -> None:
        if self._dialog_open or QApplication.activeModalWidget() is not None:
            return
        if getattr(self, "_active_editor_proxy", None) is not None:
            return
        if self.isVisible() and not self._is_pinned and not self.isActiveWindow():
            self.hide_overlay()