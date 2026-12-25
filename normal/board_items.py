from typing import Callable, Optional
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QPixmap,
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QMenu,
    QStyleOptionGraphicsItem,
    QWidget,
)
import math
import os
import random

NOTE_PALETTES = {
    "yellow": (QColor("#E8D47A"), QColor("#C5AF52"), QColor("#1F1B10")),
    "cream": (QColor("#E7DFC8"), QColor("#C2B89C"), QColor("#1E1C17")),
    "red": (QColor("#D96B6B"), QColor("#A94444"), QColor("#1E1010")),
    "blue": (QColor("#7FA6C9"), QColor("#587B9C"), QColor("#0F1820")),
    "green": (QColor("#8FBF85"), QColor("#628F59"), QColor("#10190E")),
}

STRING_COLORS = {
    "crimson": QColor("#D63A3A"),
    "twine": QColor("#C9B27C"),
    "cobalt": QColor("#4E89D9"),
    "green": QColor("#4CA66A"),
}

STROKE_COLORS = {
    "red": ("Vermelho", "#E11D48"),
    "cream": ("Branco/creme", "#F1E9D2"),
    "blue": ("Azul", "#4E89D9"),
    "green": ("Verde", "#4CA66A"),
}


def draw_pin_3d(
    painter: QPainter,
    center: QPointF,
    color: QColor,
    radius: float = 6.5,
    knot_angle_deg: Optional[float] = None,
    knot_color: Optional[QColor] = None,
) -> None:
    painter.save()
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # Sombra projetada no post-it
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 95))
        painter.drawEllipse(center + QPointF(2.4, 3.8), radius * 1.05, radius * 0.85)

        # Pontinha de barbante sobrando / volta amarrada ao redor do pino
        if knot_angle_deg is not None and knot_color is not None:
            rad = math.radians(knot_angle_deg)
            dir_v = QPointF(math.cos(rad), math.sin(rad))
            perp_v = QPointF(-math.sin(rad), math.cos(rad))

            tail_start = center + dir_v * (radius * 0.45)
            tail_ctrl = center + dir_v * (radius * 1.55) + perp_v * (radius * 0.55)
            tail_end = center + dir_v * (radius * 2.15) - perp_v * (radius * 0.25)

            stub = QPainterPath(tail_start)
            stub.quadTo(tail_ctrl, tail_end)

            knot_col = QColor(knot_color)
            knot_col.setAlphaF(0.92)
            painter.setPen(
                QPen(
                    knot_col.darker(125),
                    2.5,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(stub)

            # Anel de amarração em volta do pino
            painter.setPen(QPen(knot_col.darker(155), 2.2))
            painter.drawEllipse(center, radius * 0.72, radius * 0.72)

        # Encaixe metálico
        metal = QRadialGradient(center - QPointF(radius * 0.2, radius * 0.2), radius * 0.7)
        metal.setColorAt(0.0, QColor("#E5E7EB"))
        metal.setColorAt(1.0, QColor("#27272A"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(metal)
        painter.drawEllipse(center, radius * 0.55, radius * 0.55)

        # Cabeça do alfinete com volume pseudo-3D
        head_center = center - QPointF(0.9, 1.3)
        grad = QRadialGradient(
            head_center - QPointF(radius * 0.35, radius * 0.35),
            radius * 1.25,
        )
        grad.setColorAt(0.0, color.lighter(165))
        grad.setColorAt(0.45, color)
        grad.setColorAt(1.0, color.darker(190))

        painter.setPen(QPen(QColor(0, 0, 0, 125), 0.9))
        painter.setBrush(grad)
        painter.drawEllipse(head_center, radius, radius)

        # Brilho especular
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 150))
        painter.drawEllipse(
            head_center - QPointF(radius * 0.35, radius * 0.38),
            radius * 0.28,
            radius * 0.2,
        )
    finally:
        painter.restore()


def draw_yarn_path(
    painter: QPainter,
    path: QPainterPath,
    base_color: QColor,
    width: float = 3.4,
    alpha: float = 1.0,
    phase: float = 0.0,
) -> None:
    if path.isEmpty() or alpha <= 0.01:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    # Sombra suave
    shadow_col = QColor(0, 0, 0, int(78 * alpha))
    painter.translate(1.8, 3.8)
    painter.setPen(
        QPen(
            shadow_col,
            width + 1.1,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.translate(-1.8, -3.8)

    # Corpo da lã
    body_col = QColor(base_color)
    body_col.setAlphaF(max(0.0, min(1.0, alpha)))
    painter.setPen(
        QPen(
            body_col,
            width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
    )
    painter.drawPath(path)

    # Fibras da lã: só de perto (afastado não dá para ver e pesa muito)
    if painter.worldTransform().m11() >= 0.7:
        light_col = QColor(base_color.lighter(135))
        light_col.setAlphaF(0.45 * alpha)
        dark_col = QColor(base_color.darker(155))
        dark_col.setAlphaF(0.50 * alpha)
        light_lines: list[QLineF] = []
        dark_lines: list[QLineF] = []

        step = 5.5
        offset = width * 0.36
        dist = 2.5 + (phase % step)  # distância até a próxima fibra
        idx = 0
        for polygon in path.toSubpathPolygons():
            points = list(polygon)
            for p0, p1 in zip(points, points[1:]):
                dx, dy = p1.x() - p0.x(), p1.y() - p0.y()
                length = math.hypot(dx, dy)
                if length <= 0:
                    continue
                tx, ty = dx / length, dy / length
                while dist <= length:
                    x, y = p0.x() + tx * dist, p0.y() + ty * dist
                    sign = 1.0 if idx % 2 == 0 else -1.0
                    ox, oy = -ty * offset * sign, tx * offset * sign
                    line = QLineF(
                        x - ox - tx * 1.6, y - oy - ty * 1.6,
                        x + ox + tx * 1.6, y + oy + ty * 1.6,
                    )
                    (light_lines if idx % 2 == 0 else dark_lines).append(line)
                    dist += step
                    idx += 1
                dist -= length

        for color, lines in ((light_col, light_lines), (dark_col, dark_lines)):
            if lines:
                painter.setPen(
                    QPen(color, max(1.0, width * 0.36), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                )
                painter.drawLines(lines)

    painter.restore()


class SmokePuffItem(QGraphicsItem):
    """Puff de poeira/fumaça curta quando o barbante rompe."""

    def __init__(self, center: QPointF, base_color: QColor, parent=None):
        super().__init__(parent)
        self.setPos(center)
        self.setZValue(1000)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self._age = 0.0
        self._duration = 0.85
        self._particles = []

        rng = random.Random(int(center.x() * 31 + center.y() * 17) & 0xFFFF)
        for _ in range(14):
            ang = rng.uniform(0.0, math.tau)
            spd = rng.uniform(14.0, 48.0)
            self._particles.append(
                {
                    "x": rng.uniform(-4.0, 4.0),
                    "y": rng.uniform(-4.0, 4.0),
                    "vx": math.cos(ang) * spd,
                    "vy": math.sin(ang) * spd - rng.uniform(8.0, 22.0),
                    "r": rng.uniform(2.5, 6.2),
                    "grow": rng.uniform(6.0, 14.0),
                    "tint": base_color.lighter(145) if rng.random() < 0.35 else QColor("#D6D3D1"),
                }
            )

    def boundingRect(self) -> QRectF:
        return QRectF(-85, -85, 170, 170)

    def step(self, dt: float) -> bool:
        self._age += dt
        for p in self._particles:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["vx"] *= 0.92
            p["vy"] *= 0.92
        self.update()
        return self._age < self._duration

    def paint(self, painter: QPainter, option, widget=None) -> None:
        t = max(0.0, min(1.0, self._age / self._duration))
        alpha = (1.0 - t) ** 1.6
        if alpha <= 0.01:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        for p in self._particles:
            col = QColor(p["tint"])
            col.setAlphaF(0.45 * alpha)
            painter.setBrush(col)
            r = p["r"] + p["grow"] * t
            painter.drawEllipse(QPointF(p["x"], p["y"]), r, r)
        painter.restore()


class StringConnectorItem(QGraphicsObject):
    def __init__(
        self,
        link_id: int,
        source_note: "PostItItem",
        target_note: "PostItItem",
        color_key: str = "crimson",
        on_changed: Optional[Callable[[], None]] = None,
        on_remove: Optional[Callable[["StringConnectorItem"], None]] = None,
        on_physics_wake: Optional[Callable[[], None]] = None,
    ):
        super().__init__()
        self.link_id = link_id
        self.source_note = source_note
        self.target_note = target_note
        self.color_key = color_key if color_key in STRING_COLORS else "crimson"
        self.on_changed = on_changed
        self.on_remove = on_remove
        self.on_physics_wake = on_physics_wake
        self.setZValue(5)
        self.setAcceptedMouseButtons(Qt.MouseButton.RightButton)

        self._node_count = 11
        self._nodes: list[QPointF] = []
        self._prev_nodes: list[QPointF] = []
        self._cut_state: Optional[dict] = None
        self._cutting_done = False
        self._phase = random.uniform(0.0, 10.0)
        self.reset_nodes()
        self._sync_pin_knots()

    def hits_segment(self, p1: QPointF, p2: QPointF, radius: float = 10.0) -> bool:
        if self._cut_state is not None or self._cutting_done or len(self._nodes) < 2:
            return False
        shape = self.shape()
        if shape.isEmpty():
            return False
        steps = max(1, int(math.hypot(p2.x() - p1.x(), p2.y() - p1.y()) / 8.0))
        for i in range(steps + 1):
            t = i / steps
            sample = QPointF(
                p1.x() + (p2.x() - p1.x()) * t,
                p1.y() + (p2.y() - p1.y()) * t,
            )
            if shape.contains(sample):
                return True
        if radius > 0:
            for node in self._nodes:
                if math.hypot(node.x() - p2.x(), node.y() - p2.y()) <= radius:
                    return True
        return False

    def _color(self) -> QColor:
        return STRING_COLORS.get(self.color_key, STRING_COLORS["crimson"])

    def _pin_points(self) -> tuple[QPointF, QPointF]:
        return self.source_note.scene_pin_pos(), self.target_note.scene_pin_pos()

    def _sync_pin_knots(self) -> None:
        p1, p2 = self._pin_points()
        ang = math.degrees(math.atan2(p2.y() - p1.y(), p2.x() - p1.x()))
        col = self._color()
        self.source_note.set_knot_hint(ang + 180.0, col)
        self.target_note.set_knot_hint(ang, col)

    def reset_nodes(self) -> None:
        p1, p2 = self._pin_points()
        self._nodes = []
        self._prev_nodes = []
        for i in range(self._node_count):
            t = i / max(1, self._node_count - 1)
            sag = math.sin(t * math.pi) * 24.0
            pt = QPointF(
                p1.x() + (p2.x() - p1.x()) * t,
                p1.y() + (p2.y() - p1.y()) * t + sag,
            )
            self._nodes.append(pt)
            self._prev_nodes.append(QPointF(pt))
        self.prepareGeometryChange()
        self.update()

    def kick_from_move(self, moved_note: "PostItItem", delta: QPointF) -> None:
        self._sync_pin_knots()
        if self._cut_state is not None or not self._nodes:
            return
        impulse = delta * 0.45
        if moved_note is self.source_note:
            for i in range(1, min(4, len(self._nodes))):
                self._prev_nodes[i] -= impulse * (1.0 - i / 4.0)
        elif moved_note is self.target_note:
            for i in range(len(self._nodes) - 2, max(0, len(self._nodes) - 5), -1):
                self._prev_nodes[i] -= impulse * (1.0 - (len(self._nodes) - 1 - i) / 4.0)
        if self.on_physics_wake:
            self.on_physics_wake()
        self.update()

    def update_geometry(self) -> None:
        self._sync_pin_knots()
        moved = False
        if self._cut_state is None and self._nodes:
            p1, p2 = self._pin_points()
            if not (self._is_finite_pt(p1) and self._is_finite_pt(p2)):
                return
            moved = (self._nodes[0] != p1) or (self._nodes[-1] != p2)
            self._nodes[0] = p1
            self._nodes[-1] = p2
            if moved and self.on_physics_wake:
                self.on_physics_wake()
        if moved:
            self.prepareGeometryChange()
        self.update()

    def trigger_cut(self, cut_scene_pos: Optional[QPointF] = None) -> None:
        if self._cut_state is not None or self._cutting_done or len(self._nodes) < 4:
            if self.on_remove:
                self.on_remove(self)
            return

        p1, p2 = self._pin_points()
        if cut_scene_pos is None:
            cut_scene_pos = self._nodes[len(self._nodes) // 2]

        best_idx = min(
            range(1, len(self._nodes) - 1),
            key=lambda i: (self._nodes[i].x() - cut_scene_pos.x()) ** 2
            + (self._nodes[i].y() - cut_scene_pos.y()) ** 2,
        )

        left_pts = [QPointF(p) for p in self._nodes[: best_idx + 1]]
        right_pts = [QPointF(p) for p in self._nodes[best_idx:]]

        left_vel = [
            QPointF(-28.0, 42.0) * (i / max(1, len(left_pts) - 1))
            for i in range(len(left_pts))
        ]
        right_vel = [
            QPointF(28.0, 42.0) * (1.0 - i / max(1, len(right_pts) - 1))
            for i in range(len(right_pts))
        ]

        puff = SmokePuffItem(self._nodes[best_idx], self._color())
        if self.scene() is not None:
            self.scene().addItem(puff)

        self._cut_state = {
            "p1": p1,
            "p2": p2,
            "left": left_pts,
            "left_vel": left_vel,
            "right": right_pts,
            "right_vel": right_vel,
            "age": 0.0,
            "duration": 0.95,
            "puff": puff,
        }

        if self.on_physics_wake:
            self.on_physics_wake()
        self.prepareGeometryChange()
        self.update()

    def step_physics(self, dt: float) -> bool:
        if self._cut_state is not None:
            self.prepareGeometryChange()
            st = self._cut_state
            st["age"] += dt
            gravity = 260.0 * dt
            damping = 0.95

            for pts, vels, is_left in (
                (st["left"], st["left_vel"], True),
                (st["right"], st["right_vel"], False),
            ):
                if not pts:
                    continue
                if is_left:
                    pts[0] = self.source_note.scene_pin_pos()
                else:
                    pts[-1] = self.target_note.scene_pin_pos()

                for i in range(len(pts)):
                    if (is_left and i == 0) or (not is_left and i == len(pts) - 1):
                        continue
                    vels[i] = QPointF(
                        vels[i].x() * damping,
                        vels[i].y() * damping + gravity,
                    )
                    pts[i] += vels[i] * dt

            puff: Optional[SmokePuffItem] = st.get("puff")
            puff_alive = puff.step(dt) if puff is not None else False

            self.prepareGeometryChange()
            self.update()

            if st["age"] >= st["duration"] and not puff_alive:
                current_scene = self.scene()
                if puff is not None and current_scene is not None and puff.scene() is current_scene:
                    current_scene.removeItem(puff)
                st["puff"] = None
                self._cutting_done = True
                if self.on_remove:
                    self.on_remove(self)
                return False
            return True

        p1, p2 = self._pin_points()
        if len(self._nodes) < 2:
            return False

        self._nodes[0] = p1
        self._nodes[-1] = p2

        total_dist = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        seg_len = max(8.0, (total_dist * 1.08) / max(1, self._node_count - 1))
        energy = 0.0
        self.prepareGeometryChange()

        for i in range(1, self._node_count - 1):
            vel = (self._nodes[i] - self._prev_nodes[i]) * 0.90
            self._prev_nodes[i] = QPointF(self._nodes[i])
            self._nodes[i] += vel + QPointF(0.0, 0.25)
            energy += vel.manhattanLength()

        for _ in range(3):
            self._nodes[0] = p1
            self._nodes[-1] = p2
            for i in range(self._node_count - 1):
                a, b = self._nodes[i], self._nodes[i + 1]
                dx, dy = b.x() - a.x(), b.y() - a.y()
                dist = math.hypot(dx, dy) or 0.001
                diff = (dist - seg_len) / dist
                if i == 0:
                    b.setX(b.x() - dx * diff)
                    b.setY(b.y() - dy * diff)
                elif i + 1 == self._node_count - 1:
                    a.setX(a.x() + dx * diff)
                    a.setY(a.y() + dy * diff)
                else:
                    a.setX(a.x() + dx * diff * 0.5)
                    a.setY(a.y() + dy * diff * 0.5)
                    b.setX(b.x() - dx * diff * 0.5)
                    b.setY(b.y() - dy * diff * 0.5)

        if energy > 0.05:
            self.update()
        return energy > 0.35
    
    @staticmethod
    def _is_finite_pt(pt: QPointF) -> bool:
        return math.isfinite(pt.x()) and math.isfinite(pt.y())

    def _chain_path(self, pts: list[QPointF]) -> QPainterPath:
        path = QPainterPath()
        if len(pts) < 2:
            return path
        path.moveTo(pts[0])
        for i in range(1, len(pts) - 1):
            mid = QPointF(
                (pts[i].x() + pts[i + 1].x()) * 0.5,
                (pts[i].y() + pts[i + 1].y()) * 0.5,
            )
            path.quadTo(pts[i], mid)
        path.lineTo(pts[-1])
        return path

    def boundingRect(self) -> QRectF:
        pts = [p for p in self._nodes if self._is_finite_pt(p)]
        if self._cut_state is not None:
            pts.extend(p for p in self._cut_state["left"] if self._is_finite_pt(p))
            pts.extend(p for p in self._cut_state["right"] if self._is_finite_pt(p))
        if not pts:
            return QRectF(-24, -24, 48, 48)
        xs = [p.x() for p in pts]
        ys = [p.y() for p in pts]
        pad = 28.0
        return QRectF(
            min(xs) - pad,
            min(ys) - pad,
            max(1.0, (max(xs) - min(xs)) + pad * 2),
            max(1.0, (max(ys) - min(ys)) + pad * 2),
        )

    def shape(self) -> QPainterPath:
        path = self._chain_path(self._nodes)
        if path.isEmpty():
            return QPainterPath()
        stroker = QPainterPathStroker()
        stroker.setWidth(14)
        return stroker.createStroke(path)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: Optional[QWidget] = None,
    ) -> None:
        color = self._color()
        if self._cut_state is None:
            draw_yarn_path(
                painter,
                self._chain_path(self._nodes),
                color,
                width=3.4,
                alpha=1.0,
                phase=self._phase,
            )
            return

        st = self._cut_state
        t = max(0.0, min(1.0, st["age"] / st["duration"]))
        alpha = max(0.0, 1.0 - t)
        draw_yarn_path(
            painter,
            self._chain_path(st["left"]),
            color,
            width=3.4,
            alpha=alpha,
            phase=self._phase,
        )
        draw_yarn_path(
            painter,
            self._chain_path(st["right"]),
            color,
            width=3.4,
            alpha=alpha,
            phase=self._phase,
        )

    def contextMenuEvent(self, event) -> None:
        menu = QMenu()
        color_actions = {}
        for key, label in [
            ("crimson", "Fio Vermelho"),
            ("twine", "Barbante"),
            ("cobalt", "Fio Azul"),
            ("green", "Fio Verde"),
        ]:
            color_actions[menu.addAction(label)] = key
        menu.addSeparator()
        remove_action = menu.addAction("Cortar fio")

        chosen = menu.exec(event.screenPos())
        if chosen in color_actions:
            self.color_key = color_actions[chosen]
            self._sync_pin_knots()
            if self.on_physics_wake:
                self.on_physics_wake()
            self.update()
            if self.on_changed:
                self.on_changed()
        elif chosen == remove_action:
            self.trigger_cut(event.scenePos())


class PostItItem(QGraphicsObject):
    def __init__(
        self,
        note_id: int,
        x: float,
        y: float,
        w: float = 230,
        h: float = 160,
        color_key: str = "yellow",
        title: str = "NOTA",
        body: str = "",
        on_moved: Optional[Callable[["PostItItem", QPointF], None]] = None,
        on_edit_requested: Optional[Callable[["PostItItem"], None]] = None,
        on_connect_requested: Optional[Callable[["PostItItem"], None]] = None,
        on_delete_requested: Optional[Callable[["PostItItem"], None]] = None,
        on_changed: Optional[Callable[[], None]] = None,
    ):
        super().__init__()
        self.note_id = note_id
        self.w = w
        self.h = h
        self.color_key = color_key if color_key in NOTE_PALETTES else "yellow"
        self.title = title
        self.body = body
        self._editing = False
        self._resizing = False
        self.layer = 0
        self.group: Optional[int] = None
        self.order = 0
        self.drop_target = False
        self.on_drag: Optional[Callable[["PostItItem"], None]] = None
        self.on_drop: Optional[Callable[["PostItItem"], None]] = None
        self.on_ungroup: Optional[Callable[["PostItItem"], None]] = None
        self.on_reset_layer: Optional[Callable[["PostItItem"], None]] = None
        self.on_pressed: Optional[Callable[["PostItItem"], None]] = None
        self._last_pos = QPointF(x, y)
        self._knot_angle_deg: Optional[float] = None
        self._knot_color: Optional[QColor] = None
        self.on_moved = on_moved
        self.on_edit_requested = on_edit_requested
        self.on_connect_requested = on_connect_requested
        self.on_delete_requested = on_delete_requested
        self.on_changed = on_changed

        self.setPos(x, y)
        self.setZValue(10)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )

    def set_knot_hint(self, angle_deg: float, color: QColor) -> None:
        if (
            self._knot_angle_deg is not None
            and abs(self._knot_angle_deg - angle_deg) < 2.0
            and self._knot_color == color
        ):
            return
        self._knot_angle_deg = angle_deg
        self._knot_color = QColor(color)
        self.update()

    def scene_pin_pos(self) -> QPointF:
        local_pin = QPointF(self.w / 2.0, 10.0)
        if self.scene() is None:
            return self.pos() + local_pin
        return self.mapToScene(local_pin)

    def boundingRect(self) -> QRectF:
        return QRectF(-18, -18, self.w + 36, self.h + 36)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: Optional[QWidget] = None,
    ) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg, border, ink = NOTE_PALETTES.get(self.color_key, NOTE_PALETTES["yellow"])

        # Sombra de papel
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(0, 0, 0, 115)))
        painter.drawRoundedRect(QRectF(5, 8, self.w, self.h), 3, 3)

        # Corpo do post-it
        painter.setPen(
            QPen(
                QColor("#F59E0B") if self.isSelected() else border,
                1.8 if self.isSelected() else 1.0,
            )
        )
        painter.setBrush(QBrush(bg))
        painter.drawRoundedRect(QRectF(0, 0, self.w, self.h), 3, 3)

        if self.drop_target:
            painter.setPen(QPen(QColor("#FFFFFF"), 3, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(-5, -5, self.w + 10, self.h + 10), 5, 5)

        # Faixa superior sutil
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor(0, 0, 0, 22)))
        painter.drawRect(QRectF(0, 0, self.w, 26))

        # Alfinete pseudo-3D + nó/sobra de barbante
        pin_pos = QPointF(self.w / 2.0, 10.0)
        draw_pin_3d(
            painter,
            pin_pos,
            QColor("#DC2626"),
            radius=6.2,
            knot_angle_deg=self._knot_angle_deg,
            knot_color=self._knot_color,
        )

        if not self._editing:
            painter.setPen(QPen(ink))
            title_font = QFont("Consolas", 9, QFont.Weight.Bold)
            painter.setFont(title_font)
            painter.drawText(
                QRectF(10, 24, self.w - 20, 20),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self.title or f"NOTA {self.note_id}",
            )

            body_font = QFont("Consolas", 9)
            painter.setFont(body_font)
            painter.drawText(
                QRectF(10, 46, self.w - 20, self.h - 56),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                self.body,
            )

            # Alça de redimensionar (canto inferior direito)
            painter.setPen(QPen(border.darker(130), 1.4))
            for d in (5, 9, 13):
                painter.drawLine(QPointF(self.w - d, self.h - 3), QPointF(self.w - 3, self.h - d))

    def _on_resize_corner(self, pos: QPointF) -> bool:
        return QRectF(self.w - 18, self.h - 18, 22, 22).contains(pos)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.on_pressed:
                self.on_pressed(self)
            if not self._editing and self._on_resize_corner(event.pos()):
                self._resizing = True
                self._resize_offset = QPointF(self.w, self.h) - event.pos()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._resizing:
            size = event.pos() + self._resize_offset
            self.prepareGeometryChange()
            self.w = round(max(160.0, size.x()), 1)
            self.h = round(max(110.0, size.y()), 1)
            self.update()
            if self.on_moved:
                self.on_moved(self, QPointF())
            return
        super().mouseMoveEvent(event)
        if not self._editing and event.buttons() & Qt.MouseButton.LeftButton and self.on_drag:
            self.on_drag(self)

    def mouseReleaseEvent(self, event) -> None:
        if self._resizing:
            self._resizing = False
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.on_drop:
            self.on_drop(self)

    def set_editing(self, editing: bool) -> None:
        self._editing = editing
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not editing)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.update()

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            new_pos = QPointF(value)
            delta = new_pos - self._last_pos
            self._last_pos = new_pos
            if self.on_moved:
                try:
                    self.on_moved(self, delta)
                except TypeError:
                    self.on_moved(self)
        return super().itemChange(change, value)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.on_edit_requested:
            self.on_edit_requested(self)
            return
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu()
        edit_action = menu.addAction("Editar texto")
        connect_action = menu.addAction("Conectar fio a outro post-it")
        menu.addSeparator()

        color_map = {}
        for key, label in [
            ("yellow", "Amarelo"),
            ("cream", "Creme"),
            ("red", "Alerta (Vermelho)"),
            ("blue", "Arquivo (Azul)"),
            ("green", "Verde"),
        ]:
            color_map[menu.addAction(f"Cor: {label}")] = key

        menu.addSeparator()
        ungroup_action = menu.addAction("Desgrudar") if self.group is not None else None
        base_action = menu.addAction("Voltar à camada base") if self.layer > 0 else None
        delete_action = menu.addAction("Remover post-it")

        chosen = menu.exec(event.screenPos())
        if chosen == edit_action and self.on_edit_requested:
            self.on_edit_requested(self)
        elif chosen == connect_action and self.on_connect_requested:
            self.on_connect_requested(self)
        elif chosen is not None and chosen == ungroup_action and self.on_ungroup:
            self.on_ungroup(self)
        elif chosen is not None and chosen == base_action and self.on_reset_layer:
            self.on_reset_layer(self)
        elif chosen in color_map:
            self.color_key = color_map[chosen]
            self.update()
            if self.on_changed:
                self.on_changed()
        elif chosen == delete_action and self.on_delete_requested:
            self.on_delete_requested(self)

    def to_dict(self) -> dict:
        return {
            "id": self.note_id,
            "x": round(self.pos().x(), 1),
            "y": round(self.pos().y(), 1),
            "w": self.w,
            "h": self.h,
            "color": self.color_key,
            "title": self.title,
            "body": self.body,
            "layer": self.layer,
            "group": self.group,
        }


