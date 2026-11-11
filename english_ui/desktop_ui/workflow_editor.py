"""Registration workflow editor: preselection pool, graph canvas and inspector (S13).

The canvas is a native QGraphicsView. Nodes are draggable items with typed
input and output ports; edges are drawn from a named output port to the input
of another node. People can also do everything from the keyboard: Tab moves
between nodes, A opens the Add node menu, Delete removes the selection,
Ctrl+Z / Ctrl+Y undo and redo, F fits the graph, and every output port has a
"Leads to" chooser in the inspector.

Graph documents are validated, compiled, saved and run by the provider through
the `pool.*` and `workflow.*` contract operations. This module never imports
the service code; it renders what the provider returns.
"""

from __future__ import annotations

import copy
import uuid
from datetime import datetime

from PyQt5 import sip
from PyQt5.QtCore import QMimeData, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QDrag, QFont, QFontMetrics, QKeySequence, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGraphicsItem, QGraphicsObject,
    QGraphicsPathItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QScrollArea, QShortcut, QSplitter, QTabWidget,
    QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import icons
from .chrome import ModalPanel
from .datetime_picker import CAMPUS_TIMEZONE, DateTimeField
from .theme import Color, Metrics, polish_controls
from .widgets import Banner, Switch, make_field, muted_label, styled_button

SECTION_MIME = "application/x-campus-desk-section"
NODE_WIDTH = 232
HEADER_HEIGHT = 32
LINE_HEIGHT = 18
PORT_ROW = 24
PORT_RADIUS = 6
STATUS_HEIGHT = 24
LIVE_POLL_MS = 400
SAVE_DELAY_MS = 500
UNDO_LIMIT = 100
TYPE_ICONS = {"start": "node_start", "try": "node_try", "condition": "node_condition", "end": "node_end"}
TYPE_LABELS = {"start": "Scheduled Start", "try": "Try Section", "condition": "Condition", "end": "End"}
INPUTS = {"start": (), "try": (("in", "Run"),), "condition": (("in", "Check"),), "end": (("in", "Finish"),)}
OUTPUTS = {
    "start": (("next", "Start"),),
    "try": (("verified", "Verified success"), ("full", "Full"), ("conflict", "Conflict"),
            ("credit", "Credit or requirement"), ("rejected", "Other rejection")),
    "condition": (("true", "True"), ("false", "False"), ("unknown", "Unknown")),
    "end": (),
}
END_KINDS = (("completed", "Completed"), ("exhausted", "Alternatives exhausted"), ("review", "Review needed"))
METRICS = (("successes", "Confirmed successes in this run"), ("enrolled_credits", "Enrolled credits"),
           ("availability", "Known availability of a section"))
STATE_LABELS = {"queued": "Queued", "submitted": "Submitted", "processing": "Processing", "verified": "Verified",
                "rejected": "Rejected", "skipped": "Skipped", "paused": "Paused", "canceled": "Canceled",
                "uncertain": "Uncertain"}
OUTCOME_LABELS = dict(OUTPUTS["try"] + OUTPUTS["condition"]) | {
    "next": "Started", "busy": "Busy", "uncertain": "Uncertain", "completed": "Completed",
    "exhausted": "Alternatives exhausted", "review": "Review needed"}
ACTIVE_RUN = {"armed", "running", "waiting"}


def state_color(state):
    return {"verified": Color.AVAILABLE, "rejected": Color.CONFLICT, "paused": Color.CONFLICT,
            "uncertain": Color.FULL, "submitted": Color.ACCENT, "processing": Color.ACCENT}.get(state, Color.MUTED)


def ms(value):
    return "—" if value is None else f"{float(value):.0f} ms"


def section_title(section):
    if not section:
        return "Choose a section"
    head = " ".join(part for part in (section.get("course_number"), section.get("course_name")) if part)
    index = section.get("class_index")
    return f"{head} / Section {index}" if index else head or section.get("class_id", "")


def node_title(node):
    kind = node["type"]
    if kind == "try":
        section = node.get("section")
        if not section:
            return "Try a section"
        index = section.get("class_index")
        return f"Try {section.get('course_number')}" + (f" / Section {index}" if index else "")
    if kind == "end":
        label = node.get("label") or dict(END_KINDS).get(node.get("kind", "completed"), "Completed")
        return f"End: {label.lower()}"
    if kind == "condition":
        metric = node.get("metric", "successes")
        if metric == "availability":
            return f"If {node.get('section_id') or 'a section'} has open seats"
        name = dict(METRICS)[metric].lower()
        return f"If {name} {node.get('op', '>=')} {node.get('value', 1):g}"
    return "Scheduled Start"


def node_lines(node):
    """Short body lines shown on the canvas card."""
    kind = node["type"]
    if kind == "start":
        lines = []
        for key, prefix in (("start_at", "Starts"), ("deadline", "Stops")):
            value = node.get(key)
            if value:
                stamp = datetime.fromisoformat(value).astimezone(CAMPUS_TIMEZONE)
                lines.append(f"{prefix} {stamp:%Y-%m-%d %H:%M:%S}")
            elif key == "start_at":
                lines.append("Start time not set")
        lines.append("Asia/Shanghai" + (" · keeps awake" if node.get("keep_awake", True) else ""))
        return lines
    if kind == "try":
        section = node.get("section") or {}
        if not section:
            return ["No section chosen"]
        lines = [section.get("course_name") or ""]
        detail = " · ".join(part for part in (section.get("teacher"), section.get("place")) if part)
        if detail:
            lines.append(detail)
        return [line for line in lines if line]
    if kind == "condition":
        return ["Unknown values follow Unknown"]
    return ["Finishes the run"]


