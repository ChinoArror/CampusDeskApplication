import datetime
import json

from PyQt5.QtCore import pyqtSlot, QDate, Qt, QStandardPaths, QTimer
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QTableWidgetItem, \
    QFileDialog
from PyQt5.QtGui import QFont, QPixmap
from qfluentwidgets import ScrollArea, TitleLabel, ComboBox, CalendarPicker, PrimaryPushButton, \
    TableWidget, InfoBar, InfoBarPosition, PushButton, FluentStyleSheet, Theme, isDarkTheme, MessageBox

from ..components.MultiSelectionComboBox import MultiSelectionComboBox
from ..threads.CFEmptyRoomThread import CFEmptyRoomThread
from ..threads.EmptyRoomThread import EmptyRoomThread
from ..threads.ProcessWidget import ProcessWidget
from ..utils import StyleSheet, DataManager, cfg, accounts
from jwxt.empty_room import CAMPUS_BUILDING_DICT


class CellWidget(QWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, is_occupied=False, parent=None):
        super().__init__(parent)
        self.is_occupied = is_occupied
        self.text_label = None
        self.setupUI()

    def setupUI(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(6)

        #
        self.text_label = QLabel()
        self.text_label.setAlignment(Qt.AlignCenter)
        font = QFont()
        font.setPointSize(9)
        font.setBold(True)
        self.text_label.setFont(font)

        if self.is_occupied:
            #
            self.text_label.setText(self.tr('\u5360\u7528'))
        else:
            #
            self.text_label.setText(self.tr('\u7a7a\u95f2'))

        self._onThemeChanged()
        layout.addWidget(self.text_label, 1)

        cfg.themeChanged.connect(self._onThemeChanged)

        #
        self.setStyleSheet("""
            CellWidget {
                background-color: transparent;
                border-radius: 6px;
            }
            CellWidget:hover {
                background-color: rgba(0, 0, 0, 0.03);
            }
        """)

    def darkTheme(self):
        if self.is_occupied:
            #
            self.text_label.setStyleSheet("""
                QLabel {
                    color: #f46175;
                    background-color: #191717;
                    border: 1px solid #724e51;
                    border-radius: 4px;
                    padding: 2px 6px;
                }
            """)
        else:
            #
            self.text_label.setStyleSheet("""
                QLabel {
                    color: #45e84b;
                    background-color: #171917;
                    border: 1px solid #38633a;
                    border-radius: 4px;
                    padding: 2px 6px;
                }
            """)

    def lightTheme(self):
        if self.is_occupied:
            #
            self.text_label.setStyleSheet("""
                QLabel {
                    color: #d32f2f;
                    background-color: #ffebee;
                    border: 1px solid #ffcdd2;
                    border-radius: 4px;
                    padding: 2px 6px;
                }
            """)
        else:
            #
            self.text_label.setStyleSheet("""
                QLabel {
                    color: #388e3c;
                    background-color: #e8f5e8;
                    border: 1px solid #c8e6c9;
                    border-radius: 4px;
                    padding: 2px 6px;
                }
            """)

    @pyqtSlot()
    def _onThemeChanged(self):
        self.darkTheme() if isDarkTheme() else self.lightTheme()


class EmptyRoomInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, parent=None):
        super().__init__(parent)

        self._onlyNotice = None
        self.setObjectName("EmptyRoomInterface")

        self.view = QWidget(self)
        self.view.setObjectName("view")
        self.vBoxLayout = QVBoxLayout(self.view)

        self.titleLabel = TitleLabel(self.tr('\u7a7a\u95f2\u6559\u5ba4'), self.view)
        self.titleLabel.setContentsMargins(10, 15, 0, 0)
        self.titleLabel.setObjectName("titleLabel")
        self.vBoxLayout.addWidget(self.titleLabel)

        #
        # self.minorLabel.setContentsMargins(15, 5, 0, 0)
        # self.vBoxLayout.addWidget(self.minorLabel)
        # self.vBoxLayout.addSpacing(10)

        self.viewFrame = QFrame(self.view)
        self.viewLayout = QVBoxLayout(self.viewFrame)
        self.viewLayout.setSpacing(20)
        self.vBoxLayout.addWidget(self.viewFrame, stretch=1)

        self.methodComboBox = ComboBox(parent=self.view)
        self.methodComboBox.addItems([self.tr('\u76f4\u63a5\u67e5\u8be2'), self.tr('Cloudflare CDN \u67e5\u8be2')])
        self.viewLayout.addWidget(self.methodComboBox)

        self.commandFrame = QFrame(self.view)
        self.commandLayout = QHBoxLayout(self.commandFrame)

        self.campusBox = ComboBox(parent=self.view)
        items = ['\u5174\u5e86\u6821\u533a', '\u96c1\u5854\u6821\u533a', '\u521b\u65b0\u6e2f\u6821\u533a', '\u66f2\u6c5f\u6821\u533a', '\u82cf\u5dde\u6821\u533a']
        self.campusBox.addItems(items)

        self.buildingBox = MultiSelectionComboBox(all_select_option=False, parent=self.view)
        self.buildingBox.setPlaceholderText(self.tr('\u9009\u62e9\u6559\u5b66\u697c'))

        self.calendar = CalendarPicker()
        self.calendar.setDate(QDate.currentDate())

        self.cfCalendarComboBox = ComboBox(parent=self.view)
        #
        self.cfCalendarComboBox.addItems([self.tr('\u4eca\u5929'), self.tr('\u660e\u5929')])
        self.cfCalendarComboBox.setCurrentIndex(0)
        self.cfCalendarComboBox.setVisible(False)

        self.searchButton = PrimaryPushButton(self.tr('\u67e5\u8be2'), self.view)
        self.searchButton.setMinimumWidth(150)
        self.searchButton.clicked.connect(self._onSearchButtonClicked)

        self.cfSearchButton = PrimaryPushButton(self.tr('\u67e5\u8be2'), self.view)
        self.cfSearchButton.setMinimumWidth(150)
        self.cfSearchButton.setVisible(False)

        self.exportButton = PushButton(self.tr('\u5bfc\u51fa\u56fe\u7247...'), self.view)
        self.exportButton.clicked.connect(self._onExportButtonClicked)

        self.emptyRoomTable = TableWidget(self.view)
        #
        self.emptyRoomTable.setRowCount(7)
        self.emptyRoomTable.setColumnCount(14)
        self.emptyRoomTable.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)

        self.emptyRoomTable.setHorizontalHeaderLabels(
            [self.tr('\u5ea7\u4f4d'), "1", "2", "3", "4", self.tr('\u5348\u4f11'), "5", "6", "7", "8", self.tr('\u665a\u4f11'), "9", "10", "11"])
        self.emptyRoomTable.verticalHeader().setVisible(False)
        self.emptyRoomTable.setEditTriggers(TableWidget.NoEditTriggers)
        self.emptyRoomTable.setSelectionMode(TableWidget.SelectionMode.NoSelection)

        self.commandLayout.addWidget(self.campusBox, stretch=1)
        self.commandLayout.addWidget(self.buildingBox, stretch=2)
        self.commandLayout.addWidget(self.calendar, stretch=1)
        self.commandLayout.addWidget(self.cfCalendarComboBox, stretch=1)
        self.commandLayout.addWidget(self.searchButton, stretch=1)
        self.commandLayout.addWidget(self.cfSearchButton, stretch=1)
        self.commandLayout.addWidget(self.exportButton, stretch=1)

        self.thread_ = EmptyRoomThread()
        self.thread_.finished.connect(self.unlock)
        self.thread_.result.connect(self._onReceiveResultAndSave)
        self.thread_.error.connect(self.onThreadError)
        self.thread_.success.connect(self.onThreadSuccess)

        self.cfThread = CFEmptyRoomThread()
        self.cfThread.finished.connect(self.unlock)
        self.cfThread.result.connect(self._onReceiveResultAndSave)
        self.cfThread.error.connect(self.onThreadError)
        self.cfThread.success.connect(self.onThreadSuccess)

        self.processWidget = ProcessWidget(self.thread_, parent=self.view, stoppable=True)
        self.processWidget.setVisible(False)

        self.cfProcessWidget = ProcessWidget(self.cfThread, parent=self.view, stoppable=True)
        self.cfProcessWidget.setVisible(False)

        #
        self._pendingRoomData = {}  #
        self._loadRoomIndex = 0  #
        self._roomBatchSize = 10  #
        self._loadRoomTimer = QTimer(self)  #
        self._roomLabels = []  #

        self.viewLayout.addWidget(self.commandFrame)
        self.viewLayout.addWidget(self.processWidget)
        self.viewLayout.addWidget(self.cfProcessWidget)
        self.viewLayout.addWidget(self.emptyRoomTable, stretch=1)

        #
        self._updateBuildingBox(save_setting=False)

        self.loadQuerySetting()
        self.loadQueryResult()
        self.campusBox.currentIndexChanged.connect(self._updateBuildingBox)
        self.buildingBox.selectChanged.connect(self.saveQuerySetting)
        self.methodComboBox.currentIndexChanged.connect(self._onMethodComboBoxChanged)
        self.cfSearchButton.clicked.connect(self._onCFSearchButtonClicked)

        cfg.themeChanged.connect(self._onThemeChanged)
        accounts.currentAccountChanged.connect(self._onCurrentAccountChanged)

        self._onCurrentAccountChanged()

        StyleSheet.EMPTY_ROOM_INTERFACE.apply(self)
        self.setWidget(self.view)
        self.setWidgetResizable(True)

    @pyqtSlot()
    def _updateBuildingBox(self, save_setting=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        selected_campus = self.campusBox.currentText()
        if not selected_campus:
            self.buildingBox.clear()
            return

        buildings = CAMPUS_BUILDING_DICT.get(selected_campus, [])

        self.buildingBox.clear()
        self.buildingBox.addItems(buildings)

        if save_setting:
            self.saveQuerySetting()

    @pyqtSlot()
    def _onCurrentAccountChanged(self):
        if accounts.current is not None:
            if accounts.current.type == accounts.current.POSTGRADUATE:
                self.methodComboBox.setCurrentIndex(1)
                self.methodComboBox.setEnabled(False)
                self.selectQueryType(use_cloudflare=True)
            else:
                self.methodComboBox.setEnabled(True)
                self.selectQueryType(use_cloudflare=self.methodComboBox.currentIndex() == 1)

    @pyqtSlot()
    def _onMethodComboBoxChanged(self):
        self.selectQueryType(use_cloudflare=self.methodComboBox.currentIndex() == 1)

    def selectQueryType(self, use_cloudflare=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if use_cloudflare:
            self.cfCalendarComboBox.setVisible(True)
            self.cfSearchButton.setVisible(True)
            self.calendar.setVisible(False)
            self.searchButton.setVisible(False)
        else:
            self.cfCalendarComboBox.setVisible(False)
            self.cfSearchButton.setVisible(False)
            self.calendar.setVisible(True)
            self.searchButton.setVisible(True)

    @pyqtSlot()
    def _onSearchButtonClicked(self):
        if accounts.current is not None and accounts.current.type == accounts.current.POSTGRADUATE:
            self.error("", self.tr('\u7814\u7a76\u751f\u8d26\u53f7\u8bf7\u4f7f\u7528 Cloudflare CDN \u65b9\u5f0f\u67e5\u8be2'), duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)
            return

        if not self.campusBox.currentText() or not self.buildingBox.selectedItems():
            self.error("", self.tr('\u8bf7\u9009\u62e9\u6821\u533a\u548c\u6559\u5b66\u697c\u3002'), duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)
            return

        self.lock()
        self.thread_.campus_name = self.campusBox.currentText()
        self.thread_.building_names = [one.text for one in self.buildingBox.selectedItems()]
        self.thread_.date = self.calendar.getDate().toPyDate().isoformat()
        self.processWidget.setVisible(True)
        self.thread_.start()

    @pyqtSlot()
    def _onCFSearchButtonClicked(self):
        if not cfg.hasReadCloudflareTip.value:
            if not self.showCFTip():
                return

        if not self.campusBox.currentText() or not self.buildingBox.selectedItems():
            self.error("", self.tr('\u8bf7\u9009\u62e9\u6821\u533a\u548c\u6559\u5b66\u697c\u3002'), duration=3000, position=InfoBarPosition.TOP_RIGHT,
                       parent=self)
            return

        self.lock()
        self.cfThread.campus_name = self.campusBox.currentText()
        self.cfThread.building_names = [one.text for one in self.buildingBox.selectedItems()]
        index = self.cfCalendarComboBox.currentIndex()
        if index == 1:
            self.cfThread.date = datetime.date.today() + datetime.timedelta(days=1)
        else:
            self.cfThread.date = datetime.date.today()
        self.cfProcessWidget.setVisible(True)
        self.cfThread.start()

    def showCFTip(self) -> bool:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        w = MessageBox(self.tr('Cloudflare CDN \u4f7f\u7528\u8bf4\u660e'), self.tr('\u7a0b\u5e8f\u5c06\u4ece Cloudflare CDN \u83b7\u53d6\u7a7a\u95f2\u6559\u5ba4\u4fe1\u606f\uff0c\u8fd9\u79cd\u65b9\u5f0f\u4e0d\u9700\u8981\u767b\u5f55\u6821\u56ed\u7f51\uff0c\u4f46\u6570\u636e\u53ef\u80fd\u4e0d\u662f\u6700\u65b0\u7684\u3002\n'
                                                               '\u83b7\u53d6\u6570\u636e\u65f6\uff0c\u7a0b\u5e8f\u4e0d\u4f1a\u53d1\u9001\u4efb\u4f55\u4e0e\u8d26\u6237\u76f8\u5173\u7684\u9690\u79c1\u4fe1\u606f\u3002\n'
                                                               '\u6b64\u529f\u80fd\u5e76\u4e0d\u4fdd\u8bc1\u7a33\u5b9a\uff0c\u5982\u679c\u51fa\u73b0\u9519\u8bef\uff0c\u8bf7\u6539\u7528\u76f4\u63a5\u67e5\u8be2\u65b9\u5f0f\u3002'),
                       self)
        w.yesButton.setText(self.tr('\u7ee7\u7eed'))
        w.cancelButton.setText(self.tr('\u53d6\u6d88'))
        if w.exec():
            cfg.hasReadCloudflareTip.value = True
            return True
        else:
            return False

    @pyqtSlot()
    def _onExportButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        path, ok = QFileDialog.getSaveFileName(
            parent=self,
            caption=self.tr('\u4fdd\u5b58\u7a7a\u95f2\u6559\u5ba4\u4e3a\u56fe\u7247'),
            directory=QStandardPaths.writableLocation(QStandardPaths.DesktopLocation),
            filter='PNG (*.png)'
        )
        if not ok or not path:
            return
        self.exportTableToImage(path)
        self.success(self.tr('\u5bfc\u51fa\u6210\u529f'), self.tr('\u7a7a\u95f2\u6559\u5ba4\u5df2\u6210\u529f\u5bfc\u51fa\u4e3a\u56fe\u7247\u3002'), duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)

    @pyqtSlot(dict)
    def _onReceiveResultAndSave(self, result: dict):
        self.saveQueryResult(result)
        self._onReceiveResult(result)

    @pyqtSlot(dict)
    def _onReceiveResult(self, empty_room_info: dict):
        #
        self._loadRoomTimer.stop()

        #
        self.emptyRoomTable.clearContents()
        self.emptyRoomTable.setRowCount(len(empty_room_info))
        self.emptyRoomTable.verticalHeader().setVisible(True)
        self.emptyRoomTable.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)

        #
        self._pendingRoomData = empty_room_info
        self._roomLabels = list(empty_room_info.keys())
        self._loadRoomIndex = 0

        #
        self.emptyRoomTable.setVerticalHeaderLabels(self._roomLabels)

        #
        self.emptyRoomTable.verticalHeader().setDefaultSectionSize(40)

        #
        if empty_room_info:
            QTimer.singleShot(50, self._startLoadingRooms)  #

    def _startLoadingRooms(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._loadRoomIndex >= len(self._roomLabels):
            return

        #
        batch_data = {}
        for i in range(self._roomBatchSize):
            index = self._loadRoomIndex + i
            if index >= len(self._roomLabels):
                break
            room = self._roomLabels[index]
            batch_data[room] = self._pendingRoomData[room]

        #
        self._updateTableWithRoomData(batch_data)

        #
        self._loadRoomIndex += len(batch_data)

        #
        if self._loadRoomIndex < len(self._roomLabels):
            QTimer.singleShot(50, self._startLoadingRooms)  #

    def _updateTableWithRoomData(self, room_data: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for room, value in room_data.items():
            row = self._roomLabels.index(room)
            status = value["status"]
            self.emptyRoomTable.setItem(row, 0, QTableWidgetItem(str(value["size"])))
            for period in range(11):
                #
                is_occupied = status[period] == 1
                cell_widget = CellWidget(is_occupied=is_occupied)
                self.emptyRoomTable.setCellWidget(row, self._getSuitablePeriod(period), cell_widget)

    @pyqtSlot()
    def _onThemeChanged(self):
        #
        #
        for row in range(self.emptyRoomTable.rowCount()):
            item = self.emptyRoomTable.item(row, 0)
            if item is not None:
                item.setForeground(Qt.GlobalColor.white if isDarkTheme() else Qt.GlobalColor.black)

    @staticmethod
    def _getSuitablePeriod(period):
        if 0 <= period <= 3:
            return period + 1
        elif 4 <= period <= 7:
            return period + 2
        else:
            return period + 3

    def lock(self):
        self.searchButton.setEnabled(False)

    def unlock(self):
        self.searchButton.setEnabled(True)

    @pyqtSlot(str, str)
    def onThreadError(self, title, msg):
        self.error(title, msg, duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)

    @pyqtSlot(str, str)
    def onThreadSuccess(self, title, msg):
        self.success(title, msg, duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)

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
            self._onlyNotice = InfoBar.success(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT,
                                               parent=parent, isClosable=True)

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
            self._onlyNotice = InfoBar.error(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent,
                                             isClosable=True)

    def saveQuerySetting(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        manager = DataManager()
        manager.write_json("empty_room_query.json", {
            "campus": self.campusBox.currentText(),
            "buildings": [one.text for one in self.buildingBox.selectedItems()]
        }, allow_overwrite=True)

    def loadQuerySetting(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        manager = DataManager()
        try:
            data = manager.read_json("empty_room_query.json")
        except (OSError, json.JSONDecodeError, KeyError):
            return

        campus = data.get("campus", "")
        buildings = data.get("buildings", [])

        if campus:
            index = self.campusBox.findText(campus)
            if index != -1:
                self.campusBox.setCurrentIndex(index)

        self.buildingBox.clear()
        self.buildingBox.addItems(CAMPUS_BUILDING_DICT.get(campus, []))

        for building in buildings:
            index = self.buildingBox.findText(building)
            if index != -1:
                self.buildingBox.addSelectIndex(index)

    def exportTableToImage(self, image_path: str):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        original_size = self.emptyRoomTable.size()

        #
        total_width = self.emptyRoomTable.verticalHeader().width()
        total_height = self.emptyRoomTable.horizontalHeader().height()

        for row in range(self.emptyRoomTable.rowCount()):
            total_height += self.emptyRoomTable.rowHeight(row)
        for col in range(self.emptyRoomTable.columnCount()):
            total_width += self.emptyRoomTable.columnWidth(col)

        #
        self.emptyRoomTable.resize(total_width, total_height)

        #
        image = QPixmap(self.emptyRoomTable.size())
        image.fill(Qt.white)
        #
        FluentStyleSheet.TABLE_VIEW.apply(self.emptyRoomTable, theme=Theme.LIGHT)
        for row in range(self.emptyRoomTable.rowCount()):
            item = self.emptyRoomTable.item(row, 0)
            if item is not None:
                item.setForeground(Qt.GlobalColor.black)
            for col in range(self.emptyRoomTable.columnCount()):
                item = self.emptyRoomTable.cellWidget(row, col)
                if item is not None:
                    item.lightTheme()

        self.emptyRoomTable.render(image)

        #
        self.emptyRoomTable.resize(original_size)
        FluentStyleSheet.TABLE_VIEW.apply(self.emptyRoomTable, theme=Theme.AUTO)
        for row in range(self.emptyRoomTable.rowCount()):
            item = self.emptyRoomTable.item(row, 0)
            if item is not None:
                item.setForeground(Qt.GlobalColor.white if isDarkTheme() else Qt.GlobalColor.black)
            for col in range(self.emptyRoomTable.columnCount()):
                item = self.emptyRoomTable.cellWidget(row, col)
                if item is not None:
                    item._onThemeChanged()

        #
        image.save(image_path)

    @staticmethod
    def saveQueryResult(result: dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        manager = DataManager()
        manager.write_json("empty_room_result.json", result, allow_overwrite=True)

    def loadQueryResult(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        manager = DataManager()
        try:
            result = manager.read_json("empty_room_result.json")
        except (OSError, json.JSONDecodeError):
            return

        self._onReceiveResult(result)
