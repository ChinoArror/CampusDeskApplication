from __future__ import annotations

import os
import sys
import shlex
import threading

import keyring
import keyring.errors
from PyQt5.QtCore import pyqtSlot, QUrl, pyqtSignal, QTimer
from qfluentwidgets import ScrollArea, ExpandLayout, SettingCardGroup, ComboBoxSettingCard, setTheme, \
    setThemeColor, PrimaryPushSettingCard, PushSettingCard, InfoBar, MessageBox, \
    LineEdit, SwitchButton, IndicatorPosition, BodyLabel, HyperlinkLabel
from qfluentwidgets import FluentIcon as FIF
from PyQt5.QtWidgets import QWidget, QApplication, QFileDialog
from PyQt5.QtGui import QColor, QDesktopServices

from .cards.copyable_switch_card import CopyablePushSettingCard
from .cards.custom_switch_card import CustomSwitchSettingCard
from .components.CustomMessageBox import ConfirmBox
from .sub_interfaces.ResetVisitorIdDialog import ResetVisitorIdDialog
from .utils.account import KEYRING_SERVICE_NAME
from .utils.auto_start import add_to_startup, delete_from_startup
from .utils.config import cfg, TraySetting
from .utils import accounts, LOG_DIRECTORY, DEFAULT_ACCOUNT_PATH
from .sessions.session_backend import AccessMode
from .utils.session_manager import SessionManager
from .utils.style_sheet import StyleSheet
from .cards.custom_color_setting_card import CustomColorSettingCard
from .design.icons import DeskIcon
from .cards.scheduled_notice_card import ScheduledNoticeCard
from .sub_interfaces.EncryptDialog import EncryptDialog, DecryptDialog

class NoticeSearchCard(ScheduledNoticeCard):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, interface, parent=None):
        super().__init__(icon=FIF.HISTORY, title='\u5b9a\u671f\u67e5\u8be2\u901a\u77e5', enable_config_item=cfg.noticeAutoSearch,
                         time_config_item=cfg.noticeSearchTime,
                         content='\u6bcf\u5929\u81ea\u52a8\u67e5\u8be2\u5e76\u63a8\u9001\u65b0\u901a\u77e5',
                         dialog_parent=interface,
                         parent=parent)