class PhotoItem(PostItItem):
    """Foto presa no quadro. Herda do post-it: fios, camadas, grudar e arrastar."""

    BORDER = 10
    BOTTOM = 26

    def __init__(self, image_path: str, angle: float, **kwargs):
        super().__init__(**kwargs)
        self.image_name = os.path.basename(image_path)
        self.image_path = image_path
        self.pixmap = QPixmap(image_path)
        # Gira em torno do alfinete
        self.setTransformOriginPoint(self.w / 2.0, 10.0)
        self.setRotation(angle)

    @classmethod
    def size_for(cls, img_w: int, img_h: int, width: float) -> tuple[float, float]:
        inner = width - 2 * cls.BORDER
        return width, round(inner * img_h / max(1, img_w) + cls.BORDER + cls.BOTTOM, 1)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        frame = QRectF(0, 0, self.w, self.h)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 115))
        painter.drawRect(frame.translated(5, 8))

        painter.setPen(
            QPen(
                QColor("#F59E0B") if self.isSelected() else QColor("#BFBAAE"),
                1.8 if self.isSelected() else 1.0,
            )
        )
        painter.setBrush(QColor("#F6F3EA"))
        painter.drawRect(frame)

        b = self.BORDER
        area = QRectF(b, b, self.w - 2 * b, self.h - b - self.BOTTOM)
        if self.pixmap.isNull():
            painter.setPen(QColor("#555555"))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, "imagem não encontrada")
        else:
            painter.drawPixmap(area, self.pixmap, QRectF(self.pixmap.rect()))

        if self.drop_target:
            painter.setPen(QPen(QColor("#FFFFFF"), 3, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(frame.adjusted(-5, -5, 5, 5))

        painter.setPen(QPen(QColor("#9C968A"), 1.4))
        for d in (5, 9, 13):
            painter.drawLine(QPointF(self.w - d, self.h - 3), QPointF(self.w - 3, self.h - d))

        draw_pin_3d(
            painter,
            QPointF(self.w / 2.0, 10.0),
            QColor("#DC2626"),
            radius=6.2,
            knot_angle_deg=self._knot_angle_deg,
            knot_color=self._knot_color,
        )

    def mouseMoveEvent(self, event) -> None:
        if not self._resizing or self.pixmap.isNull():
            super().mouseMoveEvent(event)
            return
        width = max(120.0, event.pos().x() + self._resize_offset.x())
        self.prepareGeometryChange()
        self.w, self.h = self.size_for(
            self.pixmap.width(), self.pixmap.height(), round(width, 1)
        )
        self.setTransformOriginPoint(self.w / 2.0, 10.0)
        self.update()
        if self.on_moved:
            self.on_moved(self, QPointF())

    def mouseDoubleClickEvent(self, event) -> None:
        event.accept()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu()
        connect_action = menu.addAction("Conectar fio")
        ungroup_action = menu.addAction("Desgrudar") if self.group is not None else None
        base_action = menu.addAction("Voltar à camada base") if self.layer > 0 else None
        delete_action = menu.addAction("Remover foto")
        chosen = menu.exec(event.screenPos())
        if chosen is None:
            return
        callbacks = {
            connect_action: self.on_connect_requested,
            ungroup_action: self.on_ungroup,
            base_action: self.on_reset_layer,
            delete_action: self.on_delete_requested,
        }
        callback = callbacks.get(chosen)
        if callback:
            callback(self)

    def to_dict(self) -> dict:
        data = super().to_dict()
        data.update(type="photo", image=self.image_name, angle=round(self.rotation(), 2))
        return data