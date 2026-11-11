"""Painted period grid for the weekly schedule and the registration preview."""

from dataclasses import dataclass, field

from PyQt5.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from .theme import Color, Metrics


MIN_PERIODS = 8


@dataclass
class Block:
    row: dict
    planned: bool = False
    overlap: bool = False
    rect: QRectF = field(default_factory=QRectF)

    def overlaps(self, other: "Block") -> bool:
        return (self.row["day"] == other.row["day"] and self.row["start_period"] <= other.row["end_period"]
                and other.row["start_period"] <= self.row["end_period"])


class ScheduleGrid(QWidget):
    """Days across, periods down. Blocks are selectable by mouse or arrow keys.

    Confirmed meetings are a solid tinted fill. Planned meetings are hatched
    with a dashed outline. Overlapping meetings get a warning outline, so no
    state relies on color alone.
    """

    row_selected = pyqtSignal(object)
    GUTTER = 44
    HEADER = 28

    def __init__(self, accessible_name: str) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName(accessible_name)
        self._blocks: list[Block] = []
        self._days: list[tuple[int, str]] = []
        self._periods = MIN_PERIODS
        self._selected = -1
        self._empty_text = ""
        self._labels = ("Planned", "Overlap")

    def minimumSizeHint(self) -> QSize:
        return QSize(360, 220)

    def set_rows(self, rows: list[dict], day_names: list[str], empty_text: str, planned_states: tuple = ("Planned", "Queued", "Watching"),
                 labels: tuple = ("Planned", "Overlap")) -> None:
        """Show contract rows; weekend columns appear only when they hold a meeting."""
        self._blocks = sorted((Block(row, row.get("state") in planned_states) for row in rows),
                              key=lambda block: (block.row["day"], block.row["start_period"], block.planned))
        for block in self._blocks:
            block.overlap = any(other is not block and other.overlaps(block) for other in self._blocks)
        last_day = max([5] + [block.row["day"] for block in self._blocks])
        self._days = [(day, day_names[day - 1]) for day in range(1, min(7, last_day) + 1)]
        self._periods = max([MIN_PERIODS] + [block.row["end_period"] for block in self._blocks])
        self._empty_text = empty_text
        self._labels = labels
        self._selected = -1
        self.row_selected.emit(None)
        self.update()

    def blocks(self) -> list[Block]:
        return self._blocks

    def select_index(self, index: int) -> None:
        self._selected = index if 0 <= index < len(self._blocks) else -1
        self.row_selected.emit(self._blocks[self._selected].row if self._selected >= 0 else None)
        self.update()

    def _layout_blocks(self) -> None:
        column_width = (self.width() - self.GUTTER - 1) / max(1, len(self._days))
        period_height = (self.height() - self.HEADER - 1) / self._periods
        columns = {day: index for index, (day, _name) in enumerate(self._days)}
        for block in self._blocks:
            peers = [other for other in self._blocks if other.overlaps(block)]
            width = (column_width - 6) / len(peers)
            left = self.GUTTER + columns[block.row["day"]] * column_width + 3 + peers.index(block) * width
            top = self.HEADER + (block.row["start_period"] - 1) * period_height
            height = (block.row["end_period"] - block.row["start_period"] + 1) * period_height
            block.rect = QRectF(left, top + 2, width - 2, height - 4)

    def paintEvent(self, _event) -> None:
        self._layout_blocks()
        painter = QPainter(self)
        width, height = self.width(), self.height()
        painter.fillRect(self.rect(), QColor(Color.SURFACE))
        painter.fillRect(0, 0, width, self.HEADER, QColor(Color.HEADER))
        column_width = (width - self.GUTTER - 1) / max(1, len(self._days))
        period_height = (height - self.HEADER - 1) / self._periods
        small = QFont(self.font())
        small.setPixelSize(max(11, Metrics.FONT_SIZE - 1))
        bold = QFont(small)
        bold.setWeight(QFont.DemiBold)

        painter.setFont(bold)
        painter.setPen(QColor(Color.MUTED))
        for index, (_day, name) in enumerate(self._days):
            left = self.GUTTER + index * column_width
            label = painter.fontMetrics().elidedText(name, Qt.ElideRight, int(column_width - 12))
            painter.drawText(QRectF(left + 8, 0, column_width - 8, self.HEADER), Qt.AlignVCenter | Qt.AlignLeft, label)
        painter.setFont(small)
        for period in range(self._periods + 1):
            y = int(self.HEADER + period * period_height)
            painter.setPen(QColor(Color.ROW_LINE if period else Color.BORDER))
            painter.drawLine(self.GUTTER, y, width, y)
            if period < self._periods:
                painter.setPen(QColor(Color.MUTED))
                painter.drawText(QRectF(0, y, self.GUTTER - 10, period_height), Qt.AlignRight | Qt.AlignVCenter,
                                 str(period + 1))
        painter.setPen(QColor(Color.BORDER))
        for index in range(len(self._days) + 1):
            x = int(self.GUTTER + index * column_width)
            painter.drawLine(x, 0, x, height)

        for index, block in enumerate(self._blocks):
            self._paint_block(painter, block, index == self._selected, small, bold)
        if not self._blocks:
            painter.setFont(self.font())
            painter.setPen(QColor(Color.MUTED))
            painter.drawText(QRectF(self.GUTTER + 12, self.HEADER, width - self.GUTTER - 24, height - self.HEADER),
                             Qt.AlignCenter | Qt.TextWordWrap, self._empty_text)
        painter.setPen(QPen(QColor(Color.BORDER), 1))  # Focus is shown on the selected block (UI-05).
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(0, 0, width - 1, height - 1)

    def _paint_block(self, painter: QPainter, block: Block, selected: bool, small: QFont, bold: QFont) -> None:
        shape = block.rect.adjusted(0.5, 0.5, -0.5, -0.5)
        radius = min(Metrics.RADIUS, 8)
        edge = QColor(Color.CONFLICT if block.overlap else Color.MUTED if block.planned else Color.ACCENT)
        painter.setRenderHint(QPainter.Antialiasing, True)
        if block.planned:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(Color.SURFACE))
            painter.drawRoundedRect(shape, radius, radius)
            painter.setBrush(QBrush(QColor(Color.BORDER_STRONG), Qt.BDiagPattern))
            painter.setPen(QPen(edge, 2 if selected else 1, Qt.DashLine))
        else:
            painter.setBrush(QColor(Color.SELECT))
            painter.setPen(QPen(edge, 2 if selected else 1))
        painter.drawRoundedRect(shape, radius, radius)
        painter.setRenderHint(QPainter.Antialiasing, False)

        text_width = block.rect.width() - 14
        tags = ([str(block.row.get("state") or self._labels[0])] if block.planned else [])
        if block.overlap:
            tags.append(self._labels[1])
        lines = [(bold, block.row["course"]), (small, block.row["room"]), (small, block.row.get("teacher", "")),
                 (small, ' \xb7 '.join(tags))]
        painter.setPen(QColor(Color.TEXT))
        y = block.rect.top() + 4
        for font, text in lines:
            if not text:
                continue
            painter.setFont(font)
            metrics = painter.fontMetrics()
            if y + metrics.height() > block.rect.bottom() - 2:
                break
            shown = metrics.elidedText(text, Qt.ElideRight, int(text_width))
            if block.planned:
                painter.fillRect(QRectF(block.rect.left() + 5, y, metrics.horizontalAdvance(shown) + 6, metrics.height()),
                                 QColor(Color.SURFACE))
            painter.drawText(QRectF(block.rect.left() + 8, y, text_width, metrics.height()),
                             Qt.AlignLeft | Qt.AlignVCenter, shown)
            y += metrics.height() + 1

    def mousePressEvent(self, event) -> None:
        self.setFocus()
        for index, block in enumerate(self._blocks):
            if block.rect.contains(event.pos()):
                self.select_index(index)
                return
        self.select_index(-1)

    def keyPressEvent(self, event) -> None:
        if self._blocks and event.key() in (Qt.Key_Right, Qt.Key_Down):
            self.select_index((self._selected + 1) % len(self._blocks))
        elif self._blocks and event.key() in (Qt.Key_Left, Qt.Key_Up):
            self.select_index((self._selected - 1) % len(self._blocks))
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.update()
