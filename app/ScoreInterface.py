import datetime
import json
import hashlib
import os
import subprocess
import threading
import time
from typing import List

from PyQt5.QtCore import pyqtSlot, Qt, pyqtSignal
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QFrame, QHBoxLayout, QHeaderView, QTableWidgetItem
from qfluentwidgets import ScrollArea, TitleLabel, StrongBodyLabel, PrimaryPushButton, TableWidget, ToolTipFilter, \
     InfoBar, InfoBarPosition, TransparentPushButton, CaptionLabel, MessageBox

from app.components.MultiSelectionComboBox import MultiSelectionComboBox
from app.sub_interfaces.ScoreDetailDialog import ScoreDetailDialog, EmptyScoreDetailDialog
from app.threads.GraduateScoreThread import GraduateScoreThread
from app.threads.ProcessWidget import ProcessWidget
from app.threads.ScoreThread import ScoreThread
from app.utils import StyleSheet, cfg, AccountDataManager, accounts, logger, DATA_DIRECTORY
from app.utils.notification import notify
from score_statistics import calculate_score_statistics


class ScoreInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    _hook_error_message = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.view = QWidget(self)
        self.setObjectName("ScoreInterface")

        self.view.setObjectName("view")

        self.vBoxLayout = QVBoxLayout(self.view)

        self.titleLabel = TitleLabel(self.tr('\u6210\u7ee9\u67e5\u8be2'), self.view)
        self.titleLabel.setContentsMargins(10, 15, 0, 0)
        self.titleLabel.setObjectName("titleLabel")
        self.vBoxLayout.addWidget(self.titleLabel)

        self.minorLabel = StrongBodyLabel(self.tr('\u67e5\u8be2\u5404\u4e2a\u5b66\u671f\u7684\u6210\u7ee9\uff0c\u5e76\u8ba1\u7b97\u5747\u5206'), self.view)
        self.minorLabel.setContentsMargins(15, 5, 0, 0)
        self.vBoxLayout.addWidget(self.minorLabel)
        self.vBoxLayout.addSpacing(10)

        self.viewFrame = QFrame(self.view)
        self.viewLayout = QVBoxLayout(self.viewFrame)
        self.vBoxLayout.addWidget(self.viewFrame, stretch=1)

        self.commandFrame = QFrame(self.view)
        self.commandLayout = QHBoxLayout(self.commandFrame)

        self.termBox = MultiSelectionComboBox(all_select_option=True, parent=self.view)

        self.scoreButton = PrimaryPushButton(self.tr('\u67e5\u8be2'), self.view)
        self.scoreButton.setFixedHeight(40)
        self.commandLayout.addWidget(self.termBox, stretch=2)
        self.commandLayout.addWidget(self.scoreButton, stretch=1)

        self.scoreThread = ScoreThread()
        self.processWidget = ProcessWidget(self.scoreThread, self.view, stoppable=True, hide_on_end=True)
        self.processWidget.setVisible(False)
        self.scoreThread.error.connect(self.onThreadError)
        self.scoreThread.scores.connect(self.onReceiveScore)
        self.scoreThread.finished.connect(self.unlock)

        self.graduateScoreThread = GraduateScoreThread()
        self.graduateProcessWidget = ProcessWidget(self.graduateScoreThread, self.view, stoppable=True, hide_on_end=True)
        self.graduateProcessWidget.setVisible(False)
        self.graduateScoreThread.error.connect(self.onThreadError)
        self.graduateScoreThread.scores.connect(self.onReceiveScore)
        self.graduateScoreThread.finished.connect(self.unlock)

        self._onlyNotice = None
        self.scores = None

        self._force_push = False
        self._last_score = None
        self._background_search_running = False

        self.statisticTable = TableWidget(self.view)
        self.statisticTable.setRowCount(1)
        self.statisticTable.setColumnCount(3)
        self.statisticTable.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.statisticTable.setHorizontalHeaderLabels([self.tr('\u603b\u5b66\u5206'), self.tr('\u5e73\u5747\u7ee9\u70b9'), self.tr('\u5e73\u5747\u5206')])
        self.statisticTable.verticalHeader().setVisible(False)
        self.statisticTable.setSelectionMode(TableWidget.SelectionMode.NoSelection)
        self.statisticTable.setEditTriggers(TableWidget.NoEditTriggers)
        self.statisticTable.setMaximumHeight(75)

        self.scoreTable = TableWidget(self.view)
        #
        self.scoreTable.setToolTip(self.tr('\u5355\u51fb\u9009\u62e9\u8bfe\u7a0b\u4ee5\u67e5\u770b\u90e8\u5206\u8bfe\u7a0b\u7684\u7edf\u8ba1\u4fe1\u606f'))
        self.scoreTable.setToolTipDuration(2500)
        self.scoreTable.setRowCount(7)
        self.scoreTable.setColumnCount(5)
        self.scoreTable.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.scoreTable.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.scoreTable.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.scoreTable.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        self.scoreTable.verticalHeader().setVisible(False)
        self.scoreTable.setEditTriggers(TableWidget.NoEditTriggers)
        self.scoreTable.setSelectionMode(TableWidget.SelectionMode.MultiSelection)
        self.scoreTable.setSelectionBehavior(TableWidget.SelectionBehavior.SelectRows)

        self.scoreTable.itemSelectionChanged.connect(self.onSelectScore)

        self.hintText = CaptionLabel(self.tr('\u5355\u51fb\u9009\u4e2d\u51e0\u884c\u8bfe\u7a0b\uff0c\u5373\u53ef\u67e5\u770b\u9009\u4e2d\u8bfe\u7a0b\u7684\u5747\u5206\u4fe1\u606f'), self.view)
        self.hintText.setToolTip(self.tr('\u5355\u51fb\u8fd9\u6761\u63d0\u793a\u53ef\u4ee5\u5173\u95ed\u5b83'))
        self.hintText.installEventFilter(ToolTipFilter(self.hintText))
        self.hintText.mouseReleaseEvent = lambda e: self.hintText.setVisible(False)

        self.scoreButton.clicked.connect(self.onScoreButtonClicked)

        self.viewLayout.addWidget(self.commandFrame)
        self.viewLayout.addWidget(self.processWidget)
        self.viewLayout.addWidget(self.graduateProcessWidget)
        self.viewLayout.addWidget(self.statisticTable)
        self.viewLayout.addWidget(self.scoreTable, stretch=1)
        self.viewLayout.addSpacing(5)
        self.viewLayout.addWidget(self.hintText, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._hook_error_message.connect(self._maybe_show_error_message)

        StyleSheet.SCORE_INTERFACE.apply(self)
        self.setWidget(self.view)
        self.setWidgetResizable(True)

        accounts.currentAccountChanged.connect(self.onCurrentAccountChanged)

        self.adjust_table_by_account()
        self.load()

    def lock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.scoreButton.setEnabled(False)
        self.termBox.setEnabled(False)

    def unlock(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        self.scoreButton.setEnabled(True)
        self.termBox.setEnabled(True)

    def save(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.scores is not None:
            cache = AccountDataManager(accounts.current)
            cache.write_json("score.json", {
                "scores": self.scores,
                "terms": [one.text for one in self.termBox.selectedItems()]
            }, allow_overwrite=True)

    def load(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if accounts.current is not None:
            cache = AccountDataManager(accounts.current)
            try:
                data = cache.read_json("score.json")
                self.scores = data["scores"]
                terms = data["terms"]
                self.termBox.removeSelectIndexes(list(self.termBox.selected))
                for term in terms:
                    self.termBox.addSelectIndex(self.termBox.findText(term))
                self.onReceiveScore(self.scores, accounts.current.type == accounts.current.POSTGRADUATE, False)
            except (OSError, json.JSONDecodeError, KeyError):
                pass

    def adjust_table_by_account(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if accounts.current is None or accounts.current.type == accounts.current.UNDERGRADUATE:
            self.scoreTable.setHorizontalHeaderLabels([self.tr('\u8bfe\u7a0b'), self.tr('\u5b66\u5206'), self.tr('\u7ee9\u70b9'), self.tr('\u6210\u7ee9'), self.tr('\u8be6\u60c5')])
            self.scoreTable.verticalHeader().setVisible(False)
            self.scoreTable.setColumnWidth(4, 75)

            self.termBox.clear()
            self.termBox.show_all_select_option = True
            items = []
            term_string = self.guess_term_string()
            for year in range(2016, int(term_string.split('-')[0])):
                for term in range(1, 4):
                    items.append(f"{year}-{year + 1}-{term}")
            for term in range(1, int(term_string.split('-')[2]) + 1):
                items.append(f"{term_string.split('-')[0]}-{term_string.split('-')[1]}-{term}")

            items.reverse()
            self.termBox.addItems(items)
        else:
            self.scoreTable.setHorizontalHeaderLabels([self.tr('\u8bfe\u7a0b'), self.tr('\u8bfe\u7a0b\u7c7b\u578b'), self.tr('\u5b66\u5206'), self.tr('\u7ee9\u70b9'), self.tr('\u6210\u7ee9')])

            self.termBox.clear()
            self.termBox.show_all_select_option = False
            self.termBox.addItems(['\u5168\u90e8\u5b66\u671f'])

        if not self.termBox.selected:
            #
            index = self.termBox.findText(self.guess_last_term_string())
            if index == -1:
                self.termBox.addSelectIndex(0)
            else:
                self.termBox.addSelectIndex(index)

    @staticmethod
    def guess_term_string():
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        now = datetime.datetime.now()
        year = now.year
        month = now.month
        if month < 2:
            return f"{year-1}-{year}-1"
        elif month < 7:
            return f"{year-1}-{year}-2"
        elif month < 9:
            return f"{year-1}-{year}-3"
        else:
            return f"{year}-{year+1}-1"

    @staticmethod
    def guess_last_term_string():
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        now = datetime.datetime.now()
        year = now.year
        month = now.month
        if month < 6:
            return f"{year-1}-{year}-1"
        elif month < 11:
            return f"{year-1}-{year}-2"
        else:
            return f"{year}-{year+1}-1"

    @pyqtSlot(str, str)
    def onThreadError(self, title, msg):
        self.error(title, msg, duration=3000, position=InfoBarPosition.TOP_RIGHT, parent=self)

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
            self._onlyNotice = InfoBar.success(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent, isClosable=True)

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
            self._onlyNotice = InfoBar.error(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent, isClosable=True)

    def warning(self, title, msg, duration=2000, position=InfoBarPosition.TOP_RIGHT, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self._onlyNotice is not None:
            try:
                self._onlyNotice.close()
            except RuntimeError:
                # RuntimeError: wrapped C/C++ object of type InfoBar has been deleted
                #
                self._onlyNotice = None
        if self.window().isActiveWindow():
            self._onlyNotice = InfoBar.warning(title, msg, duration=duration, position=position, parent=parent)
        else:
            self._onlyNotice = InfoBar.warning(title, msg, duration=-1, position=InfoBarPosition.TOP_RIGHT, parent=parent,
                                               isClosable=True)

    @pyqtSlot()
    def onScoreButtonClicked(self):
        if self.termBox.allSelected():
            #
            #
            term_number = None
        else:
            term_number = [one.text for one in self.termBox.selectedItems()]
            if not term_number:
                self.warning("", self.tr('\u8bf7\u9009\u62e9\u81f3\u5c11\u4e00\u4e2a\u5b66\u671f'), parent=self)
                return

        self.lock()
        if accounts.current is None:
            self.error(self.tr('\u672a\u767b\u5f55'), self.tr('\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237'), parent=self)
            self.unlock()
            return
        #
        elif accounts.current.type == accounts.current.UNDERGRADUATE:
            self.scoreThread.term_number = term_number
            self.scoreThread.allow_qrcode_login = True
            self.scoreThread.start()
            self.processWidget.setVisible(True)
        else:
            self.graduateScoreThread.allow_qrcode_login = True
            self.graduateScoreThread.start()
            self.graduateProcessWidget.setVisible(True)

    @pyqtSlot()
    def onTimerSearch(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        last_time = cfg.lastScoreSearchTime.value
        now = datetime.datetime.now()
        scheduled_time = datetime.datetime.combine(now.date(), cfg.scoreSearchTime.value)
        if now >= scheduled_time > last_time:
            #
            self.startBackgroundSearch()
            #
            cfg.lastScoreSearchTime.value = now

    def startBackgroundSearch(self, force_push=False):
        if self._background_search_running:
            #
            return

        self._force_push = force_push
        self._last_score = self.scores
        self._background_search_running = True

        if accounts.current:
            if accounts.current.type == accounts.current.UNDERGRADUATE:
                #
                self.scoreThread.term_number = []
                self.scoreThread.allow_qrcode_login = False
                self.scoreThread.scores.connect(self.onReceiveScheduledScore)
                self.scoreThread.start()
            else:
                self.graduateScoreThread.allow_qrcode_login = False
                self.graduateScoreThread.scores.connect(self.onReceiveScheduledScore)
                self.graduateScoreThread.start()
        else:
            logger.warning('\u5b9a\u65f6\u67e5\u8be2\u6210\u7ee9\u5931\u8d25\uff1a\u5f53\u524d\u672a\u767b\u5f55\u4efb\u4f55\u8d26\u6237')
            if self.window().isVisible() and self.window().isActiveWindow():
                w = MessageBox(self.tr('\u67e5\u8be2\u6210\u7ee9\u5931\u8d25'), self.tr('\u5f53\u524d\u672a\u767b\u5f55\u4efb\u4f55\u8d26\u6237\uff0c\u65e0\u6cd5\u81ea\u52a8\u67e5\u8be2\u6210\u7ee9\u3002\n\u8bf7\u5148\u6dfb\u52a0\u4e00\u4e2a\u8d26\u6237\u3002'), parent=self.window())
                w.yesButton.hide()
                w.cancelButton.setText(self.tr('\u597d\u7684'))
                w.exec()
            self._background_search_running = False

    def _load_score_hook_state(self) -> dict:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if accounts.current is None:
            return {}
        cache = AccountDataManager(accounts.current)
        try:
            return cache.read_json("score_hook_state.json")
        except (OSError, json.JSONDecodeError):
            return {}

    def _save_score_hook_state(self, state: dict):
        if accounts.current is None:
            return
        cache = AccountDataManager(accounts.current)
        try:
            cache.write_json("score_hook_state.json", state, allow_overwrite=True)
        except OSError:
            pass

    @staticmethod
    def _now_iso() -> str:
        return datetime.datetime.now().astimezone().isoformat()

    @staticmethod
    def _fingerprint(event: str, nickname: str, new_names: list[str]) -> str:
        payload = {
            "event": event,
            "nickname": nickname or "",
            "new_names": sorted(new_names or [])
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _should_run_hook(self, event: str, nickname: str, new_names: list[str]) -> tuple[bool, dict]:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        state = self._load_score_hook_state()
        now_ts = time.time()

        if event == "score.force":
            last_ts = float(state.get("last_force_ts", 0) or 0)
            cooldown = int(cfg.scoreHookCooldownForceSec.value or 0)
            if cooldown > 0 and now_ts - last_ts < cooldown:
                return False, state
            state["last_force_ts"] = now_ts
            return True, state

        if event == "score.new":
            fp = self._fingerprint(event, nickname, new_names)
            last_fp = state.get("last_new_fp")
            last_ts = float(state.get("last_new_ts", 0) or 0)
            cooldown = int(cfg.scoreHookCooldownNewSec.value or 0)
            if last_fp == fp and cooldown > 0 and now_ts - last_ts < cooldown:
                return False, state
            state["last_new_fp"] = fp
            state["last_new_ts"] = now_ts
            return True, state

        return False, state

    def _write_hook_payload(self, payload: dict, fingerprint: str | None = None) -> str:
        hooks_dir = os.path.join(DATA_DIRECTORY, "hooks", "score")
        os.makedirs(hooks_dir, exist_ok=True)

        ts = int(time.time())
        suffix = (fingerprint or "")[:8]
        filename = f"score_hook_{ts}_{suffix}.json" if suffix else f"score_hook_{ts}.json"
        path = os.path.join(hooks_dir, filename)

        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return path

    @staticmethod
    def _render_arg(template: str, variables: dict) -> str:
        if not isinstance(template, str):
            template = str(template)
        for k, v in variables.items():
            template = template.replace(f"${{{k}}}", str(v))
        return template

    def _run_hook_async(self, argv: list[str], payload_path: str):
        def worker():
            timeout = int(cfg.scoreHookTimeoutSec.value or 300)
            try:
                completed = subprocess.run(
                    argv,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    shell=False
                )
                if completed.stdout:
                    logger.info(f"scoreHook stdout: {completed.stdout.strip()}")
                if completed.stderr:
                    logger.warning(f"scoreHook stderr: {completed.stderr.strip()}")
                    self._hook_error_message.emit(completed.stderr.strip())
                if completed.returncode != 0:
                    logger.warning(f"scoreHook exited with code {completed.returncode}")
            except FileNotFoundError:
                logger.error("scoreHook failed: program not found")
                self._hook_error_message.emit(self.tr('\u627e\u4e0d\u5230\u6307\u5b9a\u7684\u5916\u90e8\u7a0b\u5e8f\uff0c\u8bf7\u68c0\u67e5\u914d\u7f6e\u7684\u7a0b\u5e8f\u8def\u5f84\u662f\u5426\u6b63\u786e\u3002'))
            except subprocess.TimeoutExpired:
                logger.warning(f"scoreHook timeout after {timeout}s")
                self._hook_error_message.emit(self.tr('\u5916\u90e8\u7a0b\u5e8f\u6267\u884c\u8d85\u65f6\uff0c\u8bf7\u68c0\u67e5\u7a0b\u5e8f\u662f\u5426\u80fd\u591f\u5728\u89c4\u5b9a\u65f6\u95f4\u5185\u5b8c\u6210\u3002'))
            except Exception as e:
                logger.exception(f"scoreHook failed: {e}")
                self._hook_error_message.emit(self.tr('\u6267\u884c\u5916\u90e8\u7a0b\u5e8f\u65f6\u53d1\u751f\u9519\u8bef\uff1a\n') + str(e))
            finally:
                if not cfg.scoreHookKeepPayloadFiles.value:
                    try:
                        os.remove(payload_path)
                    except OSError:
                        pass

        threading.Thread(target=worker, daemon=True).start()

    @pyqtSlot(str)
    def _maybe_show_error_message(self, message: str):
        if self.window().isVisible() and self.window().isActiveWindow():
            box = MessageBox(self.tr('\u5916\u90e8\u7a0b\u5e8f\u6267\u884c\u5931\u8d25'), message, self.window())
            box.yesButton.hide()
            box.cancelButton.setText(self.tr('\u597d\u7684'))
            box.exec()
        else:
            self.error(self.tr('\u6210\u7ee9\u94a9\u5b50\u6267\u884c\u5931\u8d25'), message)

    def _maybe_run_score_hook(self, *, event: str, score_list: list, new_names: list[str]):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not cfg.scoreHookEnable.value:
            return

        program = (cfg.scoreHookProgram.value or "").strip()
        if not program:
            logger.warning("scoreHook enabled but program is empty")
            return

        nickname = ""
        if accounts.current is not None:
            nickname = getattr(accounts.current, "nickname", "") or ""

        should_run, new_state = self._should_run_hook(event, nickname, new_names)
        if not should_run:
            return

        #
        self._save_score_hook_state(new_state)

        timestamp = self._now_iso()
        fp = None
        if event == "score.new":
            fp = self._fingerprint(event, nickname, new_names)

        new_scores = []
        if event == "score.new" and new_names:
            new_name_set = set(new_names)
            new_scores = [s for s in score_list if isinstance(s, dict) and s.get("courseName") in new_name_set]

        payload = {
            "event": event,
            "timestamp": timestamp,
            "account": {"nickname": nickname},
            "new_names": new_names or [],
            "new_scores": new_scores,
        }
        if cfg.scoreHookIncludeFullScores.value:
            payload["all_scores"] = score_list

        payload_path = self._write_hook_payload(payload, fingerprint=fp)

        variables = {
            "payload": payload_path,
            "event": event,
            "timestamp": timestamp,
            "nickname": nickname,
            "new_count": len(new_names or []),
        }

        args = cfg.scoreHookArgs.value or []
        argv = [program] + [self._render_arg(a, variables) for a in args]
        self._run_hook_async(argv, payload_path)

    @staticmethod
    def formatClassName(names: List[str]) -> str:
        if len(names) == 1:
            return f"{names[0]}"
        elif len(names) == 2:
            return f"{names[0]}\u3001{names[1]}"
        else:
            return f"{names[0]}\u3001{names[1]} \u7b49 {len(names)} \u95e8\u8bfe\u7a0b"

    @pyqtSlot(list, bool)
    def onReceiveScheduledScore(self, score_list, is_postgraduate=False):
        new_names = []
        last_class_names = [one["courseName"] for one in self._last_score] if self._last_score else []

        if self._last_score is None:
            new_names = [one["courseName"] for one in score_list]
        else:
            for one in score_list:
                if one["courseName"] not in last_class_names:
                    new_names.append(one["courseName"])

        try:
            if new_names:
                notify(self.tr('\u67e5\u8be2\u5230\u65b0\u7684\u8bfe\u7a0b\u6210\u7ee9'), f"{self.formatClassName(new_names)}\u7684\u6210\u7ee9\u5df2\u7ecf\u516c\u5e03")
            elif self._force_push:
                notify(self.tr('\u6ca1\u6709\u65b0\u7684\u6210\u7ee9\u516c\u5e03'), self.tr('\u60a8\u7684\u6210\u7ee9\u6ca1\u6709\u66f4\u65b0'))
        except NotImplementedError as e:
            if self.window().isVisible():
                box = MessageBox(self.tr('\u63a8\u9001\u901a\u77e5\u5931\u8d25'), self.tr('\u9519\u8bef\u4fe1\u606f\u5982\u4e0b\uff1a') + "\n" + str(e), self.window())
                box.yesButton.hide()
                box.cancelButton.setText(self.tr('\u597d\u7684'))
                box.exec()
            else:
                self.error(self.tr('\u65e0\u6cd5\u63a8\u9001\u901a\u77e5'), str(e))

        #
        if new_names:
            self._maybe_run_score_hook(event="score.new", score_list=score_list, new_names=new_names)
        elif self._force_push:
            self._maybe_run_score_hook(event="score.force", score_list=score_list, new_names=[])

        #
        if is_postgraduate:
            self.graduateScoreThread.scores.disconnect(self.onReceiveScheduledScore)
        else:
            self.scoreThread.scores.disconnect(self.onReceiveScheduledScore)

        self._force_push = False
        self._last_score = None
        self._background_search_running = False

    @pyqtSlot(list, bool)
    def onReceiveScore(self, scores: list, is_postgraduate=False, show_success_message=True):
        #
        if cfg.ignoreLateCourse.value and not is_postgraduate:
            scores = [score for score in scores if "passFlag" not in score or score["passFlag"] or score["specificReason"] != '\u7f13\u8003']

        self.scores = scores
        self.scoreTable.clearSelection()
        self.scoreTable.setRowCount(len(scores))
        if is_postgraduate:
            for i, score in enumerate(scores):
                self.scoreTable.setItem(i, 0, QTableWidgetItem(score["courseName"]))
                self.scoreTable.setItem(i, 1, QTableWidgetItem(str(score["type"])))
                self.scoreTable.setItem(i, 2, QTableWidgetItem(str(score["coursePoint"])))
                self.scoreTable.setItem(i, 3, QTableWidgetItem(str(score["gpa"])))
                self.scoreTable.setItem(i, 4, QTableWidgetItem(str(score["score"])))
        else:
            #
            #
            #
            for i, score in enumerate(scores):
                self.scoreTable.setItem(i, 0, QTableWidgetItem(score["courseName"]))
                self.scoreTable.setItem(i, 1, QTableWidgetItem(str(score["coursePoint"])))
                #
                if score["gpa"]:
                    self.scoreTable.setItem(i, 2, QTableWidgetItem(str(score["gpa"])))
                else:
                    self.scoreTable.setItem(i, 2, QTableWidgetItem(self.tr('\u65e0\u6cd5\u83b7\u5f97')))
                self.scoreTable.setItem(i, 3, QTableWidgetItem(str(score["score"])))
                self.scoreTable.setItem(i, 4, QTableWidgetItem(""))
                button = TransparentPushButton(self.tr('\u8be6\u60c5'), self.view)
                #
                if "itemList" not in score:
                    button.clicked.connect(lambda _: self.showEmptyDetailDialog())
                else:
                    button.clicked.connect(lambda _, s=score: self.showDetailDialog(s))
                self.scoreTable.setCellWidget(i, 4, button)
                self.scoreTable.item(i, 4).setFlags(Qt.ItemIsEditable)

        self.onSelectScore()
        self.save()
        if show_success_message:
            self.success("", self.tr('\u67e5\u8be2\u6210\u529f'), parent=self)

    def showDetailDialog(self, score):
        dialog = ScoreDetailDialog(score, parent=self)
        dialog.exec()

    def showEmptyDetailDialog(self):
        dialog = EmptyScoreDetailDialog(parent=self)
        dialog.exec()

    @pyqtSlot()
    def onCurrentAccountChanged(self):
        self.scoreTable.clearContents()
        self.scoreTable.setRowCount(7)
        self.statisticTable.clearContents()
        self.adjust_table_by_account()
        self.load()

    @pyqtSlot()
    def onSelectScore(self):
        if not self.scores:
            #
            self.statisticTable.setItem(0, 0, QTableWidgetItem(""))
            self.statisticTable.setItem(0, 1, QTableWidgetItem(""))
            self.statisticTable.setItem(0, 2, QTableWidgetItem(""))
            return

        selected_rows = [index.row() for index in self.scoreTable.selectionModel().selectedRows()]

        if not selected_rows:
            selected_rows = list(range(self.scoreTable.rowCount()))

        try:
            scores = [self.scores[index] for index in selected_rows]
        except IndexError:
            return

        statistics = calculate_score_statistics(scores)
        #
        if statistics is None:
            return
        self.statisticTable.setItem(0, 0, QTableWidgetItem(str(statistics.total_credit)))
        suffix = self.tr('\uff08\u4e0d\u7cbe\u786e\uff09') if statistics.incomplete_count else ""
        gpa = "" if statistics.weighted_gpa is None else str(round(statistics.weighted_gpa, 3)) + suffix
        average = "" if statistics.weighted_average is None else str(round(statistics.weighted_average, 3)) + suffix
        self.statisticTable.setItem(0, 1, QTableWidgetItem(gpa))
        self.statisticTable.setItem(0, 2, QTableWidgetItem(average))