class NodeItem(QGraphicsObject):
    """One workflow node card with typed ports."""

    def __init__(self, page, node):
        super().__init__()
        self.page = page
        self.node = node
        self.edges = []
        self.issues = []
        self.run_state = None
        self.active = False
        self.press_pos = None
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemIsFocusable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setPos(node.get("x", 0), node.get("y", 0))
        self.setZValue(2)
        self.setToolTip(node_title(node))
        self.layout_rows()

    @property
    def node_id(self):
        return self.node["id"]

    def layout_rows(self):
        self.prepareGeometryChange()
        self.lines = node_lines(self.node)[:3]
        rows = max(len(INPUTS[self.node["type"]]), len(OUTPUTS[self.node["type"]]), 1)
        self.body_top = HEADER_HEIGHT + 6
        self.ports_top = self.body_top + LINE_HEIGHT * len(self.lines) + 4
        self.height = self.ports_top + rows * PORT_ROW + 6 + (STATUS_HEIGHT if self.run_state else 0)

    def boundingRect(self):  # noqa: N802 - Qt naming
        return QRectF(-PORT_RADIUS - 2, -2, NODE_WIDTH + 2 * PORT_RADIUS + 4, self.height + 4)

    def shape(self):
        path = QPainterPath()
        path.addRoundedRect(QRectF(-PORT_RADIUS, 0, NODE_WIDTH + 2 * PORT_RADIUS, self.height), 8, 8)
        return path

    def input_point(self, port="in"):
        return self.mapToScene(QPointF(0, self.ports_top + PORT_ROW / 2))

    def output_point(self, port):
        names = [name for name, _label in OUTPUTS[self.node["type"]]]
        row = names.index(port) if port in names else 0
        return self.mapToScene(QPointF(NODE_WIDTH, self.ports_top + row * PORT_ROW + PORT_ROW / 2))

    def port_at(self, local):
        """('out', port) or ('in', 'in') when a point is on a port handle."""
        for row, (name, _label) in enumerate(OUTPUTS[self.node["type"]]):
            center = QPointF(NODE_WIDTH, self.ports_top + row * PORT_ROW + PORT_ROW / 2)
            if (local - center).manhattanLength() <= PORT_RADIUS * 2.2:
                return "out", name
        if INPUTS[self.node["type"]]:
            center = QPointF(0, self.ports_top + PORT_ROW / 2)
            if (local - center).manhattanLength() <= PORT_RADIUS * 2.2:
                return "in", "in"
        return None

    def paint(self, painter, _option, _widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 0, NODE_WIDTH, self.height)
        radius = min(Metrics.RADIUS + 4, 10)
        errors = [issue for issue in self.issues if issue["level"] == "error"]
        border = QColor(Color.BORDER_STRONG)
        width = 1.0
        if errors:
            border, width = QColor(Color.FULL), 1.6
        if self.isSelected():
            border, width = QColor(Color.ACCENT), 2.0
        if self.active:
            glow = QColor(Color.ACCENT)
            glow.setAlpha(60)
            painter.setPen(QPen(glow, 6))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)
            border, width = QColor(Color.ACCENT), 2.0
        painter.setPen(QPen(border, width))
        painter.setBrush(QColor(Color.SURFACE))
        painter.drawRoundedRect(rect, radius, radius)
        header = QPainterPath()
        header.addRoundedRect(QRectF(0.5, 0.5, NODE_WIDTH - 1, HEADER_HEIGHT), radius, radius)
        header.addRect(QRectF(0.5, HEADER_HEIGHT / 2, NODE_WIDTH - 1, HEADER_HEIGHT / 2))
        painter.fillPath(header.simplified(), QColor(Color.HEADER))
        painter.setPen(QPen(QColor(Color.BORDER), 1))
        painter.drawLine(QPointF(1, HEADER_HEIGHT), QPointF(NODE_WIDTH - 1, HEADER_HEIGHT))
        tone = {"start": "accent", "try": "accent", "condition": "conflict", "end": "muted"}[self.node["type"]]
        icons.make_icon(TYPE_ICONS[self.node["type"]], tone).paint(painter, 10, 8, 16, 16)
        font = QFont(painter.font())
        font.setPixelSize(Metrics.FONT_SIZE)
        font.setWeight(QFont.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(Color.TEXT))
        metrics = QFontMetrics(font)
        title_width = NODE_WIDTH - 44 - (20 if errors else 0)
        painter.drawText(QRectF(32, 0, title_width, HEADER_HEIGHT), Qt.AlignVCenter | Qt.AlignLeft,
                         metrics.elidedText(node_title(self.node), Qt.ElideRight, int(title_width)))
        if errors:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(Color.FULL))
            painter.drawEllipse(QRectF(NODE_WIDTH - 26, 9, 16, 16))
            painter.setPen(QColor(Color.ON_ACCENT))
            small = QFont(font)
            small.setPixelSize(max(9, Metrics.FONT_SIZE - 3))
            painter.setFont(small)
            painter.drawText(QRectF(NODE_WIDTH - 26, 9, 16, 16), Qt.AlignCenter, str(len(errors)))
        body = QFont(font)
        body.setWeight(QFont.Normal)
        body.setPixelSize(max(10, Metrics.FONT_SIZE - 1))
        painter.setFont(body)
        body_metrics = QFontMetrics(body)
        painter.setPen(QColor(Color.MUTED))
        for index, line in enumerate(self.lines):
            painter.drawText(QRectF(12, self.body_top + index * LINE_HEIGHT, NODE_WIDTH - 24, LINE_HEIGHT),
                             Qt.AlignVCenter | Qt.AlignLeft,
                             body_metrics.elidedText(line, Qt.ElideRight, NODE_WIDTH - 24))
        port_issues = {issue.get("port") for issue in errors if issue.get("port")}
        for name, label in INPUTS[self.node["type"]]:
            center = QPointF(0, self.ports_top + PORT_ROW / 2)
            self._port(painter, center, False, False)
            painter.setPen(QColor(Color.TEXT))
            painter.drawText(QRectF(12, self.ports_top, 90, PORT_ROW), Qt.AlignVCenter | Qt.AlignLeft, label)
        connected = self.page.connected_ports(self.node_id)
        taken = self.page.taken_ports(self.node_id)
        for row, (name, label) in enumerate(OUTPUTS[self.node["type"]]):
            top = self.ports_top + row * PORT_ROW
            center = QPointF(NODE_WIDTH, top + PORT_ROW / 2)
            self._port(painter, center, name in connected, name in port_issues, name in taken)
            painter.setPen(QColor(Color.FULL if name in port_issues else
                                  Color.TEXT if name in connected else Color.MUTED))
            painter.drawText(QRectF(NODE_WIDTH - 172, top, 160, PORT_ROW), Qt.AlignVCenter | Qt.AlignRight, label)
        if self.run_state:
            state = self.run_state
            top = self.height - STATUS_HEIGHT - 2
            painter.setPen(QPen(QColor(Color.BORDER), 1))
            painter.drawLine(QPointF(8, top), QPointF(NODE_WIDTH - 8, top))
            painter.setPen(QColor(state_color(state["state"])))
            bold = QFont(body)
            bold.setWeight(QFont.DemiBold)
            painter.setFont(bold)
            text = STATE_LABELS.get(state["state"], state["state"].capitalize())
            if state.get("outcome") and state["outcome"] not in ("verified", "next", None) and \
                    state["state"] != "skipped":
                text += " · " + OUTCOME_LABELS.get(state["outcome"], state["outcome"])
            if state.get("total_ms") is not None:
                text += f" · {ms(state['total_ms'])}"
            elif state["state"] in ("submitted", "processing") and state.get("elapsed_ms") is not None:
                text += f" · {ms(state['elapsed_ms'])}"
            painter.drawText(QRectF(12, top, NODE_WIDTH - 24, STATUS_HEIGHT), Qt.AlignVCenter | Qt.AlignLeft, text)
        if self.hasFocus() and not self.isSelected():
            pen = QPen(QColor(Color.ACCENT_DEEP), 1.5, Qt.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-3, -3, 3, 3), radius + 3, radius + 3)

    def _port(self, painter, center, filled, error, active=False):
        color = QColor(Color.FULL if error else Color.ACCENT if filled or active else Color.BORDER_STRONG)
        painter.setPen(QPen(color, 1.6))
        painter.setBrush(color if filled else QColor(Color.SURFACE))
        painter.drawEllipse(center, PORT_RADIUS, PORT_RADIUS)

    def itemChange(self, change, value):  # noqa: N802 - Qt naming
        if change == QGraphicsItem.ItemPositionHasChanged:
            for edge in self.edges:
                edge.update_path()
        if change == QGraphicsItem.ItemSelectedHasChanged and value:
            QTimer.singleShot(0, lambda: self.page.node_selected(self.node_id))
        return super().itemChange(change, value)

    def mousePressEvent(self, event):  # noqa: N802 - Qt naming
        hit = self.port_at(event.pos())
        if hit and hit[0] == "out" and event.button() == Qt.LeftButton and self.page.editable():
            self.page.view.begin_connection(self, hit[1])
            event.accept()
            return
        self.press_pos = QPointF(self.pos())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt naming
        super().mouseReleaseEvent(event)
        if self.press_pos is not None and (self.pos() - self.press_pos).manhattanLength() > 1:
            self.page.nodes_moved()
        self.press_pos = None

    def focusInEvent(self, event):  # noqa: N802 - Qt naming
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):  # noqa: N802 - Qt naming
        super().focusOutEvent(event)
        self.update()


class EdgeItem(QGraphicsPathItem):
    """A connection from a named output port to a node input, labeled with the outcome."""

    def __init__(self, page, edge, source, target):
        super().__init__()
        self.page = page
        self.edge = edge
        self.source = source
        self.target = target
        self.taken = False
        self.setFlags(QGraphicsItem.ItemIsSelectable)
        self.setZValue(1)
        self.setAcceptHoverEvents(True)
        label = dict(OUTPUTS[source.node["type"]]).get(edge["source_port"], edge["source_port"])
        self.label = label
        self.setToolTip(f"{label} → {node_title(target.node)}")
        source.edges.append(self)
        target.edges.append(self)
        self.update_path()

    def update_path(self):
        start = self.source.output_point(self.edge["source_port"])
        end = self.target.input_point()
        bend = max(60.0, abs(end.x() - start.x()) * 0.5)
        path = QPainterPath(start)
        path.cubicTo(start + QPointF(bend, 0), end - QPointF(bend, 0), end)
        self.setPath(path)

    def boundingRect(self):  # noqa: N802 - Qt naming
        return super().boundingRect().adjusted(-60, -14, 60, 14)

    def shape(self):
        stroker = QPainterPath(self.path())
        from PyQt5.QtGui import QPainterPathStroker
        outline = QPainterPathStroker()
        outline.setWidth(10)
        return outline.createStroke(stroker)

    def paint(self, painter, _option, _widget=None):
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor(Color.ACCENT if self.taken or self.isSelected() else Color.BORDER_STRONG)
        width = 3.0 if self.taken else 2.0 if self.isSelected() else 1.6
        pen = QPen(color, width, Qt.DashLine if self.isSelected() and not self.taken else Qt.SolidLine)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(self.path())
        middle = self.path().pointAtPercent(0.5)
        font = QFont(painter.font())
        font.setPixelSize(max(10, Metrics.FONT_SIZE - 2))
        painter.setFont(font)
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(self.label) + 14
        pill = QRectF(middle.x() - width / 2, middle.y() - 10, width, 20)
        painter.setPen(QPen(color, 1))
        painter.setBrush(QColor(Color.SURFACE))
        painter.drawRoundedRect(pill, 10, 10)
        painter.setPen(QColor(Color.ACCENT if self.taken else Color.TEXT))
        painter.drawText(pill, Qt.AlignCenter, self.label)