class ScoreSearchCard(ScheduledNoticeCard):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, interface, parent=None):
        super().__init__(icon=FIF.EDUCATION, title='\u5b9a\u671f\u67e5\u8be2\u6210\u7ee9', enable_config_item=cfg.scoreAutoSearch,
                         time_config_item=cfg.scoreSearchTime,
                         content='\u81ea\u52a8\u67e5\u8be2\u5f53\u524d\u8d26\u6237\u6210\u7ee9\u5e76\u63a8\u9001',
                         dialog_parent=interface,
                         parent=parent)

        self._interface = interface

        #
        self.hookEnableLabel = BodyLabel(self.tr('\u67e5\u8be2\u540e\u6267\u884c\u81ea\u5b9a\u4e49\u547d\u4ee4'), self)
        self.hookEnableButton = SwitchButton(self.tr('\u5173'), self, IndicatorPosition.RIGHT)
        self.hookEnableButton.setOnText(self.tr('\u5f00'))

        self.hookProgramLabel = BodyLabel(self.tr('\u547d\u4ee4\u8def\u5f84'), self)
        self.hookProgramEdit = LineEdit(self)
        self.hookProgramEdit.setPlaceholderText(self.tr('\u53ef\u6267\u884c\u6587\u4ef6\u8def\u5f84'))
        self.hookProgramEdit.setClearButtonEnabled(True)

        self.hookArgsLabel = BodyLabel(self.tr('\u547d\u4ee4\u53c2\u6570'), self)
        self.hookArgsEdit = LineEdit(self)
        self.hookArgsEdit.setMinimumWidth(500)
        self.hookArgsEdit.setPlaceholderText(self.tr('\u53c2\u6570\uff08\u7a7a\u683c\u5206\u9694\uff0c\u53ef\u7528\u5f15\u53f7\uff09\uff0c\u652f\u6301 ${payload} ${event} ${timestamp} ${nickname}'))
        self.hookArgsEdit.setClearButtonEnabled(True)

        self.hookTimeoutLabel = BodyLabel(self.tr('\u8d85\u65f6\uff08\u79d2\uff09'), self)
        self.hookTimeoutEdit = LineEdit(self)
        self.hookTimeoutEdit.setPlaceholderText(self.tr('\u4f8b\u5982\uff1a15'))
        self.hookTimeoutEdit.setClearButtonEnabled(True)

        self.hookIncludeAllLabel = BodyLabel(self.tr('\u4f20\u51fa\u5b8c\u6574\u6210\u7ee9'), self)
        self.hookIncludeAllButton = SwitchButton(self.tr('\u5173'), self, IndicatorPosition.RIGHT)
        self.hookIncludeAllButton.setOnText(self.tr('\u5f00'))

        self.hookDocLabel = BodyLabel(self.tr('\u6587\u6863'), self)
        self.hookDocLink = HyperlinkLabel(QUrl("https://docs.xjtutoolbox.com/tutorial/scheduled-event.html"), self.tr('\u67e5\u770b\u81ea\u5b9a\u4e49\u547d\u4ee4\u6587\u6863'), self)

        #
        self.add(self.hookEnableLabel, self.hookEnableButton)
        self.add(self.hookProgramLabel, self.hookProgramEdit)
        self.add(self.hookArgsLabel, self.hookArgsEdit)
        self.add(self.hookTimeoutLabel, self.hookTimeoutEdit)
        self.add(self.hookIncludeAllLabel, self.hookIncludeAllButton)

        #
        self.add(self.hookDocLabel, self.hookDocLink)

        #
        self.hookEnableButton.setChecked(cfg.scoreHookEnable.value)
        self.hookProgramEdit.setText(cfg.scoreHookProgram.value)
        self.hookArgsEdit.setText(self._format_args(cfg.scoreHookArgs.value))
        self.hookTimeoutEdit.setText(str(cfg.scoreHookTimeoutSec.value))
        self.hookIncludeAllButton.setChecked(cfg.scoreHookIncludeFullScores.value)

        self._refreshHookControlsEnabled()

        #
        cfg.scoreHookEnable.valueChanged.connect(lambda _: self.hookEnableButton.setChecked(cfg.scoreHookEnable.value))
        cfg.scoreHookProgram.valueChanged.connect(lambda _: self.hookProgramEdit.setText(cfg.scoreHookProgram.value))
        cfg.scoreHookArgs.valueChanged.connect(lambda _: self.hookArgsEdit.setText(self._format_args(cfg.scoreHookArgs.value)))
        cfg.scoreHookTimeoutSec.valueChanged.connect(lambda _: self.hookTimeoutEdit.setText(str(cfg.scoreHookTimeoutSec.value)))
        cfg.scoreHookIncludeFullScores.valueChanged.connect(lambda _: self.hookIncludeAllButton.setChecked(cfg.scoreHookIncludeFullScores.value))

        #
        self.hookEnableButton.checkedChanged.connect(self._onHookEnableChanged)
        self.hookProgramEdit.editingFinished.connect(self._onHookProgramEdited)
        self.hookArgsEdit.editingFinished.connect(self._onHookArgsEdited)
        self.hookTimeoutEdit.editingFinished.connect(lambda: self._onHookIntEdited(self.hookTimeoutEdit, cfg.scoreHookTimeoutSec, 1, 600))
        self.hookIncludeAllButton.checkedChanged.connect(self._onHookIncludeAllChanged)

    @staticmethod
    def _format_args(args: list) -> str:
        try:
            return shlex.join(args)
        except Exception:
            return " ".join(args) if isinstance(args, list) else ""

    def _refreshHookControlsEnabled(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        enabled = bool(cfg.scoreHookEnable.value)
        self.hookProgramEdit.setEnabled(enabled)
        self.hookArgsEdit.setEnabled(enabled)
        self.hookTimeoutEdit.setEnabled(enabled)
        self.hookIncludeAllButton.setEnabled(enabled)

    @pyqtSlot(bool)
    def _onHookEnableChanged(self, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cfg.scoreHookEnable.value = checked
        self._refreshHookControlsEnabled()

    @pyqtSlot(bool)
    def _onHookIncludeAllChanged(self, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cfg.scoreHookIncludeFullScores.value = checked

    @pyqtSlot()
    def _onHookProgramEdited(self):
        cfg.scoreHookProgram.value = self.hookProgramEdit.text().strip()

    @pyqtSlot()
    def _onHookArgsEdited(self):
        text = self.hookArgsEdit.text().strip()
        if not text:
            cfg.scoreHookArgs.value = []
            return
        try:
            cfg.scoreHookArgs.value = shlex.split(text)
        except ValueError as e:
            InfoBar.error(self.tr('\u53c2\u6570\u683c\u5f0f\u9519\u8bef'), str(e), parent=self._interface)
            #
            self.hookArgsEdit.setText(self._format_args(cfg.scoreHookArgs.value))

    def _onHookIntEdited(self, edit: LineEdit, item, minimum: int, maximum: int):
        text = edit.text().strip()
        if not text:
            #
            edit.setText(str(item.value))
            return
        try:
            value = int(text)
        except ValueError:
            InfoBar.error(self.tr('\u6570\u503c\u683c\u5f0f\u9519\u8bef'), self.tr('\u8bf7\u8f93\u5165\u6574\u6570'), parent=self._interface)
            edit.setText(str(item.value))
            return

        if value < minimum or value > maximum:
            InfoBar.error(self.tr('\u6570\u503c\u8303\u56f4\u9519\u8bef'), self.tr(f"\u8bf7\u8f93\u5165 {minimum} - {maximum} \u4e4b\u95f4\u7684\u6574\u6570"), parent=self._interface)
            edit.setText(str(item.value))
            return
        item.value = value


class SettingInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    _campusAccessProbeFinished = pyqtSignal(str)

    def __init__(self, main_window, parent=None):
        super().__init__(parent)

        self.setObjectName("SettingInterface")
        self.view = QWidget(self)
        self.view.setObjectName("scrollWidget")

        self.main_window = main_window
        self._campusAccessProbeRunning = False
        self._campusAccessProbePending = False

        self.expandLayout = ExpandLayout(self.view)

        self.setWidget(self.view)
        self.setWidgetResizable(True)

        accounts.accountEncryptStateChanged.connect(self._onUpdateEncryptStatus)

        #
        #
        self.accountGroup = SettingCardGroup(self.tr('\u8d26\u6237'), self.view)
        self.encryptCard = PrimaryPushSettingCard(self.tr('\u52a0\u5bc6'), FIF.CERTIFICATE,
                                                  self.tr('\u52a0\u5bc6\u8d26\u6237'), self.tr('\u52a0\u5bc6\u672c\u5730\u5b58\u50a8\u7684\u8d26\u6237\u4fe1\u606f\uff0c\u4ee5\u514d\u6cc4\u6f0f'),
                                                  self.accountGroup)
        self.decryptCard = PushSettingCard(self.tr('\u4e0d\u518d\u52a0\u5bc6'), FIF.FINGERPRINT,
                                           self.tr('\u4e0d\u518d\u52a0\u5bc6\u8d26\u6237'), self.tr('\u64a4\u9500\u8d26\u6237\u52a0\u5bc6\uff0c\u91cd\u65b0\u4f7f\u7528\u660e\u6587\u5b58\u50a8\u8d26\u6237\u4fe1\u606f'),
                                           self.accountGroup)
        self.clearCard = PushSettingCard(self.tr('\u6e05\u9664'), FIF.CLEAR_SELECTION,
                                         self.tr('\u6e05\u9664\u6240\u6709\u8d26\u6237'), self.tr('\u6e05\u9664\u672c\u5730\u5b58\u50a8\u7684\u6240\u6709\u8d26\u6237\u4fe1\u606f\u5e76\u64a4\u9500\u8d26\u6237\u52a0\u5bc6'))
        self.showAvatarCard = CustomSwitchSettingCard(
            FIF.EDUCATION,
            self.tr('\u663e\u793a\u5f53\u524d\u8d26\u6237\u5934\u50cf'),
            self.tr('\u5728\u4fa7\u8fb9\u680f\u663e\u793a\u5f53\u524d\u4f7f\u7528\u8d26\u6237\u7684\u5934\u50cf'),
            cfg.showAvatarOnSideBar,
            self.accountGroup
        )
        self.saveKeyringCard = CustomSwitchSettingCard(
            FIF.VPN,
            self.tr('\u4f7f\u7528\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668'),
            self.tr('\u5c06\u8d26\u6237\u5bc6\u7801\u5b58\u50a8\u5728\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668\u4e2d\uff08\u5982 macOS \u94a5\u5319\u4e32\u3001Windows \u51ed\u636e\u7ba1\u7406\u5668\uff09'),
            cfg.useKeyring,
            self.accountGroup
        )
        self.qrcodeLoginCard = CustomSwitchSettingCard(
            FIF.CONNECT,
            self.tr('\u542f\u7528\u4e8c\u7ef4\u7801\u767b\u5f55'),
            self.tr('\u624b\u52a8\u8bbf\u95ee\u5404\u7cfb\u7edf\u65f6\u5f39\u51fa\u4e8c\u7ef4\u7801\u626b\u7801\u767b\u5f55\uff0c\u5b9a\u65f6\u4efb\u52a1\u4ecd\u4f7f\u7528\u8d26\u53f7\u5bc6\u7801'),
            cfg.enableQRCodeLogin,
            self.accountGroup
        )
        self.accountGroup.addSettingCard(self.encryptCard)
        self.accountGroup.addSettingCard(self.decryptCard)
        self.accountGroup.addSettingCard(self.clearCard)
        self.accountGroup.addSettingCard(self.showAvatarCard)
        self.accountGroup.addSettingCard(self.saveKeyringCard)
        self.accountGroup.addSettingCard(self.qrcodeLoginCard)

        self.saveKeyringCard.checkedChanged.connect(self._onSaveKeyringChanged)
        self._onUpdateEncryptStatus()

        #
        self.sessionGroup = SettingCardGroup(self.tr('\u767b\u5f55\u72b6\u6001'), self.view)
        self.keepSessionCard = CustomSwitchSettingCard(
            FIF.VPN,
            self.tr('\u9000\u51fa\u65f6\u4fdd\u7559\u767b\u5f55\u72b6\u6001'),
            self.tr('\u4fdd\u5b58\u7cfb\u7edf\u7684\u8bbf\u95ee\u51ed\u8bc1\uff0c\u4e0b\u6b21\u542f\u52a8\u65f6\u5148\u5c1d\u8bd5\u590d\u7528'),
            cfg.keepSessionOnExit,
            self.sessionGroup
        )
        self.clearSessionCard = PushSettingCard(
            self.tr('\u6e05\u7a7a'),
            FIF.CLEAR_SELECTION,
            self.tr('\u6e05\u7a7a\u6240\u6709\u767b\u5f55\u51ed\u8bc1'),
            self.tr('\u5220\u9664\u5df2\u4fdd\u5b58\u7684\u767b\u5f55\u72b6\u6001\uff0c\u5e76\u8ba9\u5f53\u524d\u5df2\u767b\u5f55\u7684\u6821\u5185\u7cfb\u7edf\u91cd\u65b0\u8ba4\u8bc1'),
            self.sessionGroup
        )
        self.sessionKeepAliveEnableCard = CustomSwitchSettingCard(
            FIF.SYNC,
            self.tr('\u542f\u7528\u540e\u53f0\u4fdd\u6d3b'),
            self.tr('\u7a0b\u5e8f\u8fd0\u884c\u65f6\u5b9a\u671f\u8bbf\u95ee\u5df2\u767b\u5f55\u7cfb\u7edf\uff0c\u5c3d\u91cf\u7ef4\u6301\u540e\u53f0\u767b\u5f55\u72b6\u6001'),
            cfg.sessionKeepAliveEnabled,
            self.sessionGroup,
        )
        self.sessionKeepAliveCard = ComboBoxSettingCard(
            cfg.sessionKeepAliveInterval,
            FIF.SYNC,
            self.tr('\u540e\u53f0\u4fdd\u6d3b\u95f4\u9694'),
            self.tr('\u8bbe\u7f6e\u540e\u53f0\u4fdd\u6d3b\u8bf7\u6c42\u7684\u89e6\u53d1\u95f4\u9694'),
            texts=[self.tr('5 \u5206\u949f'), self.tr('10 \u5206\u949f'), self.tr('15 \u5206\u949f'), self.tr('30 \u5206\u949f')],
            parent=self.sessionGroup,
        )
        self.sessionGroup.addSettingCard(self.keepSessionCard)
        self.sessionGroup.addSettingCard(self.sessionKeepAliveEnableCard)
        self.sessionGroup.addSettingCard(self.sessionKeepAliveCard)
        self.sessionGroup.addSettingCard(self.clearSessionCard)

        #
        self.campusAccessGroup = SettingCardGroup(self.tr('\u6821\u56ed\u7f51\u8bbf\u95ee'), self.view)
        self.campusAccessPolicyCard = ComboBoxSettingCard(cfg.campusAccessPolicy, FIF.GLOBE,
                                                          self.tr('\u6821\u5185\u7cfb\u7edf\u8bbf\u95ee\u65b9\u5f0f'),
                                                          self.tr('\u81ea\u52a8\u5224\u65ad\u5f53\u524d\u7f51\u7edc\u73af\u5883\uff0c\u4e5f\u53ef\u56fa\u5b9a\u901a\u8fc7 WebVPN \u6216\u76f4\u63a5\u8fde\u63a5'),
                                                          texts=[self.tr('\u81ea\u52a8\u9009\u62e9'), self.tr('\u5f3a\u5236 WebVPN'),
                                                                 self.tr('\u5f3a\u5236\u76f4\u8fde')],
                                                          parent=self.campusAccessGroup)
        self.campusAccessGroup.addSettingCard(self.campusAccessPolicyCard)

        #
        self.attendanceGroup = SettingCardGroup(self.tr('\u8003\u52e4'), self.view)
        self.autoRetryCard = CustomSwitchSettingCard(FIF.ACCEPT, self.tr('\u81ea\u52a8\u91cd\u8bd5\u67e5\u8be2'),
                                                     self.tr('\u5728\u8003\u52e4\u7cfb\u7edf\u67e5\u8be2\u5931\u8d25\u65f6\u81ea\u52a8\u91cd\u8bd5'), cfg.autoRetryAttendance, self.attendanceGroup)
        self.attendanceGroup.addSettingCard(self.autoRetryCard)

        #
        self.scoreGroup = SettingCardGroup(self.tr('\u6210\u7ee9\u67e5\u8be2'), self.view)
        self.ignoreLateCard = CustomSwitchSettingCard(FIF.ERASE_TOOL, self.tr('\u5ffd\u7565\u7f13\u8003\u8bfe\u7a0b'), self.tr('\u67e5\u8be2\u6210\u7ee9\u65f6\u5ffd\u7565\u7f13\u8003\u8bfe\u7a0b'),
                                                      cfg.ignoreLateCourse, self.scoreGroup)
        self.useReportCard = CustomSwitchSettingCard(FIF.VIEW, self.tr('\u672a\u8bc4\u6559\u65f6\u67e5\u8be2\u6210\u7ee9'), self.tr('\u67e5\u8be2\u6210\u7ee9\u65f6\uff0c\u5c1d\u8bd5\u901a\u8fc7\u8bf7\u6c42\u6210\u7ee9\u5355\u7ed5\u8fc7\u8bc4\u6559\u9650\u5236\u3002'
                                                                                                 '\u53ef\u80fd\u5bfc\u81f4\u67e5\u8be2\u65f6\u95f4\u589e\u52a0'),
                                                    cfg.useScoreReport, self.scoreGroup)
        self.scoreGroup.addSettingCard(self.ignoreLateCard)
        self.scoreGroup.addSettingCard(self.useReportCard)

        #
        self.lmsGroup = SettingCardGroup(self.tr('\u601d\u6e90\u5b66\u5802'), self.view)
        self.lmsCacheCard = CustomSwitchSettingCard(
            FIF.SYNC,
            self.tr('\u542f\u7528\u7f13\u5b58'),
            self.tr('\u8fdb\u5165\u601d\u6e90\u5b66\u5802\u65f6\u4f18\u5148\u663e\u793a\u7f13\u5b58\uff0c\u5e76\u5728\u540e\u53f0\u5237\u65b0\u8bfe\u7a0b\u548c\u4f5c\u4e1a'),
            cfg.lmsCacheEnable,
            self.lmsGroup
        )
        self.lmsGroup.addSettingCard(self.lmsCacheCard)

        self.lmsConcurrencyCard = ComboBoxSettingCard(
            cfg.lmsBatchDownloadConcurrency,
            FIF.SPEED_HIGH,
            self.tr('\u6279\u91cf\u4e0b\u8f7d\u5e76\u53d1\u6570'),
            self.tr('\u540c\u65f6\u4e0b\u8f7d\u7684\u6587\u4ef6\u6570\u91cf\uff0c\u6570\u5b57\u8d8a\u5927\u4e0b\u8f7d\u8d8a\u5feb'),
            texts=[str(i) for i in range(1, 7)],
            parent=self.lmsGroup,
        )
        self.lmsGroup.addSettingCard(self.lmsConcurrencyCard)

        #
        self.venueGroup = SettingCardGroup(self.tr('\u4f53\u80b2\u573a\u9986'), self.view)
        self.venueCacheCard = CustomSwitchSettingCard(
            FIF.SYNC,
            self.tr('\u542f\u7528\u7f13\u5b58'),
            self.tr('\u4f18\u5148\u663e\u793a\u7f13\u5b58\u573a\u9986\u6570\u636e\uff0c\u5e76\u5728\u540e\u53f0\u5237\u65b0'),
            cfg.venueCacheEnable,
            self.venueGroup
        )
        self.venueGroup.addSettingCard(self.venueCacheCard)

        #
        self.noticeGroup = SettingCardGroup(self.tr('\u5b9a\u65f6\u67e5\u8be2'), self.view)
        self.noticeCard = NoticeSearchCard(self, self.view)
        self.scoreCard = ScoreSearchCard(self, self.view)
        self.noticeGroup.addSettingCard(self.noticeCard)
        self.noticeGroup.addSettingCard(self.scoreCard)

        #
        self.personalGroup = SettingCardGroup(self.tr('\u4e2a\u6027\u5316'), self.view)
        self.themeCard = ComboBoxSettingCard(cfg.themeMode, DeskIcon("dark", fallback=FIF.BRUSH), self.tr('\u5e94\u7528\u4e3b\u9898'),
                                             self.tr('\u8c03\u6574\u5e94\u7528\u7a0b\u5e8f\u7684\u5916\u89c2'),
                                             texts=[self.tr('\u6d45\u8272'), self.tr('\u6df1\u8272'), self.tr('\u8ddf\u968f\u7cfb\u7edf')],
                                             parent=self.personalGroup)
        self.themeColorCard = CustomColorSettingCard(
            cfg.themeColor,
            DeskIcon("palette", fallback=FIF.PALETTE),
            self.tr('\u4e3b\u9898\u989c\u8272'),
            self.tr('\u9009\u62e9\u5e94\u7528\u7684\u4e3b\u9898\u8272'),
            self.personalGroup,
            default_color=QColor("#ff1d5f4e")
        )
        self.personalGroup.addSettingCard(self.themeCard)
        self.personalGroup.addSettingCard(self.themeColorCard)

        #
        self.aboutGroup = SettingCardGroup(self.tr('\u5173\u4e8e'), self.view)
        self.githubCard = PushSettingCard(
            self.tr('\u6253\u5f00\u4ed3\u5e93'), FIF.GITHUB, self.tr('GitHub \u4ed3\u5e93'),
            self.tr('\u67e5\u770b\u6e90\u4ee3\u7801\u3001\u53d1\u884c\u7248\u672c\u548c\u9879\u76ee\u8bf4\u660e'), self.aboutGroup,
        )
        self.githubCard.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://github.com/yan-xiaoo/XJTUToolbox"))
        )

        self.minimizeToTrayCard = ComboBoxSettingCard(
            cfg.traySetting,
            FIF.MINIMIZE,
            self.tr('\u5173\u95ed\u7a0b\u5e8f\u65f6'),
            self.tr('\u70b9\u51fb\u5173\u95ed\u6309\u94ae\u65f6\u7684\u884c\u4e3a'),
            texts=[self.tr('\u8be2\u95ee'), self.tr('\u76f4\u63a5\u9000\u51fa'), self.tr('\u6700\u5c0f\u5316\u5230\u6258\u76d8')],
            parent=self.aboutGroup
        )
        self.autoStartCard = CustomSwitchSettingCard(
            FIF.POWER_BUTTON,
            self.tr('\u5f00\u673a\u81ea\u542f\u52a8'),
            self.tr('\u5728\u5f00\u673a\u65f6\u81ea\u52a8\u542f\u52a8 MyToolbox'),
            cfg.autoStart,
            self.aboutGroup
        )
        self.feedbackCard = PrimaryPushSettingCard(
            self.tr('\u63d0\u4f9b\u53cd\u9988'),
            FIF.FEEDBACK,
            self.tr('\u63d0\u4f9b\u53cd\u9988'),
            self.tr('\u67e5\u770b\u539f\u9879\u76ee\u53cd\u9988\u6e20\u9053'),
            self.aboutGroup
        )
        self.logCard = PushSettingCard(
            self.tr('\u67e5\u770b\u65e5\u5fd7'),
            FIF.FOLDER,
            self.tr('\u67e5\u770b\u65e5\u5fd7'),
            self.tr('\u6253\u5f00\u5e94\u7528\u7684\u65e5\u5fd7\u76ee\u5f55'),
            self.aboutGroup
        )
        self.visitorIdCard = CopyablePushSettingCard(
            self.tr('\u91cd\u7f6e ID'),
            FIF.CONNECT,
            self.tr('\u5ba2\u6237\u7aef\u767b\u5f55 ID'),
            str(cfg.loginId.value),
            self.aboutGroup
        )

        self.aboutGroup.addSettingCard(self.minimizeToTrayCard)
        self.aboutGroup.addSettingCard(self.feedbackCard)
        self.aboutGroup.addSettingCard(self.githubCard)
        self.aboutGroup.addSettingCard(self.logCard)
        self.aboutGroup.addSettingCard(self.autoStartCard)
        self.aboutGroup.addSettingCard(self.visitorIdCard)

        #
        self.expandLayout.addWidget(self.personalGroup)
        self.expandLayout.addWidget(self.accountGroup)
        self.expandLayout.addWidget(self.sessionGroup)
        self.expandLayout.addWidget(self.campusAccessGroup)
        self.expandLayout.addWidget(self.attendanceGroup)
        self.expandLayout.addWidget(self.scoreGroup)
        self.expandLayout.addWidget(self.lmsGroup)
        self.expandLayout.addWidget(self.venueGroup)
        self.expandLayout.addWidget(self.noticeGroup)
        self.expandLayout.addWidget(self.aboutGroup)

        self.expandLayout.setSpacing(28)
        self.expandLayout.setContentsMargins(36, 15, 36, 15)

        StyleSheet.SETTING_INTERFACE.apply(self)

        #
        self.themeCard.comboBox.currentIndexChanged.connect(lambda: setTheme(cfg.get(cfg.themeMode), lazy=True))
        self.themeColorCard.colorChanged.connect(lambda c: setThemeColor(c, lazy=True))
        self.campusAccessPolicyCard.comboBox.currentIndexChanged.connect(
            self._onCampusAccessPolicyChanged
        )
        cfg.traySetting.valueChanged.connect(self._onTraySettingChanged)
        accounts.currentAccountChanged.connect(self._onCurrentAccountChanged)
        self._campusAccessProbeFinished.connect(self._onCampusAccessProbeFinished)
        self.encryptCard.clicked.connect(self.onEncryptAccountClicked)
        self.decryptCard.clicked.connect(self._onCancelEncryptClicked)
        self.clearCard.clicked.connect(self._onClearAccountsClicked)
        self.keepSessionCard.checkedChanged.connect(self._onKeepSessionChanged)
        self.sessionKeepAliveEnableCard.checkedChanged.connect(self._onSessionKeepAliveChanged)
        self.clearSessionCard.clicked.connect(self._onClearSessionsClicked)
        self.feedbackCard.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://github.com/yan-xiaoo/XJTUToolbox/issues")))
        self.logCard.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("file:///" + LOG_DIRECTORY)))
        self.autoStartCard.checkedChanged.connect(self._onAutoStartClicked)
        self.showAvatarCard.checkedChanged.connect(self._showAvatarClicked)
        self.visitorIdCard.clicked.connect(self._onVisitorIdClicked)
        self.visitorIdCard.copied.connect(self._onVisitorIdCopiedClicked)

        if sys.platform == "darwin":
            #
            cfg.autoStart.value = False
            self.autoStartCard.setSwitchEnabled(False)
            self.autoStartCard.showHint(self.tr('\u8bf7\u524d\u5f80\u8bbe\u7f6e-\u901a\u7528-\u767b\u5f55\u9879\u4e0e\u6269\u5c55\uff0c\u5728\u767b\u5f55\u9879\u4e2d\u6dfb\u52a0\u672c\u7a0b\u5e8f\uff0c\u5b9e\u73b0\u5f00\u673a\u81ea\u542f\u52a8'))
        if not getattr(sys, "frozen", False):
            #
            self.autoStartCard.setVisible(False)
            self.aboutGroup.cardLayout.removeWidget(self.autoStartCard)
            self.aboutGroup.adjustSize()
        self._onSessionKeepAliveChanged(cfg.sessionKeepAliveEnabled.value)
        self._updateCampusAccessPolicyContent()
        QTimer.singleShot(1500, self._requestCampusAccessProbe)

    @pyqtSlot()
    def _onTraySettingChanged(self):
        if cfg.traySetting.value != TraySetting.MINIMIZE and cfg.noticeAutoSearch.value:
            cfg.noticeAutoSearch.value = False
            self.noticeCard.enableButton.setChecked(False)
            self.scoreCard.enableButton.setChecked(False)

    @pyqtSlot(bool)
    def _onAutoStartClicked(self, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if checked:
            add_to_startup()
        else:
            delete_from_startup()

    @pyqtSlot()
    def onEncryptAccountClicked(self):
        if len(accounts) == 0:
            if accounts.encrypted:
                w = DecryptDialog(self)
                if not w.exec():
                    InfoBar.error(self.tr('\u4fee\u6539\u5bc6\u7801\u5931\u8d25'), self.tr('\u5fc5\u987b\u5148\u89e3\u5bc6\u8d26\u6237\u624d\u80fd\u4fee\u6539\u5bc6\u7801'), duration=2000,
                                  parent=self)
                    return
            else:
                InfoBar.error(self.tr('\u52a0\u5bc6\u5931\u8d25'), self.tr('\u9700\u8981\u5b58\u5728\u4e00\u4e2a\u8d26\u6237\u624d\u53ef\u4ee5\u52a0\u5bc6'), duration=2000, parent=self)
                return

        w = EncryptDialog(self)
        w.exec()

    @pyqtSlot(bool)
    def _onSaveKeyringChanged(self, checked: bool):
        if not checked and not accounts.encrypted:
            box = MessageBox(self.tr('\u5173\u95ed\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668'), self.tr('\u5173\u95ed\u540e\uff0c\u8d26\u6237\u5bc6\u7801\u5c06\u4ee5\u660e\u6587\u5b58\u50a8\u5728\u6570\u636e\u6587\u4ef6\u4e2d\uff0c\u53ef\u80fd\u4f1a\u589e\u52a0\u5bc6\u7801\u6cc4\u6f0f\u98ce\u9669\u3002\n\u662f\u5426\u786e\u8ba4\u5173\u95ed\uff1f'),
                             parent=self)
            box.yesButton.setText(self.tr('\u786e\u8ba4'))
            box.cancelButton.setText(self.tr('\u53d6\u6d88'))
            if box.exec():
                pass
            else:
                self.saveKeyringCard.setChecked(True)

        if cfg.useKeyring.value:
            if accounts.is_encrypted():
                with open(DEFAULT_ACCOUNT_PATH, "r") as f:
                    data = f.read()
                try:
                    keyring.set_password(KEYRING_SERVICE_NAME, "accounts", data)
                except keyring.errors.KeyringError:
                    InfoBar.error(self.tr(""), self.tr('\u9519\u8bef\uff1a\u65e0\u6cd5\u5c06\u8d26\u6237\u4fdd\u5b58\u5230\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668\u4e2d'), parent=self)
                    self.saveKeyringCard.setChecked(False)
            else:
                try:
                    accounts.save_to_keyring()
                except keyring.errors.KeyringError:
                    InfoBar.error(self.tr(""), self.tr('\u9519\u8bef\uff1a\u65e0\u6cd5\u5c06\u8d26\u6237\u4fdd\u5b58\u5230\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668\u4e2d'), parent=self)
                    self.saveKeyringCard.setChecked(False)
            try:
                os.remove(DEFAULT_ACCOUNT_PATH)
            except OSError:
                pass
        else:
            if accounts.is_encrypted():
                data = keyring.get_password(KEYRING_SERVICE_NAME, "accounts")
                if data:
                    with open(DEFAULT_ACCOUNT_PATH, "w") as f:
                        f.write(data)
            else:
                accounts.save_suitable()

            try:
                accounts.remove_from_keyring()
            except keyring.errors.KeyringError:
                pass

        if cfg.keepSessionOnExit.value:
            try:
                accounts.migrate_all_persisted_session_state()
            except keyring.errors.KeyringError:
                InfoBar.error(self.tr('\u8fc1\u79fb\u767b\u5f55\u72b6\u6001\u5931\u8d25'), self.tr('\u65e0\u6cd5\u8fc1\u79fb\u5df2\u4fdd\u5b58\u7684\u767b\u5f55\u72b6\u6001'), parent=self)
            else:
                if cfg.useKeyring.value:
                    InfoBar.info(self.tr('\u767b\u5f55\u72b6\u6001\u5b58\u50a8\u5df2\u5207\u6362'), self.tr('\u5df2\u4fdd\u5b58\u7684\u767b\u5f55\u72b6\u6001\u5c06\u5b58\u50a8\u5230\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668'), parent=self)
                else:
                    InfoBar.warning(self.tr('\u767b\u5f55\u72b6\u6001\u5b58\u50a8\u5df2\u5207\u6362'), self.tr('\u5df2\u4fdd\u5b58\u7684\u767b\u5f55\u72b6\u6001\u5c06\u4ee5\u660e\u6587\u6587\u4ef6\u4fdd\u5b58'), parent=self)

    @pyqtSlot(bool)
    def _onKeepSessionChanged(self, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if checked:
            if not cfg.useKeyring.value:
                InfoBar.warning(
                    self.tr('\u5df2\u542f\u7528\u767b\u5f55\u72b6\u6001\u4fdd\u7559'),
                    self.tr('\u5f53\u524d\u672a\u4f7f\u7528\u7cfb\u7edf\u5bc6\u7801\u7ba1\u7406\u5668\uff0c\u767b\u5f55\u72b6\u6001\u4f1a\u4ee5\u660e\u6587\u6587\u4ef6\u4fdd\u5b58'),
                    parent=self,
                )
            return

        accounts.clear_all_persisted_session_state()
        InfoBar.success(self.tr('\u5df2\u6e05\u7a7a\u4fdd\u5b58\u7684\u767b\u5f55\u72b6\u6001'), self.tr('\u5f53\u524d\u6b63\u5728\u4f7f\u7528\u7684\u767b\u5f55\u72b6\u6001\u4e0d\u4f1a\u53d7\u5230\u5f71\u54cd'), parent=self)

    @pyqtSlot(bool)
    def _onSessionKeepAliveChanged(self, checked: bool):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.sessionKeepAliveCard.setEnabled(checked)
        if hasattr(self.sessionKeepAliveCard, "comboBox"):
            self.sessionKeepAliveCard.comboBox.setEnabled(checked)

    @pyqtSlot()
    def _onCurrentAccountChanged(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._requestCampusAccessProbe()

    def _setCampusAccessPolicyContent(self, content: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.campusAccessPolicyCard.setContent(content)

    def _campusAccessPolicyContent(self) -> str:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        policy = cfg.campusAccessPolicy.value
        if policy == cfg.NetworkAccessPolicy.DIRECT:
            return self.tr('\u5df2\u5f3a\u5236\u76f4\u8fde\uff1a\u6821\u5185\u7cfb\u7edf\u5c06\u4f18\u5148\u76f4\u8fde\u3002')
        if policy == cfg.NetworkAccessPolicy.WEBVPN:
            return self.tr('\u5df2\u5f3a\u5236 WebVPN\uff1a\u6821\u5185\u7cfb\u7edf\u5c06\u901a\u8fc7 WebVPN \u8fde\u63a5\u3002')

        current_account = accounts.current
        if current_account is None:
            return self.tr('\u81ea\u52a8\u68c0\u6d4b\uff1a\u6682\u65e0\u5f53\u524d\u8d26\u53f7\uff0c\u767b\u5f55\u540e\u68c0\u6d4b\u7f51\u7edc\u73af\u5883\u3002')

        cached_result = current_account.session_manager.get_cached_access_probe_result()
        if cached_result is None:
            return self.tr('\u81ea\u52a8\u68c0\u6d4b\uff1a\u6b63\u5728\u68c0\u6d4b\u5f53\u524d\u7f51\u7edc\u73af\u5883...')
        if cached_result == AccessMode.NORMAL:
            return self.tr('\u81ea\u52a8\u68c0\u6d4b\uff1a\u5f53\u524d\u4e3a\u6821\u5185\u7f51\u7edc\uff0c\u6821\u5185\u7cfb\u7edf\u5c06\u4f18\u5148\u76f4\u8fde\u3002')
        return self.tr('\u81ea\u52a8\u68c0\u6d4b\uff1a\u5f53\u524d\u4e3a\u6821\u5916\u7f51\u7edc\uff0c\u8003\u52e4\u5c06\u901a\u8fc7 WebVPN \u8fde\u63a5\u3002')

    def _updateCampusAccessPolicyContent(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._setCampusAccessPolicyContent(self._campusAccessPolicyContent())

    def _requestCampusAccessProbe(self) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._updateCampusAccessPolicyContent()
        if cfg.campusAccessPolicy.value != cfg.NetworkAccessPolicy.AUTO:
            return

        current_account = accounts.current
        if current_account is None:
            return

        if self._campusAccessProbeRunning:
            self._campusAccessProbePending = True
            return

        self._campusAccessProbeRunning = True
        self._campusAccessProbePending = False
        account_uuid = current_account.uuid
        session_manager = current_account.session_manager

        def worker(manager: SessionManager, target_account_uuid: str) -> None:
            "Legacy implementation reference. See SOURCE_GUIDE.md."
            try:
                manager.refresh_access_probe_result()
            finally:
                self._campusAccessProbeFinished.emit(target_account_uuid)

        thread = threading.Thread(target=worker, args=(session_manager, account_uuid), daemon=True)
        thread.start()

    @pyqtSlot(str)
    def _onCampusAccessProbeFinished(self, account_uuid: str) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self._campusAccessProbeRunning = False
        self._updateCampusAccessPolicyContent()

        if self._campusAccessProbePending:
            self._campusAccessProbePending = False
            self._requestCampusAccessProbe()

    @pyqtSlot(int)
    def _onCampusAccessPolicyChanged(self, index: int) -> None:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        policy = cfg.NetworkAccessPolicy(index)
        cfg.set(cfg.campusAccessPolicy, policy)
        preferred_access_mode = None
        if policy == cfg.NetworkAccessPolicy.DIRECT:
            preferred_access_mode = AccessMode.NORMAL
        elif policy == cfg.NetworkAccessPolicy.WEBVPN:
            preferred_access_mode = AccessMode.WEBVPN
        for account in accounts:
            account.session_manager.handle_access_policy_changed(preferred=preferred_access_mode)
        self._requestCampusAccessProbe()

    @pyqtSlot()
    def _onClearSessionsClicked(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        box = MessageBox(
            self.tr('\u6e05\u7a7a\u6240\u6709\u767b\u5f55\u51ed\u8bc1'),
            self.tr('\u8fd9\u4f1a\u5220\u9664\u5df2\u4fdd\u5b58\u7684\u767b\u5f55\u72b6\u6001\uff0c\u5e76\u8ba9\u5f53\u524d\u5df2\u767b\u5f55\u7684\u6821\u5185\u7cfb\u7edf\u91cd\u65b0\u8ba4\u8bc1\u3002\n\u6b63\u5728\u8fdb\u884c\u7684\u67e5\u8be2\u53ef\u80fd\u5931\u8d25\uff0c\u9700\u8981\u91cd\u65b0\u70b9\u51fb\u67e5\u8be2\u3002'),
            self,
        )
        box.yesButton.setText(self.tr('\u6e05\u7a7a'))
        box.cancelButton.setText(self.tr('\u53d6\u6d88'))
        if not box.exec():
            return

        accounts.clear_all_session_state(include_persisted=True)
        InfoBar.success(self.tr('\u6e05\u7a7a\u6210\u529f'), self.tr('\u6240\u6709\u767b\u5f55\u51ed\u8bc1\u5df2\u7ecf\u6e05\u7a7a'), parent=self)

    @pyqtSlot()
    def _onUpdateEncryptStatus(self):
        if accounts.encrypted:
            self.encryptCard.button.setText(self.tr('\u4fee\u6539\u5bc6\u7801'))
            self.decryptCard.button.setEnabled(True)
            self.decryptCard.button.setText(self.tr('\u4e0d\u518d\u52a0\u5bc6'))
        else:
            self.encryptCard.button.setText(self.tr('\u52a0\u5bc6'))
            self.decryptCard.button.setEnabled(False)
            self.decryptCard.button.setText(self.tr('\u672a\u52a0\u5bc6'))

    @pyqtSlot()
    def _onCancelEncryptClicked(self):
        if accounts.encrypted and len(accounts) == 0:
            w = DecryptDialog(self)
            if not w.exec():
                InfoBar.error(self.tr('\u53d6\u6d88\u52a0\u5bc6\u5931\u8d25'), self.tr('\u5fc5\u987b\u5148\u89e3\u5bc6\u8d26\u6237\u624d\u80fd\u53d6\u6d88\u52a0\u5bc6'), duration=2000,
                              parent=self)
                return

        w = MessageBox(self.tr('\u662f\u5426\u786e\u8ba4\u4e0d\u518d\u52a0\u5bc6?'),
                       self.tr('\u53d6\u6d88\u52a0\u5bc6\u540e\uff0c\u4f60\u7684\u8d26\u6237\u4fe1\u606f\u5c06\u91cd\u65b0\u4f7f\u7528\u660e\u6587\u5b58\u50a8\uff0c\u5b58\u5728\u6cc4\u6f0f\u98ce\u9669'), self)
        w.yesButton.setText(self.tr('\u4e0d\u518d\u52a0\u5bc6'))
        w.cancelButton.setText(self.tr('\u53d6\u6d88'))
        if w.exec():
            accounts.setEncrypted(False, use_keyring=cfg.useKeyring.value)

    @pyqtSlot()
    def _onClearAccountsClicked(self):
        if accounts.encrypted:
            msg = self.tr('\u6e05\u9664\u540e\uff0c\u6240\u6709\u8d26\u6237\u4fe1\u606f\u5c06\u88ab\u5220\u9664\uff0c\u4e14\u4e0d\u53ef\u6062\u590d\u3002\n\u8d26\u6237\u52a0\u5bc6\u5c06\u540c\u65f6\u88ab\u89e3\u9664')
        else:
            msg = self.tr('\u6e05\u9664\u540e\uff0c\u6240\u6709\u8d26\u6237\u4fe1\u606f\u5c06\u88ab\u5220\u9664\uff0c\u4e14\u4e0d\u53ef\u6062\u590d')
        w = ConfirmBox(self.tr('\u6e05\u9664\u6240\u6709\u8d26\u6237'), msg, self.tr('\u6e05\u9664'), self.tr('\u8bf7\u8f93\u5165\u201c\u6e05\u9664\u201d\u4ee5\u786e\u8ba4'), self)
        w.yesButton.setText(self.tr('\u6e05\u9664'))
        if w.exec():
            accounts.clear()
            InfoBar.success(title='', content='\u6e05\u9664\u8d26\u6237\u6210\u529f', parent=self)

    @pyqtSlot()
    def _showAvatarClicked(self):
        self.main_window.on_avatar_update()

    @pyqtSlot()
    def _onVisitorIdClicked(self):
        w = ResetVisitorIdDialog(self)
        if w.exec():
            self.visitorIdCard.setContent(w.visitorId)
            cfg.loginId.value = w.visitorId
            InfoBar.success(self.tr('\u91cd\u7f6e ID \u6210\u529f'), self.tr('\u65b0\u7684\u5ba2\u6237\u7aef\u767b\u5f55 ID \u5df2\u7ecf\u8bbe\u7f6e'), parent=self)

    @pyqtSlot()
    def _onVisitorIdCopiedClicked(self):
        QApplication.clipboard().setText(cfg.loginId.value)
