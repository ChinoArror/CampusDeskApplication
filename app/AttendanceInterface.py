import typing

from PyQt5.QtWidgets import QWidget, QStackedWidget, QTableWidgetItem, QFrame, QAbstractItemView
from PyQt5.QtCore import Qt, pyqtSlot
from qfluentwidgets import ScrollArea, VBoxLayout, Pivot, BodyLabel, PrimaryPushButton, TableWidget, \
    CommandBar, Action, FluentIcon, InfoBar, InfoBarPosition, PipsPager, PipsScrollButtonDisplayMode
from .utils import StyleSheet, accounts, AccountDataManager, Color
from attendance.attendance import AttendanceFlow, FlowRecordType
from .threads.ProcessWidget import ProcessWidget
from .threads.AttendanceFlowThread import AttendanceFlowThread


class AttendanceFlowWidget(QFrame):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._parent = parent

        self.main_window = main_window
        self.vBoxLayout = VBoxLayout(self)
        self.nothingFrame = self.constructNoAccountFrame()
        self.normalFrame = self.constructWithAccountFrame()

        self.vBoxLayout.addWidget(self.nothingFrame)
        self.vBoxLayout.addWidget(self.normalFrame)

        #
        self.last_page = 1
        #
        self.current_page = 1

        #
        self._onlyNotice = None

        if len(accounts) > 0:
            self.loadContentCache()
        #
        self.accountAdded()

        self.thread_.error.connect(self.onThreadError)
        self.thread_.successMessage.connect(self.onThreadSuccess)
        self.thread_.finished.connect(self.unlock)
        self.thread_.flowRecord.connect(self.onGetFlowRecord)
        accounts.accountAdded.connect(self.accountAdded)
        accounts.accountDeleted.connect(self.accountAdded)
        accounts.currentAccountChanged.connect(self.currentAccountChanged)

    @pyqtSlot()
    def accountAdded(self):
        if len(accounts) == 0:
            self.normalFrame.setVisible(False)
            self.nothingFrame.setVisible(True)
        else:
            self.nothingFrame.setVisible(False)
            self.normalFrame.setVisible(True)

    def clearTableContent(self):
        for i in range(self.tableWidget.rowCount()):
            self.tableWidget.setItem(i, 0, QTableWidgetItem(""))
            self.tableWidget.setItem(i, 1, QTableWidgetItem(""))
            self.tableWidget.setItem(i, 2, QTableWidgetItem(""))

    def success(self, title, msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.success(title, msg, duration=duration, position=position, parent=parent)
        else:
            self._onlyNotice = InfoBar.success(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT,parent=parent, isClosable=True)


    def error(self, title, msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.error(title, msg, duration=duration, position=position, parent=parent)
        else:
            self._onlyNotice = InfoBar.error(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT,parent=parent, isClosable=True)

    @pyqtSlot()
    def currentAccountChanged(self):
        self.clearTableContent()
        self.thread_.account = accounts.current
        #
        self.pager.setVisible(False)
        self.loadContentCache()

    @pyqtSlot()
    def lock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.pager.setEnabled(False)
        self.refreshAction.setEnabled(False)
        self.nextAction.setEnabled(False)
        self.prevAction.setEnabled(False)

    @pyqtSlot()
    def unlock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.pager.setEnabled(True)
        self.refreshAction.setEnabled(True)
        self.nextAction.setEnabled(True)
        self.prevAction.setEnabled(True)

    def keyReleaseEvent(self, a0):
        if a0.key() == Qt.Key_Space:
            if self.refreshAction.isEnabled():
                self.refreshAction.trigger()
        if a0.key() == Qt.Key_Down or a0.key() == Qt.Key_Right:
            if self.nextAction.isEnabled():
                self.nextAction.trigger()
        if a0.key() == Qt.Key_Up or a0.key() == Qt.Key_Left:
            if self.prevAction.isEnabled():
                self.prevAction.trigger()

    @pyqtSlot()
    def onSearchClicked(self):
        self.processWidget.setVisible(True)
        self.lock()
        self.thread_.start()

    @pyqtSlot()
    def onNextClicked(self):
        if self.current_page >= self.pager.getPageNumber():
            self.success("", self.tr('\u5df2\u7ecf\u5230\u5e95\u5566'), duration=2000, position=InfoBarPosition.TOP_RIGHT,
                         parent=self._parent)
            return
        self.last_page = self.current_page
        self.current_page += 1
        self.thread_.page += 1
        self.onSearchClicked()

    @pyqtSlot()
    def onPrevClicked(self):
        if self.current_page > 1:
            self.last_page = self.current_page
            self.current_page -= 1
            self.thread_.page -= 1
            self.onSearchClicked()
        else:
            self.success("", self.tr('\u5df2\u7ecf\u5230\u9876\u5566'), duration=2000, position=InfoBarPosition.TOP_RIGHT,
                            parent=self._parent)

    @pyqtSlot(int)
    def onPageClicked(self, current_index: int):
        if self.current_page - 1 != current_index:
            self.last_page = self.current_page
            self.current_page = current_index + 1
            self.thread_.page = current_index + 1
            self.onSearchClicked()

    @pyqtSlot(dict)
    def onGetFlowRecord(self, record: dict):
        #
        self.pager.setVisible(True)
        total_pages = record['total_pages']
        #
        self.pager.setVisibleNumber(min(total_pages, 10))
        #
        if self.pager.getPageNumber() != total_pages:
            self.pager.setPageNumber(total_pages)
        self.pager.setCurrentIndex(record['current_page'] - 1)

        self.setTableContent(record['data'])
        self.saveContentCache(record['data'])

    def loadContentCache(self):
        try:
            cache = AccountDataManager(accounts.current)
            record_list = cache.read_json("attendance_flow.json")
            record = [AttendanceFlow.from_json(one) for one in record_list]
            self.setTableContent(record)
        except Exception:
            pass

    def saveContentCache(self, record: list):
        cache = AccountDataManager(accounts.current)
        record_list = [one.json() for one in record]
        cache.write_json("attendance_flow.json", record_list, allow_overwrite=True)

    @pyqtSlot(str)
    def onThreadSuccess(self, msg):
        self.success(self.tr('\u6210\u529f'), msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=self._parent)

    @pyqtSlot(str, str)
    def onThreadError(self, title, msg):
        self.error(title, msg, duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self._parent)

        self.current_page = self.last_page
        self.thread_.page = self.last_page
        self.pager.setCurrentIndex(self.current_page - 1)

    @pyqtSlot()
    def onThreadTerminated(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        self.current_page = self.last_page
        self.thread_.page = self.last_page
        self.pager.setCurrentIndex(self.current_page - 1)

    def constructNoAccountFrame(self) -> QFrame:
        frame = QFrame(self)
        vBoxLayout = VBoxLayout(frame)
        self.label = BodyLabel(self.tr('\u4f60\u5c1a\u672a\u767b\u5f55\u4efb\u4f55\u8d26\u6237'), self)
        vBoxLayout.addWidget(self.label, alignment=Qt.AlignHCenter)
        self.button = PrimaryPushButton(self.tr('\u524d\u5f80\u767b\u5f55'), self)
        self.button.clicked.connect(lambda: self.main_window.switchTo(self.main_window.account_interface))
        vBoxLayout.addWidget(self.button)
        return frame

    def mapTypeToResult(self, type_: FlowRecordType):
        if type_ == FlowRecordType.VALID:
            return self.tr('\u6709\u6548')
        elif type_ == FlowRecordType.INVALID:
            return self.tr('\u65e0\u6548')
        else:
            return self.tr('\u672a\u77e5')

    def setTableContent(self, record: typing.List[AttendanceFlow]):
        self.tableWidget.clearContents()
        for i in range(min(self.tableWidget.rowCount(), len(record))):
            self.tableWidget.setItem(i, 0, QTableWidgetItem(record[i].water_time))
            self.tableWidget.setItem(i, 1, QTableWidgetItem(record[i].place))
            statusWidget = QTableWidgetItem(self.mapTypeToResult(record[i].type_))
            if record[i].type_ == FlowRecordType.VALID:
                statusWidget.setForeground(Color.VALID_COLOR)
            elif record[i].type_ == FlowRecordType.INVALID:
                statusWidget.setForeground(Color.INVALID_COLOR)
            else:
                statusWidget.setForeground(Color.UNKNOWN_COLOR)
            self.tableWidget.setItem(i, 2, statusWidget)

    def constructWithAccountFrame(self) -> QFrame:
        frame = QFrame(self)
        vBoxLayout = VBoxLayout(frame)
        self.commandBar = CommandBar(self)
        vBoxLayout.addWidget(self.commandBar, alignment=Qt.AlignHCenter)
        self.commandBar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.refreshAction = Action(FluentIcon.SYNC, self.tr('\u7acb\u523b\u5237\u65b0'))
        self.refreshAction.triggered.connect(self.onSearchClicked)
        self.commandBar.addAction(self.refreshAction)
        self.prevAction = Action(FluentIcon.UP, self.tr('\u4e0a\u4e00\u9875'))
        self.prevAction.triggered.connect(self.onPrevClicked)
        self.commandBar.addAction(self.prevAction)
        self.nextAction = Action(FluentIcon.DOWN, self.tr('\u4e0b\u4e00\u9875'))
        self.nextAction.triggered.connect(self.onNextClicked)
        self.commandBar.addAction(self.nextAction)
        self.commandBar.setMinimumWidth(max(self.commandBar.sizeHint().width(), 360))

        self.thread_ = AttendanceFlowThread(accounts.current, page=1, size=5, parent=self)
        self.processWidget = ProcessWidget(thread=self.thread_,stoppable=True)
        vBoxLayout.addWidget(self.processWidget)
        self.processWidget.canceled.connect(self.onThreadTerminated, Qt.UniqueConnection)
        self.processWidget.setVisible(False)

        self.tableWidget = TableWidget(self)
        self.tableWidget.setColumnCount(3)
        self.tableWidget.setRowCount(5)
        self.tableWidget.setHorizontalHeaderItem(0, QTableWidgetItem(self.tr('\u8003\u52e4\u65f6\u95f4')))
        self.tableWidget.setHorizontalHeaderItem(1, QTableWidgetItem(self.tr('\u6559\u5ba4')))
        self.tableWidget.setHorizontalHeaderItem(2, QTableWidgetItem(self.tr('\u662f\u5426\u6709\u6548')))
        self.tableWidget.setColumnWidth(0, 200)
        self.tableWidget.setColumnWidth(1, 120)
        self.tableWidget.setColumnWidth(2, 100)
        self.tableWidget.setMinimumSize(460, 250)
        self.tableWidget.setEditTriggers(QAbstractItemView.NoEditTriggers)

        # self.tableWidget.setMinimumSize(550, 250)
        vBoxLayout.addWidget(self.tableWidget, stretch=1, alignment=Qt.AlignHCenter)

        self.pager = PipsPager(Qt.Horizontal)

        #
        self.pager.setNextButtonDisplayMode(PipsScrollButtonDisplayMode.ALWAYS)
        self.pager.setPreviousButtonDisplayMode(PipsScrollButtonDisplayMode.ALWAYS)
        self.pager.setVisible(False)
        self.pager.currentIndexChanged.connect(self.onPageClicked)

        vBoxLayout.addWidget(self.pager, alignment=Qt.AlignHCenter)

        self.mentionLabel = BodyLabel(
            self.tr('\u4f7f\u7528\u8bf4\u660e\uff1a\u9009\u62e9\u300c\u7acb\u523b\u5237\u65b0\u300d\u5373\u53ef\u67e5\u8be2\uff0c\u8bbf\u95ee\u65b9\u5f0f\u4f1a\u6839\u636e\u7a0b\u5e8f\u8bbe\u7f6e\u81ea\u52a8\u786e\u5b9a\n'
                    '\u7ed3\u679c\u8bf4\u660e\uff1a\u6709\u6548\uff1a\u6b63\u5e38\u4e0a\u8bfe\u5237\u5361\uff1b\u65e0\u6548\uff1a\u6ca1\u6709\u8bfe\u5374\u5237\u4e86\u5361\uff1b\u91cd\u590d\uff1a\u6b63\u5e38\u4e0a\u8bfe\u5237\u4e86\u591a\u6b21\u5361'),
            frame
        )
        vBoxLayout.addWidget(self.mentionLabel, alignment=Qt.AlignHCenter)

        return frame


class AttendanceInterface(ScrollArea):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.setObjectName("attendanceInterface")

        self.view = QWidget(self)
        self.view.setObjectName("view")

        #
        self.vBoxLayout = VBoxLayout(self.view)

        #
        self.pivot = Pivot(self)
        self.stackedWidget = QStackedWidget(self)
        self.vBoxLayout.addWidget(self.pivot, 0, Qt.AlignHCenter)

        self.vBoxLayout.addWidget(self.stackedWidget, 1, Qt.AlignHCenter)
        self.vBoxLayout.setContentsMargins(30, 20, 30, 30)

        self.stackedWidget.currentChanged.connect(self.onCurrentIndexChanged)

        #
        self.flowWidget = AttendanceFlowWidget(main_window, self)
        self.addSubInterface(self.flowWidget, "flowWidget", self.tr('\u8003\u52e4\u6d41\u6c34'))

        self.stackedWidget.setCurrentWidget(self.flowWidget)
        self.pivot.setCurrentItem(self.stackedWidget.objectName())

        #
        self.setWidget(self.view)
        self.setWidgetResizable(True)

        StyleSheet.ATTENDANCE_INTERFACE.apply(self)

    def addSubInterface(self, widget, objectName, text):
        widget.setObjectName(objectName)
        self.stackedWidget.addWidget(widget)
        self.pivot.addItem(
            routeKey=objectName,
            text=text,
            onClick=lambda: self.stackedWidget.setCurrentWidget(widget)
        )

    def onCurrentIndexChanged(self, index):
        widget = self.stackedWidget.widget(index)
        self.pivot.setCurrentItem(widget.objectName())
