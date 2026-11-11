import datetime
import json
import platform
import sys

from PyQt5.QtCore import Qt, pyqtSlot, QUrl, QTimer
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QActionGroup, QSizePolicy
from qfluentwidgets import ScrollArea, CommandBar, FluentIcon, Action, BodyLabel, PrimaryPushButton, \
    TransparentDropDownPushButton, setFont, CheckableMenu, MenuIndicatorType, InfoBarPosition, InfoBar, CaptionLabel, \
    MessageBox, SearchLineEdit

from app.search import fuzzy_score, rank_items
from ..components.NoticeCard import NoticeCard
from ..threads.NoticeThread import NoticeThread
from ..threads.ProcessWidget import ProcessWidget
from ..utils import StyleSheet, cfg
from ..utils.notification import notify
from ..utils.cache import cacheManager, dataManager
from notification import NotificationManager, Notification, get_source_name


class NoticeInterface(ScrollArea):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)

        self.setObjectName("noticeInterface")

        self.view = QWidget(self)
        self.view.setObjectName("view")
        self.vBoxLayout = QVBoxLayout(self.view)
        self.vBoxLayout.setContentsMargins(24, 18, 24, 18)
        self.vBoxLayout.setSpacing(10)

        self.main_window = main_window

        self.commandBar = CommandBar(self)
        self.commandBar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.editAction = Action(FluentIcon.EDIT, self.tr('\u7f16\u8f91\u67e5\u8be2\u7f51\u7ad9'), self.commandBar)
        self.editAction.triggered.connect(self.onEditButtonClicked)
        self.refreshAction = Action(FluentIcon.SYNC, self.tr('\u7acb\u523b\u5237\u65b0'), self.commandBar)
        self.refreshAction.triggered.connect(self.onGetNoticeButtonClicked)
        self.confirmAction = Action(FluentIcon.ACCEPT, self.tr('\u5168\u90e8\u5df2\u8bfb'), self.commandBar)
        self.confirmAction.triggered.connect(self.onReadAllButtonClicked)
        self.commandBar.addAction(self.editAction)
        self.commandBar.addAction(self.refreshAction)
        self.commandBar.addAction(self.confirmAction)
        #
        self.sortButton = TransparentDropDownPushButton(FluentIcon.SYNC, self.tr('\u6392\u5e8f\u65b9\u5f0f'))
        self.sortButton.setFixedHeight(34)
        setFont(self.sortButton, 12)
        #
        self.sourceSortGroup = QActionGroup(self)
        self.sourceUpAction = Action(FluentIcon.UP, self.tr('\u6765\u6e90\u6b63\u5e8f'), self, checkable=True)
        self.sourceDownAction = Action(FluentIcon.DOWN, self.tr('\u6765\u6e90\u5012\u5e8f'), self, checkable=True)
        self.sourceNoAction = Action(FluentIcon.HIDE, self.tr('\u4e0d\u6309\u6765\u6e90\u6392\u5e8f'), self, checkable=True)
        self.sourceSortGroup.addAction(self.sourceUpAction)
        self.sourceSortGroup.addAction(self.sourceDownAction)
        self.sourceSortGroup.addAction(self.sourceNoAction)
        #
        self.timeSortGroup = QActionGroup(self)
        self.timeUpAction = Action(FluentIcon.UP, self.tr('\u65f6\u95f4\u65b0-\u65e7'), self, checkable=True)
        self.timeDownAction = Action(FluentIcon.DOWN, self.tr('\u65f6\u95f4\u65e7-\u65b0'), self, checkable=True)
        self.timeSortGroup.addAction(self.timeUpAction)
        self.timeSortGroup.addAction(self.timeDownAction)

        #
        self.sourceNoAction.setChecked(True)
        self.timeUpAction.setChecked(True)

        self.sourceUpAction.triggered.connect(self.sort_by_selected_method)
        self.sourceDownAction.triggered.connect(self.sort_by_selected_method)
        self.sourceNoAction.triggered.connect(self.sort_by_selected_method)
        self.timeUpAction.triggered.connect(self.sort_by_selected_method)
        self.timeDownAction.triggered.connect(self.sort_by_selected_method)

        #
        self.sortMenu = CheckableMenu(parent=self, indicatorType=MenuIndicatorType.RADIO)
        self.sortMenu.addActions([
            self.sourceUpAction,
            self.sourceDownAction,
            self.sourceNoAction,
        ])
        self.sortMenu.addSeparator()
        self.sortMenu.addActions([
            self.timeUpAction,
            self.timeDownAction
        ])

        self.sortButton.setMenu(self.sortMenu)
        self.commandBar.addWidget(self.sortButton)

        self.commandBar.setMinimumWidth(0)
        self.commandBar.setMaximumWidth(760)
        self.commandBar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.vBoxLayout.addWidget(self.commandBar, alignment=Qt.AlignTop)
        self.searchEdit = SearchLineEdit(self)
        self.searchEdit.setPlaceholderText(self.tr('\u641c\u7d22\u901a\u77e5\u6807\u9898\u3001\u6765\u6e90\u3001\u6807\u7b7e\u6216\u65e5\u671f'))
        self.searchEdit.setClearButtonEnabled(True)
        self.searchEdit.setMaximumWidth(760)
        self.searchEdit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.searchEdit.setFixedHeight(38)
        self.searchEdit.textChanged.connect(self.onNoticeSearchChanged)
        self.vBoxLayout.addWidget(self.searchEdit, alignment=Qt.AlignTop)
        self.statusLayout = QHBoxLayout()
        self.statusLayout.setContentsMargins(0, 0, 0, 0)
        self.statusLayout.setSpacing(12)
        self.searchResultLabel = CaptionLabel(self)
        self.searchResultLabel.setVisible(False)
        self.statusLayout.addWidget(self.searchResultLabel)
        self.statusLayout.addStretch(1)
        self.filterHintLabel = CaptionLabel(self.tr('\u5df2\u542f\u7528\u8fc7\u6ee4\u89c4\u5219'), self)
        self.statusLayout.addWidget(self.filterHintLabel)
        self.filterHintLabel.setVisible(False)
        self.vBoxLayout.addLayout(self.statusLayout)

        #
        self.noticeManager = self.load_or_create_manager()
        self.noticeThread = NoticeThread(self.noticeManager)
        self.noticeThread.notices.connect(self.onGetNotices)
        self.noticeThread.error.connect(self.onThreadError)
        self.noticeThread.finished.connect(self.unlock)
        self.processWidget = ProcessWidget(self.noticeThread, self, stoppable=True)
        self.processWidget.setMaximumWidth(760)
        self.processWidget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.vBoxLayout.addWidget(self.processWidget, alignment=Qt.AlignTop)
        self.processWidget.setVisible(False)

        #
        self.startFrame = QFrame(self.view)
        self.startFrameLayout = QVBoxLayout(self.startFrame)

        self.startLabel = BodyLabel(self.tr('\u4f60\u9700\u8981\u67e5\u8be2\u54ea\u4e9b\u7f51\u7ad9\u7684\u901a\u77e5\uff1f'), self.startFrame)
        self.startButton = PrimaryPushButton(self.tr('\u6dfb\u52a0\u901a\u77e5\u914d\u7f6e'), self.startFrame)
        self.startFrameLayout.addWidget(self.startLabel, alignment=Qt.AlignHCenter)
        self.startButton.setFixedWidth(150)
        self.startButton.clicked.connect(self.onEditButtonClicked)
        self.startFrameLayout.addWidget(self.startButton, alignment=Qt.AlignHCenter)

        self.vBoxLayout.addWidget(self.startFrame, stretch=1, alignment=Qt.AlignVCenter | Qt.AlignHCenter)

        #
        self.emptyFrame = QFrame(self.view)
        self.emptyFrameLayout = QVBoxLayout(self.emptyFrame)
        self.emptyLabel = BodyLabel(self.tr('\u5c1a\u65e0\u5df2\u83b7\u53d6\u7684\u901a\u77e5'), self.emptyFrame)
        self.emptyFrameLayout.addWidget(self.emptyLabel, alignment=Qt.AlignHCenter)
        self.emptyButton = PrimaryPushButton(self.tr('\u70b9\u51fb\u83b7\u53d6\u901a\u77e5'), self.emptyFrame)
        self.emptyButton.setFixedWidth(150)
        self.emptyButton.clicked.connect(self.onGetNoticeButtonClicked)
        self.emptyFrameLayout.addWidget(self.emptyButton, alignment=Qt.AlignHCenter)

        self.vBoxLayout.addWidget(self.emptyFrame, stretch=1, alignment=Qt.AlignVCenter | Qt.AlignHCenter)

        self._lastNotices = None
        self._forcePush = False

        #
        self.noticeFrame = QFrame(self.view)
        self.noticeFrameLayout = QVBoxLayout(self.noticeFrame)
        self.noticeFrameLayout.setContentsMargins(0, 0, 0, 0)
        self.noticeFrameLayout.setAlignment(Qt.AlignTop)
        self.noticeFrame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        #
        self.noticeWidgets = []

        self.vBoxLayout.addWidget(self.noticeFrame, stretch=1)

        self.updateFilterHint()

        #
        try:
            notice_data = cacheManager.read_json("notification.json")
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            notice_data = []
        self.notices = self.noticeManager.load_notifications(notice_data)
        #
        self._pendingNotices = self.notices[:]  #
        self._loadIndex = 0  #
        self._batchSize = 5  #
        self._loadTimer = QTimer(self)  #
        self._loadTimer.timeout.connect(self._loadNextBatch)

        #
        self.sort_notices_data_only()

        #
        if not self.noticeManager.subscription:
            self.switchTo(self.startFrame)
        else:
            #
            if self.notices:
                self.switchTo(self.noticeFrame)
                #
                QTimer.singleShot(100, self._startLoadingNotices)  #
            else:
                self.switchTo(self.emptyFrame)

        #
        self._onlyNotice = None

        StyleSheet.NOTICE_INTERFACE.apply(self)
        self.setWidget(self.view)
        self.setWidgetResizable(True)

    def lock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.editAction.setEnabled(False)
        self.emptyButton.setEnabled(False)
        self.refreshAction.setEnabled(False)

    def unlock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.editAction.setEnabled(True)
        self.emptyButton.setEnabled(True)
        self.refreshAction.setEnabled(True)

    def updateFilterHint(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.noticeManager.subscription:
            for one in self.noticeManager.subscription:
                if one in self.noticeManager.ruleset:
                    if any([o.enable for o in self.noticeManager.ruleset[one]]):
                        #
                        self.filterHintLabel.setVisible(True)
                        break
            else:
                self.filterHintLabel.setVisible(False)
        else:
            self.filterHintLabel.setVisible(False)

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

    @pyqtSlot(str, str)
    def onThreadError(self, title, msg):
        self.error(title, msg, duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)

    @pyqtSlot()
    def onEditButtonClicked(self):
        self.main_window.switchTo(self.main_window.notice_setting_interface)

    @pyqtSlot()
    def onGetNoticeButtonClicked(self):
        self.processWidget.setVisible(True)
        self.lock()
        #
        if not self.notices:
            self.noticeThread.pages = 2
        else:
            self.noticeThread.pages = 1
        self.noticeThread.start()

    @pyqtSlot()
    def onReadAllButtonClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        for notice in self.notices:
            notice.is_read = True
        for one in self.noticeWidgets:
            one.updateChangeReadStatusAction()
        #
        self.save_notification()

    def sort_notices(self, source_primary=True, reverse_source=False, reverse_time=True):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.notices.sort(key=lambda x: x.date, reverse=reverse_time)

        if source_primary:
            self.notices.sort(key=lambda x: get_source_name(x.source), reverse=reverse_source)

        self.notices.sort(key=lambda x: x.is_read, reverse=False)
        #
        for one in self.noticeWidgets:
            self.noticeFrameLayout.removeWidget(one)
        if self.noticeWidgets:
            self.noticeWidgets.sort(key=lambda x: self.notices.index(x.notice))
        for one in self.noticeWidgets:
            self.noticeFrameLayout.addWidget(one)
        self.save_notification()

    def sort_notices_data_only(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.notices.sort(key=lambda x: x.date, reverse=True)
        self.notices.sort(key=lambda x: get_source_name(x.source), reverse=False)
        self.notices.sort(key=lambda x: x.is_read, reverse=False)

    def sort_by_selected_method(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        source_primary = not self.sourceNoAction.isChecked()
        reverse_source = self.sourceUpAction.isChecked()
        reverse_time = self.timeUpAction.isChecked()
        self.sort_notices(source_primary, reverse_source, reverse_time)

    @staticmethod
    def _noticeSearchValues(notice: Notification):
        return (
            notice.title,
            get_source_name(notice.source),
            notice.source,
            notice.date.isoformat(),
            *sorted(notice.tags),
        )

    def _noticeMatchesCurrentSearch(self, notice: Notification) -> bool:
        return fuzzy_score(self.searchEdit.text(), self._noticeSearchValues(notice)) is not None

    @pyqtSlot(str)
    def onNoticeSearchChanged(self, query: str) -> None:
        ranked = rank_items(self.notices, query, self._noticeSearchValues)
        matched_ids = {id(notice) for notice in ranked}
        for widget in self.noticeWidgets:
            widget.setVisible(id(widget.notice) in matched_ids)
        if query.strip():
            self.searchResultLabel.setText(self.tr(f"\u627e\u5230 {len(ranked)} / {len(self.notices)} \u6761\u901a\u77e5"))
            self.searchResultLabel.setVisible(True)
        else:
            self.searchResultLabel.setVisible(False)

    @pyqtSlot(Notification)
    def onNoticeChanged(self, notice):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        self.save_notification()

    @pyqtSlot(Notification)
    def onNoticeClicked(self, notice):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        #
        notice.is_read = True
        for one in self.noticeWidgets:
            one.updateChangeReadStatusAction()
        #
        self.save_notification()
        QDesktopServices().openUrl(QUrl(notice.link))

    @pyqtSlot(list)
    def onGetNotices(self, notices):
        for notice in notices:
            #
            if notice in self.notices:
                continue
            self.notices.append(notice)
            #
            notice_card = NoticeCard(notice, self.noticeFrame)
            notice_card.noticeChanged.connect(self.onNoticeChanged)
            notice_card.noticeClicked.connect(self.onNoticeClicked)
            notice_card.setVisible(self._noticeMatchesCurrentSearch(notice))
            #
            self.noticeFrameLayout.addWidget(notice_card)
            #
            self.noticeWidgets.append(notice_card)

        self.sort_by_selected_method()

        #
        if self.notices:
            self.switchTo(self.noticeFrame)
        #
        self.save_notification()

    @pyqtSlot()
    def onTimerSearch(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        last_time = cfg.lastSearchTime.value
        now = datetime.datetime.now()
        scheduled_time = datetime.datetime.combine(now.date(), cfg.noticeSearchTime.value)
        if now >= scheduled_time > last_time:
            #
            self.startBackgroundSearch()
            #
            cfg.lastSearchTime.value = now

    def startBackgroundSearch(self, force_push=False):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._forcePush = force_push
        self.noticeThread.pages = 1
        self.noticeThread.notices.connect(self.onGetScheduledNotices)
        self._lastNotices = self.notices[:]
        #
        if not self.noticeManager.subscription:
            if self.main_window.isVisible():
                #
                box = MessageBox(self.tr('\u65e0\u6cd5\u83b7\u53d6\u901a\u77e5'), self.tr('\u60a8\u8fd8\u6ca1\u6709\u8bbe\u7f6e\u8981\u83b7\u53d6\u901a\u77e5\u7684\u7f51\u7ad9\uff0c\u8bf7\u524d\u5f80\u901a\u77e5\u67e5\u8be2\u9875\u9762\u8bbe\u7f6e\u3002'), self.main_window)
                box.yesButton.hide()
                box.cancelButton.setText(self.tr('\u597d\u7684'))
                box.exec()
            return
        self.noticeThread.start()

    @pyqtSlot(list)
    def onGetScheduledNotices(self, notices):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            self.noticeThread.notices.disconnect(self.onGetScheduledNotices)
        except TypeError:
            #
            pass

        filtered_notices = [notice for notice in notices if notice not in self._lastNotices]
        sources = set()
        count = len(filtered_notices)
        for notice in filtered_notices:
            sources.add(get_source_name(notice.source))
        try:
            if count > 0:
                notify(title=self.tr('\u897f\u5b89\u4ea4\u901a\u5927\u5b66\u7f51\u7ad9\u6709\u65b0\u7684\u901a\u77e5'), message=f"{self.tr('\u6765\u81ea')} {', '.join(sources)} {self.tr('\u7684')} {count} {self.tr('\u6761\u65b0\u901a\u77e5')}")
            elif self._forcePush:
                #
                notify(title='\u6ca1\u6709\u65b0\u7684\u901a\u77e5', message='\u73b0\u5728\u7684\u901a\u77e5\u5df2\u7ecf\u662f\u6700\u65b0\u7684')
        except NotImplementedError as e:
            #
            if self.main_window.isVisible():
                box = MessageBox(self.tr('\u63a8\u9001\u901a\u77e5\u5931\u8d25'), self.tr('\u9519\u8bef\u4fe1\u606f\u5982\u4e0b\uff1a') + "\n" + str(e), self.main_window)
                box.yesButton.hide()
                box.cancelButton.setText(self.tr('\u597d\u7684'))
                box.exec()
            else:
                self.error(self.tr('\u65e0\u6cd5\u63a8\u9001\u901a\u77e5'), str(e))

    def save_notification(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        list_ = self.noticeManager.dump_notifications(self.notices)
        cacheManager.write_json("notification.json", list_, allow_overwrite=True)

    def switchTo(self, item):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if item == self.startFrame:
            self.startFrame.setVisible(True)
            self.emptyFrame.setVisible(False)
            self.noticeFrame.setVisible(False)
        elif item == self.emptyFrame:
            self.startFrame.setVisible(False)
            self.emptyFrame.setVisible(True)
            self.noticeFrame.setVisible(False)
        else:
            self.startFrame.setVisible(False)
            self.emptyFrame.setVisible(False)
            self.noticeFrame.setVisible(True)

    @staticmethod
    def load_or_create_manager():
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        try:
            config_file = dataManager.read_json("notification_config.json")
            manager = NotificationManager.load_or_create(config_file)
        except (FileNotFoundError, KeyError, json.JSONDecodeError):
            manager = NotificationManager()
        return manager

    def save_manager(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        config = self.noticeManager.dump_config()
        dataManager.write_json("notification_config.json", config, allow_overwrite=True)

    @pyqtSlot()
    def onSettingQuit(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.save_manager()
        #
        removed_ids = {
            id(notice)
            for notice in self.notices
            if not self.noticeManager.satisfy_filter(notice)
        }
        self.notices = [notice for notice in self.notices if id(notice) not in removed_ids]
        for widget in list(self.noticeWidgets):
            if id(widget.notice) not in removed_ids:
                continue
            self.noticeFrameLayout.removeWidget(widget)
            self.noticeWidgets.remove(widget)
            widget.deleteLater()
        self._pendingNotices = [
            notice for notice in self._pendingNotices if id(notice) not in removed_ids
        ]
        self.onNoticeSearchChanged(self.searchEdit.text())

        self.save_notification()
        self.updateFilterHint()
        if not self.noticeManager.subscription:
            self.switchTo(self.startFrame)
        else:
            #
            if self.notices:
                self.switchTo(self.noticeFrame)
                #
                self.onGetNoticeButtonClicked()
            else:
                self.switchTo(self.emptyFrame)

    @pyqtSlot()
    def _loadNextBatch(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._loadIndex >= len(self._pendingNotices):
            #
            self._loadTimer.stop()
            return

        #
        endIndex = min(self._loadIndex + self._batchSize, len(self._pendingNotices))
        currentBatch = self._pendingNotices[self._loadIndex:endIndex]

        for notice in currentBatch:
            #
            notice_card = NoticeCard(notice, self.noticeFrame)
            notice_card.noticeChanged.connect(self.onNoticeChanged)
            notice_card.noticeClicked.connect(self.onNoticeClicked)
            notice_card.setVisible(self._noticeMatchesCurrentSearch(notice))
            #
            self.noticeFrameLayout.addWidget(notice_card)
            #
            self.noticeWidgets.append(notice_card)

        self._loadIndex = endIndex

    @pyqtSlot()
    def _startLoadingNotices(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._loadTimer.start(100)  #
