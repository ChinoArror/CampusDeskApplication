import typing

from PyQt5.QtCore import Qt, pyqtSlot, pyqtSignal
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QGraphicsOpacityEffect, QLabel
from qfluentwidgets import StrongBodyLabel, BodyLabel, qconfig, getFont, isDarkTheme, Theme

from schedule.schedule_database import CourseInstance, CourseStatus, Exam


#
class ScheduleTableWidget(QWidget):
    LIGHT = "light"
    DARK = "dark"

    clicked = pyqtSignal(object)

    COLOR_DICTION = {
        LIGHT: {
            CourseStatus.UNKNOWN: "#eaeaea",
            CourseStatus.CHECKED: "#def5e5",
            CourseStatus.NORMAL: "#ddffbc",
            CourseStatus.LEAVE: "#b5eaea",
            CourseStatus.LATE: "#ffeecc",
            CourseStatus.ABSENT: "#ffbcbc",
            CourseStatus.NO_CHECK: "#b7c4cf",
            -1: "#ffbcbc"
        },
        DARK: {
            CourseStatus.UNKNOWN: "#eaeaea",
            CourseStatus.CHECKED: "#def5e5",
            CourseStatus.NORMAL: "#ddffbc",
            CourseStatus.LEAVE: "#b5eaea",
            CourseStatus.LATE: "#ffeecc",
            CourseStatus.ABSENT: "#ffbcbc",
            CourseStatus.NO_CHECK: "#b7c4cf",
            -1: "#ffbcbc"
        }
    }

    def __init__(self, course: typing.Union[CourseInstance, Exam], parent=None):
        super().__init__(parent)

        self.course = course

        layout = QVBoxLayout()
        self.setLayout(layout)

        self.nameLabel = StrongBodyLabel(course.name)
        self.placeLabel = BodyLabel(course.location)
        self.statusLabel = QLabel(self)
        font = getFont(13)
        font.setBold(True)
        self.statusLabel.setFont(font)

        if isinstance(course, CourseInstance):
            self.setCourseStatus(course.status)
        else:
            #
            self.setCourseStatus(-1, False)  #

        #
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        self.set_opacity(1.0)  #

        self.statusLabel.setMinimumHeight(16)
        self.nameLabel.setMinimumHeight(15)
        #
        self.statusLabel.setAlignment(self.statusLabel.alignment() | Qt.AlignCenter)
        #
        self.placeLabel.setWordWrap(True)
        self.nameLabel.setWordWrap(True)

        self.nameLabel.setMinimumWidth(100)

        qconfig.themeChanged.connect(self.onThemeChanged)

        layout.addWidget(self.nameLabel)
        layout.addWidget(self.placeLabel)
        layout.addWidget(self.statusLabel)

    def set_opacity(self, opacity):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.opacity_effect.setOpacity(opacity)

    #
    def enterEvent(self, event):
        self.set_opacity(0.8)  #
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.set_opacity(1.0)  #
        super().leaveEvent(event)

    def mouseReleaseEvent(self, a0):
        self.clicked.emit(self.course)

    @pyqtSlot(Theme)
    def onThemeChanged(self, _):
        self.setCourseStatus(self.course.status, False)

    def setCourseStatus(self, status: int | CourseStatus, save=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if status != -1 and isinstance(status, int):
            status = CourseStatus(status)
        if status == CourseStatus.UNKNOWN:
            self.statusLabel.setText('\u672a\u77e5')
        elif status == CourseStatus.CHECKED:
            self.statusLabel.setText('\u5df2\u6253\u5361')
        elif status == CourseStatus.NORMAL:
            self.statusLabel.setText('\u6b63\u5e38')
        elif status == CourseStatus.LEAVE:
            self.statusLabel.setText('\u8bf7\u5047')
        elif status == CourseStatus.LATE:
            self.statusLabel.setText('\u8fdf\u5230')
        elif status == CourseStatus.ABSENT:
            self.statusLabel.setText('\u7f3a\u52e4')
        elif status == CourseStatus.NO_CHECK:
            self.statusLabel.setText('\u65e0\u9700\u8003\u52e4')
        elif status == -1:
            self.statusLabel.setText('\u8003\u8bd5')
        else:
            self.statusLabel.setText('\u672a\u77e5\u72b6\u6001')
        self.statusLabel.setStyleSheet(self.getColoredStyleSheet(self.COLOR_DICTION[self.DARK if isDarkTheme() else self.LIGHT][status]))

        if save and self.course.status != status.value:
            self.course.status = status.value
            self.course.save()

    @staticmethod
    def getColoredStyleSheet(color: str) -> str:
        return f"color: {color}; background-color: #7e99a3;border-radius: 5px; padding: 2px 5px;"
