#
from PyQt5.QtCore import pyqtSlot, pyqtSignal
from PyQt5.QtWidgets import QSystemTrayIcon, QMenu, QAction, QApplication


class TrayInterface(QSystemTrayIcon):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    #
    main_interface = pyqtSignal()
    #
    schedule_interface = pyqtSignal()
    #
    attendance_interface = pyqtSignal()
    #
    score_interface = pyqtSignal()
    #
    judge_interface = pyqtSignal()
    #
    notice_interface = pyqtSignal()

    def __init__(self, icon):
        super().__init__()

        self.menu = QMenu()
        self.mainPageAction = QAction(self.tr('\u663e\u793a\u754c\u9762'), self)
        self.scheduleAction = QAction(self.tr('\u8bfe\u8868'), self)
        self.attendanceAction = QAction(self.tr('\u8003\u52e4'), self)
        self.scoreAction = QAction(self.tr('\u6210\u7ee9'), self)
        self.judgeAction = QAction(self.tr('\u8bc4\u6559'), self)
        self.noticeAction = QAction(self.tr('\u901a\u77e5'), self)
        self.quitAction = QAction(self.tr('\u9000\u51fa'), self)
        self.mainPageAction.triggered.connect(lambda: self.main_interface.emit())
        self.scheduleAction.triggered.connect(lambda: self.schedule_interface.emit())
        self.attendanceAction.triggered.connect(lambda: self.attendance_interface.emit())
        self.scoreAction.triggered.connect(lambda: self.score_interface.emit())
        self.judgeAction.triggered.connect(lambda: self.judge_interface.emit())
        self.noticeAction.triggered.connect(lambda: self.notice_interface.emit())
        self.quitAction.triggered.connect(self.quit)

        self.menu.addAction(self.mainPageAction)
        self.menu.addSeparator()
        self.menu.addAction(self.scheduleAction)
        self.menu.addAction(self.attendanceAction)
        self.menu.addAction(self.scoreAction)
        self.menu.addAction(self.judgeAction)
        self.menu.addAction(self.noticeAction)
        self.menu.addSeparator()
        self.menu.addAction(self.quitAction)

        self.setContextMenu(self.menu)
        self.setIcon(icon)

        self.activated.connect(self.onActivated)

    @pyqtSlot()
    def quit(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        QApplication.instance().quit()

    @pyqtSlot(QSystemTrayIcon.ActivationReason)
    def onActivated(self, reason):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if reason == QSystemTrayIcon.DoubleClick:
            self.main_interface.emit()