class GraphView(QGraphicsView):
    """Canvas: pan by dragging the background, zoom with the wheel, connect by dragging from a port."""

    zoom_changed = pyqtSignal(float)

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setScene(QGraphicsScene(self))
        self.scene().setSceneRect(-4000, -4000, 8000, 8000)
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Workflow canvas")
        self.setAccessibleDescription("Tab moves between nodes. A adds a node. Delete removes the selection. "
                                      "F fits the graph. Ctrl+Z undoes.")
        self.pending = None
        self.panning = None
        self.scale_value = 1.0

    def drawBackground(self, painter, rect):  # noqa: N802 - Qt naming
        painter.fillRect(rect, QColor(Color.WINDOW))
        step = 24
        dot = QColor(Color.BORDER)
        painter.setPen(QPen(dot, 1.6))
        left = int(rect.left()) - int(rect.left()) % step
        top = int(rect.top()) - int(rect.top()) % step
        if self.scale_value < 0.45:
            return
        x = left
        while x < rect.right():
            y = top
            while y < rect.bottom():
                painter.drawPoint(QPointF(x, y))
                y += step
            x += step

    # ----- connection drag -------------------------------------------------

    def begin_connection(self, node, port):
        path = QGraphicsPathItem()
        path.setPen(QPen(QColor(Color.ACCENT), 2, Qt.DashLine))
        path.setZValue(5)
        self.scene().addItem(path)
        self.pending = (node, port, path)

    def _update_pending(self, scene_pos):
        node, port, path = self.pending
        start = node.output_point(port)
        bend = max(60.0, abs(scene_pos.x() - start.x()) * 0.5)
        line = QPainterPath(start)
        line.cubicTo(start + QPointF(bend, 0), scene_pos - QPointF(bend, 0), scene_pos)
        path.setPath(line)

    def node_at(self, scene_pos):
        for item in self.scene().items(scene_pos):
            if isinstance(item, NodeItem):
                return item
        return None

    def mousePressEvent(self, event):  # noqa: N802 - Qt naming
        if event.button() == Qt.MiddleButton or (event.button() == Qt.LeftButton and
                                                  self.itemAt(event.pos()) is None):
            self.panning = event.pos()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            if event.button() == Qt.LeftButton:
                self.scene().clearSelection()
                self.page.node_selected(None)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802 - Qt naming
        if self.pending:
            self._update_pending(self.mapToScene(event.pos()))
            event.accept()
            return
        if self.panning is not None:
            delta = event.pos() - self.panning
            self.panning = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802 - Qt naming
        if self.pending:
            node, port, path = self.pending
            self.pending = None
            self.scene().removeItem(path)
            target = self.node_at(self.mapToScene(event.pos()))
            if target is not None and target is not node and INPUTS[target.node["type"]]:
                self.page.connect_ports(node.node_id, port, target.node_id)
            event.accept()
            return
        if self.panning is not None:
            self.panning = None
            self.viewport().unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):  # noqa: N802 - Qt naming
        self.zoom_by(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)

    def zoom_by(self, factor):
        target = max(0.35, min(2.0, self.scale_value * factor))
        factor = target / self.scale_value
        self.scale(factor, factor)
        self.scale_value = target
        self.zoom_changed.emit(target)

    def fit(self):
        items = [item for item in self.scene().items() if isinstance(item, NodeItem)]
        if not items:
            return
        bounds = items[0].sceneBoundingRect()
        for item in items[1:]:
            bounds = bounds.united(item.sceneBoundingRect())
        self.resetTransform()
        self.scale_value = 1.0
        self.fitInView(bounds.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)
        self.scale_value = max(0.45, min(1.25, self.transform().m11()))
        self.resetTransform()
        self.scale(self.scale_value, self.scale_value)
        self.centerOn(bounds.center())
        self.zoom_changed.emit(self.scale_value)

    # ----- drop from the pool --------------------------------------------

    def dragEnterEvent(self, event):  # noqa: N802 - Qt naming
        if event.mimeData().hasFormat(SECTION_MIME) and self.page.editable():
            event.acceptProposedAction()

    def dragMoveEvent(self, event):  # noqa: N802 - Qt naming
        if event.mimeData().hasFormat(SECTION_MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802 - Qt naming
        key = bytes(event.mimeData().data(SECTION_MIME)).decode("utf-8")
        self.page.add_try(key, self.mapToScene(event.pos()))
        event.acceptProposedAction()

    # ----- keyboard --------------------------------------------------------

    def focusNextPrevChild(self, forward):  # noqa: N802 - Qt naming
        nodes = self.page.ordered_items()
        if not nodes:
            return super().focusNextPrevChild(forward)
        current = self.scene().focusItem()
        index = nodes.index(current) if current in nodes else -1
        index = index + (1 if forward else -1)
        if index < 0 or index >= len(nodes):
            self.scene().clearSelection()
            self.scene().setFocusItem(None)
            return super().focusNextPrevChild(forward)
        self.scene().clearSelection()
        nodes[index].setSelected(True)
        nodes[index].setFocus()
        self.ensureVisible(nodes[index])
        return True

    def keyPressEvent(self, event):  # noqa: N802 - Qt naming
        key = event.key()
        selected = [item for item in self.scene().selectedItems() if isinstance(item, NodeItem)]
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.page.delete_selection()
        elif key == Qt.Key_A and not event.modifiers():
            self.page.show_add_menu(self.mapToGlobal(self.viewport().rect().center()))
        elif key == Qt.Key_F and not event.modifiers():
            self.fit()
        elif key in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom_by(1.15)
        elif key == Qt.Key_Minus:
            self.zoom_by(1 / 1.15)
        elif key in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and selected and self.page.editable():
            step = 40 if event.modifiers() & Qt.ShiftModifier else 10
            dx = {Qt.Key_Left: -step, Qt.Key_Right: step}.get(key, 0)
            dy = {Qt.Key_Up: -step, Qt.Key_Down: step}.get(key, 0)
            self.page.push_undo()
            for item in selected:
                item.moveBy(dx, dy)
            self.page.nodes_moved(record=False)
        elif key == Qt.Key_Escape:
            self.scene().clearSelection()
            self.page.node_selected(None)
        else:
            super().keyPressEvent(event)


class PoolList(QListWidget):
    """Preselection pool; usable entries can be dragged onto the canvas."""

    def __init__(self):
        super().__init__()
        self.setObjectName("picker")
        self.setDragEnabled(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setAccessibleName("Preselection pool")
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def startDrag(self, _actions):  # noqa: N802 - Qt naming
        item = self.currentItem()
        if item is None or not item.data(Qt.UserRole + 1):
            return
        mime = QMimeData()
        mime.setData(SECTION_MIME, item.data(Qt.UserRole).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec_(Qt.CopyAction)


class WorkflowPage(QWidget):
    """Registration queue route: named workflows, pool, canvas and inspector."""

    def __init__(self, window, key="queue"):
        super().__init__()
        self.window = window
        self.key = key
        self.tr = window.tr_text
        self.generation = 0
        self.action_running = False
        self.loading = False
        self.loaded = False
        self.total = None
        self.workflows = []
        self.current_id = None
        self.graph = None
        self.diagnostics = []
        self.preview = []
        self.run = None
        self.run_source = None
        self.state = "draft"
        self.pool = []
        self.items = {}
        self.edge_items = []
        self._retired_items = []
        self._inspector_node = None
        self.undo_stack = []
        self.redo_stack = []
        self.selected_id = None
        self.dirty = False
        self.saving = False
        self.validate_seq = 0
        self.compact = None
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(self.save)
        self.live_timer = QTimer(self)
        self.live_timer.setInterval(LIVE_POLL_MS)
        self.live_timer.timeout.connect(self.poll_run)
        self._build()

    # ----- layout ------------------------------------------------------------

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 12, 20, 10)
        root.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(8)
        title = QLabel(self.tr("page.queue", "Registration queue"))
        title.setObjectName("pageTitle")
        top.addWidget(title)
        top.addSpacing(8)
        self.picker = QComboBox()
        self.picker.setAccessibleName("Workflow")
        self.picker.setMinimumWidth(180)
        self.picker.activated.connect(self._picked)
        top.addWidget(self.picker, 1)
        self.new_button = self._tool("new", "New workflow", self.create)
        self.rename_button = self._tool("rename", "Rename workflow", self.rename)
        self.delete_button = self._tool("delete", "Delete workflow", self.delete)
        for widget in (self.new_button, self.rename_button, self.delete_button):
            top.addWidget(widget)
        top.addSpacing(6)
        self.state_label = QLabel("")
        self.state_label.setObjectName("eyebrow")
        self.state_label.setAccessibleName("Run state")
        top.addWidget(self.state_label)
        root.addLayout(top)
        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.dry_button = styled_button("Dry run", "dry_run", tooltip="Walk the plan offline; nothing is sent.")
        dry_menu = QMenu(self.dry_button)
        dry_menu.addAction("Use last observed seats", lambda: self.dry_run({}))
        dry_menu.addAction("Assume every section is confirmed", lambda: self.dry_run(None))
        self.dry_button.setMenu(dry_menu)
        self.arm_button = styled_button("Arm", "arm", "primary", "Freeze this revision and run it at the start time.")
        self.arm_button.clicked.connect(self.arm)
        self.disarm_button = styled_button("Disarm", "disarm")
        self.disarm_button.clicked.connect(self.disarm)
        self.stop_button = styled_button("Stop", "stop_run", "danger",
                                         "Block new requests. A request already sent is still verified.")
        self.stop_button.clicked.connect(self.stop)
        self.late_button = styled_button("Start late", "arm")
        self.late_button.clicked.connect(self.start_late)
        self.resume_button = styled_button("Resume", "resume")
        self.resume_button.clicked.connect(self.resume)
        self.checks_button = styled_button("Checks", "test", tooltip="Read-only connection check, or the separately "
                                                                   "confirmed test enrollment")
        checks = QMenu(self.checks_button)
        checks.addAction("Check connection (read-only)", self.check_connection)
        checks.addAction("Test enrollment\u2026", self.test_enrollment)
        self.checks_button.setMenu(checks)
        for widget in (self.dry_button, self.arm_button, self.disarm_button, self.stop_button, self.late_button,
                       self.resume_button, self.checks_button):
            controls.addWidget(widget)
        controls.addStretch(1)
        self.saved_label = muted_label("")
        controls.addWidget(self.saved_label)
        root.addLayout(controls)
        self.banner = Banner(self.tr("action.dismiss", "Dismiss"))
        root.addWidget(self.banner)
        self.status = muted_label("")
        self.status.hide()

        self.split = QSplitter(Qt.Horizontal)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self._pool_panel())
        self.center = QSplitter(Qt.Horizontal)
        self.center.setChildrenCollapsible(False)
        self.center.addWidget(self._canvas_panel())
        self.center.addWidget(self._inspector_panel())
        self.center.setStretchFactor(0, 3)
        self.center.setStretchFactor(1, 2)
        self.split.addWidget(self.center)
        self.split.setStretchFactor(0, 0)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([250, 1000])
        self.center.setSizes([680, 370])
        root.addWidget(self.split, 1)
        QShortcut(QKeySequence.Undo, self, self.undo)
        QShortcut(QKeySequence("Ctrl+Y"), self, self.redo)
        QShortcut(QKeySequence("Ctrl+Shift+Z"), self, self.redo)
        polish_controls(self)
        self.update_controls()

    def _tool(self, icon, text, callback):
        tool = QToolButton()
        tool.setAccessibleName(text)
        tool.setToolTip(text)
        tool.setAutoRaise(True)
        icons.bind_icon(tool, icon)
        tool.clicked.connect(callback)
        return tool

    def _pool_panel(self):
        panel = QFrame()
        panel.setObjectName("band")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        head = QHBoxLayout()
        title = QLabel("Preselection pool")
        title.setObjectName("sectionTitle")
        head.addWidget(title, 1)
        self.pool_count = muted_label("")
        head.addWidget(self.pool_count)
        layout.addLayout(head)
        hint = muted_label("Add sections from the Catalog. Drag one onto the canvas, or choose it in a Try Section "
                           "node. Adding saves locally; nothing is sent.", wrap=True)
        layout.addWidget(hint)
        self.pool_search = make_field("Search the pool", "search")
        self.pool_search.setAccessibleName("Search the pool")
        self.pool_search.textChanged.connect(self.render_pool)
        layout.addWidget(self.pool_search)
        self.pool_list = PoolList()
        self.pool_list.itemDoubleClicked.connect(lambda item: self.add_try(item.data(Qt.UserRole), None))
        layout.addWidget(self.pool_list, 1)
        row = QHBoxLayout()
        self.pool_add = styled_button("Add to canvas", "new")
        self.pool_add.clicked.connect(self._add_selected_pool)
        self.pool_remove = styled_button("Remove", "delete")
        self.pool_remove.clicked.connect(self._remove_pool)
        row.addWidget(self.pool_add)
        row.addWidget(self.pool_remove)
        layout.addLayout(row)
        panel.setMinimumWidth(220)
        self.pool_panel = panel
        return panel

    def _canvas_panel(self):
        panel = QFrame()
        panel.setObjectName("band")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 6, 8, 6)
        bar.setSpacing(4)
        self.add_button = styled_button("Add node", "new", tooltip="Add a node (A)")
        add_menu = QMenu(self.add_button)
        add_menu.addAction(icons.make_icon("node_try", "accent"), "Try Section", lambda: self.add_node("try"))
        add_menu.addAction(icons.make_icon("node_condition", "conflict"), "Condition",
                           lambda: self.add_node("condition"))
        add_menu.addAction(icons.make_icon("node_end"), "End", lambda: self.add_node("end"))
        self.add_button.setMenu(add_menu)
        self.add_menu = add_menu
        bar.addWidget(self.add_button)
        self.pool_toggle = styled_button("Pool", "pool", tooltip="Show or hide the preselection pool")
        self.pool_toggle.setCheckable(True)
        self.pool_toggle.toggled.connect(lambda shown: self.pool_panel.setVisible(shown))
        self.pool_toggle.hide()
        bar.addWidget(self.pool_toggle)
        self.undo_button = self._tool("undo", "Undo (Ctrl+Z)", self.undo)
        self.redo_button = self._tool("redo", "Redo (Ctrl+Y)", self.redo)
        bar.addWidget(self.undo_button)
        bar.addWidget(self.redo_button)
        bar.addStretch(1)
        self.zoom_label = muted_label("100%")
        bar.addWidget(self.zoom_label)
        bar.addWidget(self._tool("zoom_out", "Zoom out (-)", lambda: self.view.zoom_by(1 / 1.15)))
        bar.addWidget(self._tool("zoom_in", "Zoom in (+)", lambda: self.view.zoom_by(1.15)))
        bar.addWidget(self._tool("fit", "Fit to view (F)", lambda: self.view.fit()))
        layout.addLayout(bar)
        self.view = GraphView(self)
        self.view.zoom_changed.connect(lambda value: self.zoom_label.setText(f"{value * 100:.0f}%"))
        layout.addWidget(self.view, 1)
        self.canvas_hint = muted_label("Drag from an output port to a node to connect. Drag the background to pan; "
                                       "use the wheel to zoom.", wrap=True)
        self.canvas_hint.setContentsMargins(10, 4, 10, 6)
        layout.addWidget(self.canvas_hint)
        return panel

    def _inspector_panel(self):
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setMinimumWidth(280)
        self.node_scroll = QScrollArea()
        self.node_scroll.setWidgetResizable(True)
        self.node_scroll.setFrameShape(QFrame.NoFrame)
        self.node_scroll.setObjectName("pageScroll")
        self.node_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabs.addTab(self.node_scroll, "Node")
        plan = QWidget()
        plan_layout = QVBoxLayout(plan)
        plan_layout.setContentsMargins(10, 10, 10, 10)
        plan_layout.setSpacing(8)
        plan_layout.addWidget(self._heading("Checks"))
        self.issue_list = QListWidget()
        self.issue_list.setObjectName("picker")
        self.issue_list.setAccessibleName("Workflow checks")
        self.issue_list.setWordWrap(True)
        self.issue_list.itemActivated.connect(self._issue_picked)
        self.issue_list.itemClicked.connect(self._issue_picked)
        plan_layout.addWidget(self.issue_list, 2)
        plan_layout.addWidget(self._heading("Effective plan"))
        self.preview_label = QLabel("")
        self.preview_label.setWordWrap(True)
        self.preview_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.preview_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        preview_scroll = QScrollArea()
        preview_scroll.setWidgetResizable(True)
        preview_scroll.setFrameShape(QFrame.NoFrame)
        preview_scroll.setObjectName("pageScroll")
        preview_scroll.setWidget(self.preview_label)
        plan_layout.addWidget(preview_scroll, 3)
        self.tabs.addTab(plan, "Plan")
        run = QWidget()
        run_layout = QVBoxLayout(run)
        run_layout.setContentsMargins(10, 10, 10, 10)
        run_layout.setSpacing(6)
        self.run_title = self._heading("No run yet")
        run_layout.addWidget(self.run_title)
        self.run_reason = muted_label("", wrap=True)
        run_layout.addWidget(self.run_reason)
        self.run_tree = QTreeWidget()
        self.run_tree.setRootIsDecorated(False)
        self.run_tree.setHeaderLabels(["Node", "State"])
        self.run_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.run_tree.setWordWrap(True)
        self.run_tree.setAccessibleName("Run timeline")
        self.run_tree.setAlternatingRowColors(False)
        self.run_tree.itemClicked.connect(lambda item: self.select_node(item.data(0, Qt.UserRole)))
        run_layout.addWidget(self.run_tree, 1)
        legend = muted_label("Submit: enrollment request until the service answers. Poll: processing-state reads. "
                             "Verify: exact section ID found in the enrolled list. Total: the executor's elapsed time "
                             "for the node. The same stages are listed in Execution activity.", wrap=True)
        run_layout.addWidget(legend)
        self.tabs.addTab(run, "Run")
        return self.tabs

    def _heading(self, text):
        label = QLabel(text)
        label.setObjectName("sectionTitle")
        return label

    def resizeEvent(self, event):  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        compact = self.width() < 980
        if compact != self.compact:
            self.compact = compact
            self.center.setOrientation(Qt.Vertical if compact else Qt.Horizontal)
            self.pool_toggle.setVisible(compact)
            self.pool_panel.setVisible(not compact or self.pool_toggle.isChecked())
            self.canvas_hint.setVisible(not compact)
            if compact:
                self.center.setSizes([max(260, self.height() // 2), max(200, self.height() // 3)])

    # ----- contract-page interface --------------------------------------------

    @property
    def rows(self):
        """Loaded records, for the shared page checks: the graph's nodes."""
        return list((self.graph or {}).get("nodes", []))

    def focus_search(self):
        if self.pool_panel.isVisible():
            self.pool_search.setFocus()
        else:
            self.view.setFocus()

    def render(self, _rows):
        self.graph = None
        self.run = None
        self._rebuild()

    def refresh_theme(self):
        for item in self.view.scene().items():
            item.update()
        self.view.viewport().update()
        self.render_pool()
        self._render_run()
        self.banner.refresh_icon()

    def refresh(self):
        generation = self.generation
        self.loading = True
        self.window.request("workflow.list", {}, lambda data, error: self._listed(data, error, generation))
        self.window.request("pool.list", {"keyword": "", "cursor": None, "limit": 100},
                            lambda data, error: self._pooled(data, error, generation))

    def _report(self, error):
        self.banner.show_message(self.window.error_text(error), "error")

    def _listed(self, data, error, generation):
        if generation != self.generation:
            return
        self.loading = False
        if error:
            self._report(error)
            return
        self.loaded = True
        self.workflows = data["items"]
        self.total = len(self.workflows)
        if not self.workflows:
            self.window.request("workflow.create", {"name": "Registration workflow"},
                                lambda result, problem: self.refresh() if not problem else self._report(problem))
            return
        ids = [row["id"] for row in self.workflows]
        if self.current_id not in ids:
            self.current_id = ids[0]
        self.picker.blockSignals(True)
        self.picker.clear()
        for row in self.workflows:
            note = " (migrated queue)" if row.get("migrated") else ""
            self.picker.addItem(f"{row['name']}{note} · {row['state']}", row["id"])
        self.picker.setCurrentIndex(ids.index(self.current_id))
        self.picker.blockSignals(False)
        self.load_workflow(self.current_id)

    def _pooled(self, data, error, generation):
        if generation != self.generation:
            return
        if error:
            self._report(error)
            return
        self.pool = data["items"]
        self.render_pool()
        if self.selected_id:
            self._render_inspector()

    def _picked(self, index):
        workflow_id = self.picker.itemData(index)
        if workflow_id and workflow_id != self.current_id:
            self.flush()
            self.current_id = workflow_id
            self.undo_stack.clear()
            self.redo_stack.clear()
            self.load_workflow(workflow_id)

    def load_workflow(self, workflow_id, *, keep_view=False):
        generation = self.generation
        self.window.request("workflow.get", {"id": workflow_id},
                            lambda data, error: self._loaded(data, error, generation, keep_view))

    def _loaded(self, data, error, generation, keep_view):
        if generation != self.generation:
            return
        if error:
            self._report(error)
            return
        if data["workflow"]["id"] != self.current_id:
            return
        self.graph = data["workflow"]
        self.diagnostics = data["diagnostics"]
        self.preview = data["preview"]
        self.state = data["workflow"].get("state", "draft")
        self.run = data["run"]
        self.run_source = "run" if self.run else None
        self.dirty = False
        self._rebuild()
        if not keep_view:
            QTimer.singleShot(0, self.view.fit)
        self._render_checks()
        self._render_run()
        self.update_controls()
        self._sync_live()

    # ----- pool --------------------------------------------------------------

    def render_pool(self):
        keyword = self.pool_search.text().strip().casefold()
        self.pool_list.clear()
        shown = 0
        for row in self.pool:
            haystack = " ".join(str(row.get(name, "")) for name in ("code", "course", "section", "teacher",
                                                                  "category")).casefold()
            if keyword and keyword not in haystack:
                continue
            shown += 1
            seats = row.get("seats") or ""
            text = (f"{row['code']} · Section {row['section']}\n{row['course']}\n"
                    f"{row['teacher']} · {seats} · {row['state']}")
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, row["id"])
            item.setData(Qt.UserRole + 1, bool(row.get("usable")))
            observed = row.get("observed_at") or ""
            item.setToolTip(f"{row['label']}\nMeeting: {row.get('meeting') or 'Not listed'}\n"
                            f"Category: {row.get('category')}\nConflict: {row.get('conflict_state')}\n"
                            f"Observed: {observed[:19].replace('T', ' ')} UTC\nRound: {row.get('batch')}")
            tone = ("full" if row["state"].startswith(("Full", "Other round", "Read-only")) else
                    "conflict" if row["state"].startswith(("Conflict", "Unknown")) else "available")
            item.setIcon(icons.make_icon({"full": "full", "conflict": "conflict", "available": "available"}[tone],
                                         tone))
            if not row.get("usable"):
                item.setForeground(QColor(Color.MUTED))
            self.pool_list.addItem(item)
        self.pool_count.setText(f"{shown} of {len(self.pool)}" if keyword else
                                f"{len(self.pool)} section{'s' if len(self.pool) != 1 else ''}")

    def pool_row(self, key):
        return next((row for row in self.pool if row["id"] == key), None)

    def _add_selected_pool(self):
        item = self.pool_list.currentItem()
        if item is not None:
            self.add_try(item.data(Qt.UserRole), None)

    def _remove_pool(self):
        item = self.pool_list.currentItem()
        if item is None:
            return
        self.window.request("pool.remove", {"id": item.data(Qt.UserRole)},
                            lambda _data, error: self._report(error) if error else self.refresh_pool())

    def refresh_pool(self):
        generation = self.generation
        self.window.request("pool.list", {"keyword": "", "cursor": None, "limit": 100},
                            lambda data, error: self._pooled(data, error, generation))

    # ----- graph editing -------------------------------------------------------

    def editable(self):
        return self.graph is not None and self.state not in ("armed", "running", "paused")

    def push_undo(self):
        if self.graph is None:
            return
        self.undo_stack.append(copy.deepcopy({"nodes": self.graph["nodes"], "edges": self.graph["edges"]}))
        del self.undo_stack[:-UNDO_LIMIT]
        self.redo_stack.clear()
        self.update_controls()

    def _restore(self, source, target):
        if not source or not self.editable():
            return
        target.append(copy.deepcopy({"nodes": self.graph["nodes"], "edges": self.graph["edges"]}))
        snapshot = source.pop()
        self.graph["nodes"], self.graph["edges"] = snapshot["nodes"], snapshot["edges"]
        if self.selected_id and self.selected_id not in {node["id"] for node in self.graph["nodes"]}:
            self.selected_id = None
        self.changed(rebuild=True)

    def undo(self):
        self._restore(self.undo_stack, self.redo_stack)

    def redo(self):
        self._restore(self.redo_stack, self.undo_stack)

    def changed(self, rebuild=True):
        self.dirty = True
        if rebuild:
            self._rebuild()
        self.saved_label.setText("Unsaved changes")
        self.save_timer.start(SAVE_DELAY_MS)
        self.update_controls()

    def flush(self):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save()

    def save(self):
        if self.graph is None or not self.dirty:
            return
        if self.saving:
            self.save_timer.start(SAVE_DELAY_MS)
            return
        self.saving = True
        self.dirty = False
        graph = {"id": self.graph["id"], "nodes": copy.deepcopy(self.graph["nodes"]),
                 "edges": copy.deepcopy(self.graph["edges"])}
        params = {"id": self.graph["id"], "revision": self.graph["revision"], "graph": graph}
        generation = self.generation
        self.window.request("workflow.save", params, lambda data, error: self._saved(data, error, generation))

    def _saved(self, data, error, generation):
        self.saving = False
        if generation != self.generation or self.graph is None:
            return
        if error:
            self.dirty = True
            self._report(error)
            self.saved_label.setText("Not saved")
            return
        self.graph["revision"] = int(data["message_args"]["revision"])
        self.saved_label.setText(f"Saved · revision {self.graph['revision']}")
        self.validate_now(generation)
        if self.dirty:
            self.save_timer.start(SAVE_DELAY_MS)

    def validate_now(self, generation=None):
        """Ask the provider for checks and the plan preview; only the newest answer is applied."""
        generation = self.generation if generation is None else generation
        self.validate_seq += 1
        sequence = self.validate_seq
        params = {"graph": {"id": self.graph["id"], "nodes": copy.deepcopy(self.graph["nodes"]),
                            "edges": copy.deepcopy(self.graph["edges"])}}
        self.window.request("workflow.validate", params,
                            lambda result, problem: self._validated(result, problem, generation, sequence))

    def _validated(self, data, error, generation, sequence=None):
        if sip.isdeleted(self) or generation != self.generation or error or (
                sequence is not None and sequence != self.validate_seq):
            return
        self.diagnostics = data["diagnostics"]
        self.preview = data["preview"]
        self._apply_issues()
        self._render_checks()
        if self.selected_id:
            self._render_issue_notes()
        self.update_controls()

    def new_node(self, kind, position=None):
        node = {"id": f"{kind}-{uuid.uuid4().hex[:8]}", "type": kind}
        if kind == "condition":
            node.update(metric="successes", op=">=", value=1)
        elif kind == "end":
            node.update(kind="completed")
        elif kind == "try":
            node.update(section=None, busy_retries=1)
        if position is None:
            center = self.view.mapToScene(self.view.viewport().rect().center())
            offset = 24 * (len(self.graph["nodes"]) % 5)
            position = QPointF(center.x() - NODE_WIDTH / 2 + offset, center.y() - 60 + offset)
        node.update(x=round(position.x()), y=round(position.y()))
        return node

    def add_node(self, node_type, position=None, **fields):
        if not self.editable():
            self._locked()
            return None
        self.push_undo()
        node = self.new_node(node_type, position)
        node.update(fields)
        self.graph["nodes"].append(node)
        self.selected_id = node["id"]
        self.changed()
        self.select_node(node["id"])
        return node["id"]

    def add_try(self, key, position):
        row = self.pool_row(key)
        if row is None:
            return None
        if not row.get("usable"):
            self.banner.show_message(f"{row['label']} is {row['state'].lower()} and cannot be used in this round.",
                                     "warn")
            return None
        return self.add_node("try", position, section=dict(row["section_data"]))

    def show_add_menu(self, global_pos):
        if self.editable():
            self.add_menu.exec_(global_pos)

    def connect_ports(self, source, port, target):
        if not self.editable() or source == target:
            return
        self.push_undo()
        self.graph["edges"] = [edge for edge in self.graph["edges"]
                               if not (edge["source"] == source and edge["source_port"] == port)]
        if target:
            self.graph["edges"].append({"id": f"edge-{uuid.uuid4().hex[:8]}", "source": source, "source_port": port,
                                        "target": target, "target_port": "in"})
        self.changed()
        if self.selected_id:
            self._render_inspector()

    def delete_selection(self):
        if not self.editable():
            self._locked()
            return
        nodes = {item.node_id for item in self.view.scene().selectedItems() if isinstance(item, NodeItem)}
        edges = {item.edge["id"] for item in self.view.scene().selectedItems() if isinstance(item, EdgeItem)}
        nodes = {node_id for node_id in nodes if self.node(node_id)["type"] != "start"}
        if not nodes and not edges:
            return
        self.push_undo()
        self.graph["nodes"] = [node for node in self.graph["nodes"] if node["id"] not in nodes]
        self.graph["edges"] = [edge for edge in self.graph["edges"] if edge["id"] not in edges
                               and edge["source"] not in nodes and edge["target"] not in nodes]
        if self.selected_id in nodes:
            self.selected_id = None
        self.changed()
        self._render_inspector()

    def nodes_moved(self, record=True):
        if not self.editable():
            for node_id, item in self.items.items():
                node = self.node(node_id)
                item.setPos(node["x"], node["y"])
            self._locked()
            return
        if record:
            self.push_undo()
        for node_id, item in self.items.items():
            node = self.node(node_id)
            node["x"], node["y"] = round(item.pos().x()), round(item.pos().y())
        self.changed(rebuild=False)

    def update_node(self, node_id, **fields):
        if not self.editable():
            self._locked()
            return
        self.push_undo()
        self.node(node_id).update(fields)
        self.changed()

    def _locked(self):
        self.banner.show_message("This workflow is armed or running. Disarm it to edit the graph.", "info")

    def node(self, node_id):
        return next((node for node in self.graph["nodes"] if node["id"] == node_id), None)

    def connected_ports(self, node_id):
        return {edge["source_port"] for edge in (self.graph or {}).get("edges", []) if edge["source"] == node_id}

    def taken_ports(self, node_id):
        if not self.run:
            return set()
        return {port for source, port, _target in self.run.get("edges", []) if source == node_id}

    def ordered_items(self):
        return sorted(self.items.values(), key=lambda item: (item.pos().x(), item.pos().y()))

    def target_of(self, node_id, port):
        return next((edge["target"] for edge in self.graph["edges"]
                     if edge["source"] == node_id and edge["source_port"] == port), None)

    # ----- scene -------------------------------------------------------------

    def _rebuild(self):
        scene = self.view.scene()
        self._retire_scene_items(scene)
        self.items, self.edge_items = {}, []
        if self.graph is None:
            self._render_inspector()
            return
        for node in self.graph["nodes"]:
            item = NodeItem(self, node)
            item.setFlag(QGraphicsItem.ItemIsMovable, self.editable())
            scene.addItem(item)
            self.items[node["id"]] = item
        for edge in self.graph["edges"]:
            source, target = self.items.get(edge["source"]), self.items.get(edge["target"])
            if source and target:
                edge_item = EdgeItem(self, edge, source, target)
                scene.addItem(edge_item)
                self.edge_items.append(edge_item)
        self._apply_issues()
        self._apply_run()
        if self.selected_id in self.items:
            self.items[self.selected_id].setSelected(True)
        self._render_inspector()

    def _retire_scene_items(self, scene):
        """Detach the old items and delete them after the current event.

        A rebuild can start inside an item's or the view's own mouse or key handler (connecting a port,
        deleting a node); deleting those items synchronously would free them while Qt is still using them.
        """
        retired = [item for item in scene.items() if item.parentItem() is None]
        for item in retired:
            scene.removeItem(item)
        self._retired_items.extend(retired)
        QTimer.singleShot(0, self._retired_items.clear)

    def _apply_issues(self):
        for node_id, item in self.items.items():
            item.issues = [issue for issue in self.diagnostics if issue.get("node") == node_id]
            item.setToolTip("\n".join([node_title(item.node)] + [issue["message"] for issue in item.issues]))
            item.update()

    def _apply_run(self):
        run = self.run
        nodes = (run or {}).get("nodes", {})
        taken = {(source, port, target) for source, port, target in (run or {}).get("edges", [])}
        for node_id, item in self.items.items():
            state = nodes.get(node_id)
            item.run_state = state if state and (run.get("state") != "armed" or state["state"] != "queued") else \
                (state if run and run.get("state") in ACTIVE_RUN else None)
            item.active = bool(run and run.get("active") == node_id and run.get("state") in ("running", "paused"))
            item.layout_rows()
            item.update()
            for edge in item.edges:
                edge.update_path()
        for edge in self.edge_items:
            edge.taken = (edge.edge["source"], edge.edge["source_port"], edge.edge["target"]) in taken
            edge.update()

    def select_node(self, node_id):
        if node_id not in self.items:
            return
        self.view.scene().clearSelection()
        self.items[node_id].setSelected(True)
        self.view.ensureVisible(self.items[node_id], 40, 40)
        self.node_selected(node_id)

    def node_selected(self, node_id):
        if sip.isdeleted(self):
            return
        if node_id == self.selected_id and node_id is not None:
            return
        self.selected_id = node_id
        if node_id:
            self.tabs.setCurrentIndex(0)
        self._render_inspector()

    # ----- inspector --------------------------------------------------------

    def _render_inspector(self):
        # A node-list inspector has no issue layout. Clear the reference before
        # its previous content is retired and a validation response can arrive.
        self.issue_notes = None
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        node = self.node(self.selected_id) if self.graph and self.selected_id else None
        if node is None:
            layout.addWidget(self._heading("Nodes"))
            layout.addWidget(muted_label("Select a node on the canvas or in this list. Tab moves between nodes "
                                         "on the canvas.", wrap=True))
            nodes = QListWidget()
            nodes.setObjectName("picker")
            nodes.setAccessibleName("Workflow nodes")
            for item in self.ordered_items():
                entry = QListWidgetItem(icons.make_icon(TYPE_ICONS[item.node["type"]]), node_title(item.node))
                entry.setData(Qt.UserRole, item.node_id)
                nodes.addItem(entry)
            nodes.itemActivated.connect(lambda entry: self.select_node(entry.data(Qt.UserRole)))
            nodes.itemClicked.connect(lambda entry: self.select_node(entry.data(Qt.UserRole)))
            layout.addWidget(nodes, 1)
            self._show_inspector(content, None)
            return
        editable = self.editable()
        head = QHBoxLayout()
        badge = QLabel()
        badge.setPixmap(icons.make_icon(TYPE_ICONS[node["type"]], "accent").pixmap(18, 18))
        head.addWidget(badge)
        title = QLabel(node_title(node))
        title.setObjectName("detailTitle")
        title.setWordWrap(True)
        head.addWidget(title, 1)
        layout.addLayout(head)
        layout.addWidget(muted_label(TYPE_LABELS[node["type"]]))
        self.issue_notes = QVBoxLayout()
        layout.addLayout(self.issue_notes)
        self._render_issue_notes()
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        getattr(self, f"_inspect_{node['type']}")(node, form, layout, editable)
        layout.addLayout(form)
        for combo in content.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        if OUTPUTS[node["type"]]:
            layout.addWidget(self._heading("Connections"))
            layout.addWidget(muted_label("Each outcome leads to one node. Leave an outcome unconnected to pause for "
                                         "review.", wrap=True))
            connections = QFormLayout()
            connections.setRowWrapPolicy(QFormLayout.WrapLongRows)
            for port, label in OUTPUTS[node["type"]]:
                combo = QComboBox()
                combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                combo.setMinimumContentsLength(8)
                combo.setAccessibleName(f"{label} leads to")
                combo.addItem("Not connected", "")
                for other in self.ordered_items():
                    if other.node_id != node["id"] and INPUTS[other.node["type"]]:
                        combo.addItem(node_title(other.node), other.node_id)
                current = self.target_of(node["id"], port) or ""
                combo.setCurrentIndex(max(0, combo.findData(current)))
                combo.setEnabled(editable)
                combo.activated.connect(lambda index, port=port, combo=combo:
                                        self.connect_ports(node["id"], port, combo.itemData(index) or None))
                connections.addRow(label, combo)
            layout.addLayout(connections)
        state = (self.run or {}).get("nodes", {}).get(node["id"])
        if state:
            layout.addWidget(self._heading("Run progress"))
            text = STATE_LABELS.get(state["state"], state["state"])
            if state.get("outcome"):
                text += " · " + OUTCOME_LABELS.get(state["outcome"], state["outcome"])
            status = QLabel(text)
            status.setStyleSheet(f"color: {state_color(state['state'])}; font-weight: 600;")
            layout.addWidget(status)
            if node["type"] == "try":
                layout.addWidget(muted_label(f"Submit {ms(state.get('submit_ms'))} · Poll {ms(state.get('poll_ms'))}"
                                             f" ({state.get('polls', 0)} reads) · Verify {ms(state.get('verify_ms'))}"
                                             f" · Total {ms(state.get('total_ms'))}", wrap=True))
            if state.get("message"):
                layout.addWidget(muted_label(state["message"], wrap=True))
        if node["type"] != "start":
            remove = styled_button("Delete node", "delete", "danger")
            remove.setEnabled(editable)
            remove.clicked.connect(lambda: (self.select_node(node["id"]), self.delete_selection()))
            layout.addWidget(remove, 0, Qt.AlignLeft)
        layout.addStretch(1)
        polish_controls(content)
        self._show_inspector(content, node["id"])

    def _show_inspector(self, content, node_id):
        """Swap the inspector content without deleting the widget whose signal caused the change.

        A switch, combo box or button in the old content may still be inside its own event handler (for
        example the retry switch's mouse release); the old content is hidden now and deleted later.
        The scroll position is kept when the same node is shown again.
        """
        bar = self.node_scroll.verticalScrollBar()
        position = bar.value() if node_id is not None and node_id == self._inspector_node else 0
        old = self.node_scroll.takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()
        self.node_scroll.setWidget(content)
        self._inspector_node = node_id
        if position:
            QTimer.singleShot(0, lambda: None if sip.isdeleted(bar) else
                              bar.setValue(min(position, bar.maximum())))

    def _render_issue_notes(self):
        layout = getattr(self, "issue_notes", None)
        if layout is None or sip.isdeleted(layout):
            self.issue_notes = None
            return
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for issue in [issue for issue in self.diagnostics if issue.get("node") == self.selected_id]:
            note = QLabel(("Fix: " if issue["level"] == "error" else "Note: ") + issue["message"])
            note.setWordWrap(True)
            note.setProperty("role", "error" if issue["level"] == "error" else "muted")
            layout.addWidget(note)

    def _inspect_start(self, node, form, layout, editable):
        start = DateTimeField(node.get("start_at"))
        start.setAccessibleName("Start date and time")
        start.setEnabled(editable)
        start.changed.connect(lambda: self._set_soon(node["id"], "start_at", start.value()))
        form.addRow("Start", start)
        deadline = DateTimeField(node.get("deadline"))
        deadline.setAccessibleName("Deadline")
        deadline.setEnabled(editable)
        deadline.changed.connect(lambda: self._set_soon(node["id"], "deadline", deadline.value()))
        form.addRow("Deadline", deadline)
        awake = Switch("Keep this computer awake")
        awake.blockSignals(True)
        awake.setChecked(node.get("keep_awake", True))
        awake.blockSignals(False)
        awake.setEnabled(editable)
        awake.toggled.connect(lambda value: self.update_node(node["id"], keep_awake=value))
        form.addRow("", awake)
        if node.get("start_at"):
            stamp = datetime.fromisoformat(node["start_at"])
            local = stamp.astimezone()
            text = f"Stored as {stamp.astimezone().astimezone(tz=None).isoformat(timespec='seconds')} on this device."
            if local.utcoffset() != stamp.astimezone(CAMPUS_TIMEZONE).utcoffset():
                text = (f"Campus time {stamp.astimezone(CAMPUS_TIMEZONE):%H:%M:%S} is {local:%Y-%m-%d %H:%M:%S} on "
                        f"this device ({local.tzname()}).")
            else:
                text = "This device uses the campus time zone."
            layout.addWidget(muted_label(text, wrap=True))
        layout.addWidget(muted_label("Keep-awake is held from 10 minutes before the start until the run finishes, "
                                     "is stopped or is disarmed.", wrap=True))

    def _set_soon(self, node_id, field, value):
        node = self.node(node_id)
        if node is None or node.get(field) == value or not self.editable():
            return
        self.push_undo()
        node[field] = value
        item = self.items.get(node_id)
        if item:
            item.layout_rows()
            item.update()
        self.changed(rebuild=False)

    def _inspect_try(self, node, form, layout, editable):
        section = node.get("section") or {}
        chooser = QComboBox()
        chooser.setAccessibleName("Teaching section")
        chooser.addItem("Choose a section from the pool", "")
        for row in self.pool:
            if row.get("usable") or row["id"] == section.get("class_id"):
                chooser.addItem(f"{row['label']} · {row['state']}", row["id"])
        if section.get("class_id") and chooser.findData(section["class_id"]) < 0:
            chooser.addItem(section_title(section) + " · not in the pool", section["class_id"])
        chooser.setCurrentIndex(max(0, chooser.findData(section.get("class_id", ""))))
        chooser.setEnabled(editable)
        chooser.activated.connect(lambda index: self._choose_section(node["id"], chooser.itemData(index)))
        form.addRow("Section", chooser)
        row = self.pool_row(section.get("class_id")) if section else None
        if section:
            tags = [section.get("teacher"), section.get("place"),
                    f"{float(section['credit']):g} credits" if section.get("credit") not in (None, "") else None,
                    row["seats"] if row else None, row["state"] if row else "Not in the pool"]
            layout.addWidget(muted_label(" · ".join(tag for tag in tags if tag), wrap=True))
        retry = Switch("Retry once after a busy response")
        retry.blockSignals(True)
        retry.setChecked(int(node.get("busy_retries", 1)) > 0)
        retry.blockSignals(False)
        retry.setEnabled(editable)
        retry.toggled.connect(lambda value: self.update_node(node["id"], busy_retries=1 if value else 0))
        form.addRow("", retry)
        alternatives = [other for other in self.pool if other.get("usable") and section and
                        other["code"] == section.get("course_number") and other["id"] != section.get("class_id")]
        if alternatives and editable:
            add = styled_button("Add alternative section", "new",
                                tooltip="Full leads to the alternative; its success joins the same next step.")
            menu = QMenu(add)
            for other in alternatives:
                menu.addAction(other["label"], lambda key=other["id"]: self.add_alternative(node["id"], key))
            add.setMenu(menu)
            layout.addWidget(add, 0, Qt.AlignLeft)

    def _choose_section(self, node_id, key):
        row = self.pool_row(key)
        if row is None:
            return
        self.update_node(node_id, section=dict(row["section_data"]))

    def add_alternative(self, node_id, key):
        """The ordered alternative pattern: this Full -> alternative; alternative success -> same next node."""
        row = self.pool_row(key)
        node = self.node(node_id)
        if row is None or node is None or not self.editable():
            return None
        self.push_undo()
        alternative = self.new_node("try", QPointF(node["x"] + 40, node["y"] + 220))
        alternative["section"] = dict(row["section_data"])
        self.graph["nodes"].append(alternative)
        next_node = self.target_of(node_id, "verified")
        self.graph["edges"] = [edge for edge in self.graph["edges"]
                               if not (edge["source"] == node_id and edge["source_port"] == "full")]
        self.graph["edges"].append({"id": f"edge-{uuid.uuid4().hex[:8]}", "source": node_id, "source_port": "full",
                                    "target": alternative["id"], "target_port": "in"})
        if next_node:
            self.graph["edges"].append({"id": f"edge-{uuid.uuid4().hex[:8]}", "source": alternative["id"],
                                        "source_port": "verified", "target": next_node, "target_port": "in"})
        self.selected_id = alternative["id"]
        self.changed()
        return alternative["id"]

    def _inspect_condition(self, node, form, layout, editable):
        metric = QComboBox()
        metric.setAccessibleName("Condition value")
        for value, label in METRICS:
            metric.addItem(label, value)
        metric.setCurrentIndex(max(0, metric.findData(node.get("metric", "successes"))))
        metric.setEnabled(editable)
        metric.activated.connect(lambda index: self.update_node(node["id"], metric=metric.itemData(index)))
        form.addRow("Checks", metric)
        if node.get("metric") == "availability":
            target = QComboBox()
            target.setAccessibleName("Section to check")
            target.addItem("Choose a section", "")
            for row in self.pool:
                target.addItem(row["label"], row["id"])
            target.setCurrentIndex(max(0, target.findData(node.get("section_id", ""))))
            target.setEnabled(editable)
            target.activated.connect(lambda index: self.update_node(node["id"], section_id=target.itemData(index)))
            form.addRow("Section", target)
            layout.addWidget(muted_label("Uses the seats last observed in the catalog. When they were not observed, "
                                         "the condition follows Unknown.", wrap=True))
        else:
            op = QComboBox()
            op.setAccessibleName("Comparison")
            for value, label in ((">=", "At least"), ("<=", "At most"), ("==", "Exactly")):
                op.addItem(label, value)
            op.setCurrentIndex(max(0, op.findData(node.get("op", ">="))))
            op.setEnabled(editable)
            op.activated.connect(lambda index: self.update_node(node["id"], op=op.itemData(index)))
            form.addRow("Comparison", op)
            value = QDoubleSpinBox()
            value.setAccessibleName("Value")
            value.setDecimals(1 if node.get("metric") == "enrolled_credits" else 0)
            value.setRange(0, 60)
            value.setValue(float(node.get("value", 1)))
            value.setEnabled(editable)
            value.editingFinished.connect(lambda: self.update_node(node["id"], value=value.value())
                                          if value.value() != node.get("value") else None)
            form.addRow("Value", value)

    def _inspect_end(self, node, form, layout, editable):
        kind = QComboBox()
        kind.setAccessibleName("End result")
        for value, label in END_KINDS:
            kind.addItem(label, value)
        kind.setCurrentIndex(max(0, kind.findData(node.get("kind", "completed"))))
        kind.setEnabled(editable)
        kind.activated.connect(lambda index: self.update_node(node["id"], kind=kind.itemData(index), label=None))
        form.addRow("Result", kind)
        label = QLineEdit(node.get("label") or "")
        label.setProperty("role", "field")
        label.setPlaceholderText("Optional label, e.g. Review schedule")
        label.setAccessibleName("End label")
        label.setEnabled(editable)
        label.editingFinished.connect(lambda: self.update_node(node["id"], label=label.text().strip() or None)
                                      if (label.text().strip() or None) != node.get("label") else None)
        form.addRow("Label", label)

    # ----- checks and plan -----------------------------------------------------

    def _render_checks(self):
        self.issue_list.clear()
        errors = [issue for issue in self.diagnostics if issue["level"] == "error"]
        warnings = [issue for issue in self.diagnostics if issue["level"] != "error"]
        if not self.diagnostics:
            item = QListWidgetItem(icons.make_icon("ok", "available"), "No problems found. The workflow can be armed.")
            self.issue_list.addItem(item)
        for issue in errors + warnings:
            node = self.node(issue.get("node")) if issue.get("node") and self.graph else None
            where = node_title(node) if node else "Workflow"
            port = issue.get("port")
            if node and port:
                where += " · " + dict(OUTPUTS[node["type"]]).get(port, port)
            item = QListWidgetItem(icons.make_icon("error" if issue["level"] == "error" else "warn",
                                                   "full" if issue["level"] == "error" else "conflict"),
                                   f"{where}\n{issue['message']}")
            item.setData(Qt.UserRole, issue.get("node"))
            self.issue_list.addItem(item)
        count = len(errors)
        self.tabs.setTabText(1, f"Plan ({count})" if count else "Plan")
        self.preview_label.setText("\n".join(self.preview) if self.preview else
                                   "Fix the blocking checks to see the effective plan.")

    def _issue_picked(self, item):
        node_id = item.data(Qt.UserRole)
        if node_id:
            self.select_node(node_id)

    # ----- run state ------------------------------------------------------------

    def _render_run(self):
        run = self.run
        self.run_tree.clear()
        if not run:
            self.run_title.setText("No run yet")
            self.run_reason.setText("Arm the workflow to schedule it, or use Dry run to walk the plan offline.")
            return
        label = run.get("state_label") or run["state"].capitalize()
        prefix = "Dry run" if run.get("dry_run") else "Run"
        elapsed = f" · {ms(run['elapsed_ms'])}" if run.get("elapsed_ms") is not None else ""
        self.run_title.setText(f"{prefix}: {label}{elapsed}")
        self.run_reason.setText(run.get("reason") or ("Confirmed: " + str(run.get("successes", 0))))
        titles = run.get("titles", {})
        order = list(run.get("path", [])) + [node_id for node_id in run.get("nodes", {})
                                             if node_id not in run.get("path", [])]
        for node_id in order:
            state = run["nodes"].get(node_id)
            if state is None:
                continue
            text = STATE_LABELS.get(state["state"], state["state"])
            if state.get("outcome") and state["outcome"] not in ("verified", "next"):
                text += " · " + OUTCOME_LABELS.get(state["outcome"], state["outcome"])
            node = self.node(node_id) if self.graph else None
            item = QTreeWidgetItem([node_title(node) if node else titles.get(node_id, node_id), text])
            item.setData(0, Qt.UserRole, node_id)
            item.setToolTip(0, titles.get(node_id, node_id))
            item.setForeground(1, QColor(state_color(state["state"])))
            if state.get("message"):
                item.setToolTip(1, state["message"])
            self.run_tree.addTopLevelItem(item)
            timed = any(state.get(key) is not None for key in ("submit_ms", "poll_ms", "verify_ms", "total_ms",
                                                                "elapsed_ms"))
            if timed and (node is None or node["type"] == "try"):
                total = state.get("total_ms") if state.get("total_ms") is not None else state.get("elapsed_ms")
                detail = QTreeWidgetItem([f"Submit {ms(state.get('submit_ms'))} · Poll {ms(state.get('poll_ms'))}"
                                          f"\nVerify {ms(state.get('verify_ms'))} · Total {ms(total)}"])
                detail.setData(0, Qt.UserRole, node_id)
                detail.setForeground(0, QColor(Color.MUTED))
                item.addChild(detail)
                detail.setFirstColumnSpanned(True)
                item.setExpanded(True)
        self.run_tree.setColumnWidth(1, min(118, max(80, self.run_tree.sizeHintForColumn(1))))
        self.run_tree.setColumnWidth(0, max(120, self.run_tree.viewport().width() - self.run_tree.columnWidth(1) - 4))

    def _sync_live(self):
        active = self.state in ("armed", "running") or (self.run and self.run.get("state") in ACTIVE_RUN)
        if active and self.run_source != "dry":
            if not self.live_timer.isActive():
                self.live_timer.start()
        else:
            self.live_timer.stop()

    def poll_run(self):
        if self.current_id is None or not self.isVisible():
            return
        generation = self.generation
        self.window.request("workflow.run_state", {"id": self.current_id},
                            lambda data, error: self._polled(data, error, generation))

    def _polled(self, data, error, generation):
        if sip.isdeleted(self) or generation != self.generation or error or self.run_source == "dry":
            return
        old_run = self.run or {}
        previous = old_run.get("state")
        editable = self.editable()
        node_state = old_run.get("nodes", {}).get(self.selected_id)
        self.run = data["run"]
        self.run_source = "run" if self.run else None
        self.state = data["state"]
        current_run = self.run or {}
        if any(old_run.get(key) != current_run.get(key) for key in ("nodes", "edges", "state", "active")):
            self._apply_run()
        if old_run != current_run:
            self._render_run()
        if self.selected_id and (editable != self.editable() or
                                 node_state != current_run.get("nodes", {}).get(self.selected_id)):
            self._render_inspector()
        self.update_controls()
        self._sync_live()
        if self.run and previous != self.run["state"]:
            self.refresh_list_only()
            if self.run["state"] in ("paused", "missed"):
                self.banner.show_message(self.run.get("reason") or "The run needs your decision.", "warn")

    # ----- workflow actions ----------------------------------------------------

    def update_controls(self):
        has = self.graph is not None
        run_state = (self.run or {}).get("state") if self.run_source == "run" else None
        armed = self.state in ("armed", "running", "paused") and run_state not in (None, "canceled")
        errors = any(issue["level"] == "error" for issue in self.diagnostics)
        self.arm_button.setEnabled(has and not armed and not errors and not self.dirty)
        self.arm_button.setToolTip("Fix the blocking checks before arming." if errors else
                                   "Freeze this revision and run it at the start time.")
        self.dry_button.setEnabled(has and not errors)
        self.disarm_button.setEnabled(has and armed and run_state in ("armed", "waiting", "missed", "paused"))
        self.stop_button.setEnabled(has and run_state == "running")
        self.late_button.setVisible(run_state == "missed")
        self.resume_button.setVisible(run_state == "paused")
        self.rename_button.setEnabled(has)
        self.delete_button.setEnabled(has and not armed)
        editable = self.editable()
        self.add_button.setEnabled(editable)
        self.undo_button.setEnabled(editable and bool(self.undo_stack))
        self.redo_button.setEnabled(editable and bool(self.redo_stack))
        label = (self.run or {}).get("state_label") if run_state else None
        self.state_label.setText((label or {"draft": "Draft", "finished": "Finished"}.get(self.state, self.state.capitalize()))
                                 .upper())

    def _after(self, data, error, *, reload=True, tone="success"):
        if error:
            self._report(error)
        else:
            self.window.notify(self.window.receipt_text(data), tone)
            self.banner.clear()
        if reload and self.current_id:
            self.load_workflow(self.current_id, keep_view=True)
            self.refresh_list_only()

    def refresh_list_only(self):
        generation = self.generation
        self.window.request("workflow.list", {}, lambda data, error: self._relisted(data, error, generation))

    def _relisted(self, data, error, generation):
        if generation != self.generation or error:
            return
        self.workflows = data["items"]
        self.picker.blockSignals(True)
        self.picker.clear()
        for row in self.workflows:
            note = " (migrated queue)" if row.get("migrated") else ""
            self.picker.addItem(f"{row['name']}{note} · {row['state']}", row["id"])
        index = self.picker.findData(self.current_id)
        self.picker.setCurrentIndex(max(0, index))
        self.picker.blockSignals(False)

    def _ask(self, title, text, confirm, default="", with_field=False, variant="primary"):
        panel = ModalPanel(self, title)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setMinimumWidth(380)
        panel.content.addWidget(body)
        field = None
        if with_field:
            field = make_field("Workflow name")
            field.setText(default)
            field.setAccessibleName("Workflow name")
            panel.content.addWidget(field)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = styled_button("Cancel")
        cancel.clicked.connect(panel.reject)
        accept = styled_button(confirm, variant=variant)
        accept.setDefault(True)
        accept.clicked.connect(panel.accept)
        row.addWidget(cancel)
        row.addWidget(accept)
        panel.content.addLayout(row)
        result = panel.exec_()
        value = field.text().strip() if field else ""
        panel.deleteLater()
        return (result, value) if with_field else result

    def create(self):
        ok, name = self._ask("New workflow", "Name the workflow. It starts with a Scheduled Start node.", "Create",
                             f"Workflow {len(self.workflows) + 1}", with_field=True)
        if ok and name:
            self.window.request("workflow.create", {"name": name}, self._created)

    def _created(self, data, error):
        if error:
            self._report(error)
            return
        self.current_id = data["id"]
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.refresh()

    def rename(self):
        if self.graph is None:
            return
        ok, name = self._ask("Rename workflow", "Enter a new name.", "Rename", self.graph["name"], with_field=True)
        if ok and name:
            self.window.request("workflow.rename", {"id": self.graph["id"], "name": name},
                                lambda data, error: self._after(data, error))

    def delete(self):
        if self.graph is None:
            return
        if self._ask("Delete workflow", f"Delete {self.graph['name']}? Its graph and schedule are removed. Sections "
                                        "stay in the pool.", "Delete", variant="danger"):
            workflow_id = self.graph["id"]
            self.current_id = None
            self.window.request("workflow.delete", {"id": workflow_id},
                                lambda data, error: (self._report(error) if error else self.refresh()))

    def arm(self):
        if self.graph is None:
            return
        self.flush()
        text = ("Arming freezes revision {rev} of {name}. At the start time it sends one enrollment request at a "
                "time and follows this plan:\n\n{plan}").format(rev=self.graph["revision"], name=self.graph["name"],
                                                                plan="\n".join(self.preview))
        if self._ask("Arm workflow", text, "Arm workflow"):
            self.window.request("workflow.arm", {"id": self.graph["id"], "revision": self.graph["revision"]},
                                lambda data, error: self._after(data, error))

    def disarm(self):
        if self.graph is not None:
            self.window.request("workflow.disarm", {"id": self.graph["id"]}, lambda data, error: self._after(data, error))

    def stop(self):
        if self.graph is not None:
            self.window.request("workflow.stop", {"id": self.graph["id"]},
                                lambda data, error: self._after(data, error, reload=False, tone="warn"))

    def start_late(self):
        if self.graph is None:
            return
        reason = (self.run or {}).get("reason", "")
        if self._ask("Start late", reason + "\n\nStart now? Seats may already be taken.", "Start now"):
            self.window.request("workflow.start_late", {"id": self.graph["id"]},
                                lambda data, error: self._after(data, error))

    def resume(self):
        if self.graph is None:
            return
        text = ("Resume first checks the paused section against your enrolled list. If it is enrolled, the run "
                "continues from Verified success. Otherwise that section is tried again.")
        if self._ask("Resume workflow", text, "Resume"):
            self.window.request("workflow.resume", {"id": self.graph["id"]},
                                lambda data, error: self._after(data, error))

    def dry_run(self, simulate):
        if self.graph is None:
            return
        self.flush()
        params = {"id": self.graph["id"]}
        if simulate is None:
            simulate = {node["id"]: "verified" for node in self.graph["nodes"] if node["type"] == "try"}
        params["simulate"] = simulate
        self.window.request("workflow.dry_run", params, self._dried)

    def _dried(self, data, error):
        if error:
            self._report(error)
            return
        self.run = data["run"]
        self.run_source = "dry"
        self._apply_run()
        self._render_run()
        self.tabs.setCurrentIndex(2)
        self.banner.show_message("Dry run finished. No request was sent. The highlighted path shows what would "
                                 "happen with the assumed outcomes.", "info", "Clear", self._clear_dry)

    # ----- existing queue checks ---------------------------------------------------

    def _queue_actions(self):
        """The existing queue page logic, kept off screen, provides the confirmation dialogs and notices."""
        if getattr(self, "legacy", None) is None:
            from .views import WorkspacePage
            self.legacy = WorkspacePage(self.window, "queue")
            self.legacy.hide()
        return self.legacy

    def _check_target(self):
        node = self.node(self.selected_id) if self.graph and self.selected_id else None
        if node and node["type"] == "try" and node.get("section"):
            return node["section"]["class_id"]
        item = self.pool_list.currentItem()
        if item is not None:
            return item.data(Qt.UserRole)
        usable = [row for row in self.pool if row.get("usable")]
        return usable[0]["id"] if usable else None

    def _action(self, action_id):
        from .gateway import PAGES
        return next(item for item in PAGES["queue"]["actions"] if item["id"] == action_id)

    def check_connection(self):
        key = self._check_target()
        if key is None:
            self.banner.show_message("Add a section to the pool first.", "info")
            return
        row = self.pool_row(key) or {"id": key}
        self._queue_actions().send_action(self._action("queue.test"), {"id": key}, dict(row, id=key),
                                          "Check connection")

    def test_enrollment(self):
        """The existing, separately confirmed test enrollment: the exact section is chosen again."""
        key = self._check_target()
        usable = [row for row in self.pool if row.get("usable")]
        if key is None or not usable:
            self.banner.show_message("Add a section to the pool first.", "info")
            return
        legacy = self._queue_actions()
        action = self._action("queue.test_enrollment")
        row = dict(self.pool_row(key) or {"id": key}, id=key, section_id=key)
        options = [("", "Choose the exact section")] + [(item["id"], item["label"]) for item in usable]
        dialog = legacy.build_dialog(action, row, "Test enrollment", {"confirm_section_id": options})
        from PyQt5.QtWidgets import QDialog
        accepted = dialog.exec_() == QDialog.Accepted
        values = dialog.values() if accepted else {}
        dialog.deleteLater()
        if accepted:
            legacy.send_action(action, {"section_id": key, **values}, row, "Test enrollment")

    def _clear_dry(self):
        self.banner.clear()
        if self.current_id:
            self.load_workflow(self.current_id, keep_view=True)

