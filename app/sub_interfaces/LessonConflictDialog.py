#
from PyQt5.QtCore import Qt, pyqtSlot
from PyQt5.QtWidgets import QHBoxLayout, QFrame, QVBoxLayout
from qfluentwidgets import MessageBoxBase, PushButton, BodyLabel, CommandBar, Action
from qfluentwidgets import FluentIcon as FIF

from app.cards.pure_lesson_card import PureLessonCard


class LessonConflictDialog(MessageBoxBase):
    def __init__(self, conflict_courses, parent=None):
        super().__init__(parent)

        self.conflict_courses = conflict_courses
        #
        #
        self.selection = []
        #
        self.current_index = 0

        #
        self.buttonGroup.setVisible(False)
        self.setClosableOnMaskClicked(True)
        self.viewLayout.setSpacing(0)
        self.viewLayout.setContentsMargins(12, 12, 12, 12)

        self.descriptionLabel = BodyLabel(self.tr('\u83b7\u53d6\u5230\u7684\u8bfe\u7a0b\u4e0e\u60a8\u624b\u52a8\u521b\u5efa\u7684\u8bfe\u7a0b\u51b2\u7a81\uff0c\u8bf7\u9009\u62e9\u4fdd\u7559\u7684\u8bfe\u7a0b'), self)

        #
        self.compareFrame = QFrame(self)
        self.compareLayout = QHBoxLayout(self.compareFrame)

        self.leftFrame = QFrame(self)
        self.leftLayout = QVBoxLayout(self.leftFrame)

        self.rightFrame = QFrame(self)
        self.rightLayout = QVBoxLayout(self.rightFrame)

        self.leftLessonCard = PureLessonCard(self.conflict_courses[0][0], parent=self)
        self.rightLessonCard = PureLessonCard(self.conflict_courses[0][1], parent=self)

        self.leftButton = PushButton(self.tr('\u9009\u62e9\u65b0\u7684\u8bfe\u7a0b'), self)
        self.rightButton = PushButton(self.tr('\u9009\u62e9\u672c\u5730\u8bfe\u7a0b'), self)
        self.leftButton.clicked.connect(self.onLeftButtonClicked)
        self.rightButton.clicked.connect(self.onRightButtonClicked)

        self.leftLayout.addWidget(self.leftLessonCard)
        self.leftLayout.addWidget(self.leftButton)
        self.rightLayout.addWidget(self.rightLessonCard)
        self.rightLayout.addWidget(self.rightButton)
        #
        self.compareLayout.addWidget(self.leftFrame, stretch=1)
        self.compareLayout.addWidget(self.rightFrame, stretch=1)
        self.leftFrame.setMaximumWidth(int(self.width() / 2))
        self.rightFrame.setMaximumWidth(int(self.width() / 2))

        self.commandBar = CommandBar(self)
        self.commandBar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.lastAction = Action(FIF.LEFT_ARROW, self.tr('\u4e0a\u4e00\u4e2a'), self)
        self.cancelAction = Action(FIF.CLOSE, self.tr('\u53d6\u6d88\u5408\u5e76'), self)
        self.commandBar.addAction(self.lastAction)
        self.commandBar.addAction(self.cancelAction)
        self.commandBar.setMinimumWidth(300)

        self.cancelAction.triggered.connect(self.reject)
        self.lastAction.triggered.connect(self.onLastButtonClicked)

        self.viewLayout.addWidget(self.descriptionLabel, alignment=Qt.AlignHCenter)
        self.viewLayout.addWidget(self.compareFrame)
        self.viewLayout.addWidget(self.commandBar, alignment=Qt.AlignHCenter)
        self.viewLayout.setContentsMargins(24, 40, 24, 30)

        self.loadCoursePair(self.conflict_courses[0])

    def loadCoursePair(self, course_pair):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if len(course_pair) != 2:
            raise ValueError("course_pair must be a tuple of two CourseInstance")

        if self.current_index == 0:
            self.lastAction.setEnabled(False)

        self.leftLessonCard.course = course_pair[0]
        self.rightLessonCard.course = course_pair[1]
        self.leftLessonCard.week_numbers = course_pair[0].week_numbers
        self.rightLessonCard.week_numbers = course_pair[1].week_numbers
        self.leftLessonCard.loadFromCourse()
        self.rightLessonCard.loadFromCourse()

    def resizeEvent(self, event):
        self.leftFrame.setMaximumWidth(int(self.width() / 2))
        self.rightFrame.setMaximumWidth(int(self.width() / 2))

    @pyqtSlot()
    def onLastButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.current_index -= 1
        self.selection.pop()
        if self.current_index == 0:
            self.lastAction.setEnabled(False)
        self.loadCoursePair(self.conflict_courses[self.current_index])

    @pyqtSlot()
    def onLeftButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.selection.append(True)
        self.current_index += 1
        self.lastAction.setEnabled(True)
        if self.current_index == len(self.conflict_courses):
            self.accept()
        else:
            self.loadCoursePair(self.conflict_courses[self.current_index])

    @pyqtSlot()
    def onRightButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.selection.append(False)
        self.current_index += 1
        self.lastAction.setEnabled(True)
        if self.current_index == len(self.conflict_courses):
            self.accept()
        else:
            self.loadCoursePair(self.conflict_courses[self.current_index])
