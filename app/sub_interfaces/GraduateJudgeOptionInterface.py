from typing import List, Dict

from PyQt5.QtCore import Qt, pyqtSlot, QObject
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QSizePolicy
from qfluentwidgets import ScrollArea, SubtitleLabel, CaptionLabel, ComboBox, PlainTextEdit, PushButton, BodyLabel, \
    MessageBoxBase

from app.utils import accounts, AccountDataManager
from gste.judge import GraduateQuestionnaireData, GraduateQuestionItem, GraduateQuestionnaire


class _CollapsibleTextSection(QWidget):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, title: str, placeholder: str = "", *, expanded: bool = False, max_width: int | None = None, parent=None):
        super().__init__(parent)
        self._expanded = expanded

        self.vBox = QVBoxLayout(self)
        self.vBox.setContentsMargins(0, 0, 0, 0)
        self.vBox.setSpacing(6)

        #
        self.header = QWidget(self)
        self.headerLayout = QHBoxLayout(self.header)
        self.headerLayout.setContentsMargins(0, 0, 0, 0)
        self.headerLayout.setSpacing(8)

        self.titleLabel = BodyLabel(title, self)
        self.titleLabel.setMaximumWidth(max_width)
        #
        try:
            self.titleLabel.setWordWrap(True)
        except Exception:
            pass
        self.toggleBtn = PushButton(self._buttonText(), self)
        self.toggleBtn.setFixedWidth(76)
        self.toggleBtn.clicked.connect(self._onToggleClicked)

        self.headerLayout.addWidget(self.titleLabel)
        self.headerLayout.addStretch(1)
        self.headerLayout.addWidget(self.toggleBtn, alignment=Qt.AlignRight)

        #
        self.editor = PlainTextEdit(self)
        self.editor.setPlaceholderText(placeholder)
        self.editor.setVisible(self._expanded)

        #
        if isinstance(max_width, int) and max_width > 0:
            self.setMaximumWidth(max_width)
            self.editor.setMaximumWidth(max_width)

        self.vBox.addWidget(self.header)
        self.vBox.addWidget(self.editor)

    def _buttonText(self) -> str:
        return self.tr('\u6536\u8d77') if self._expanded else self.tr('\u5c55\u5f00')

    @pyqtSlot()
    def _onToggleClicked(self):
        self._expanded = not self._expanded
        self.editor.setVisible(self._expanded)
        self.toggleBtn.setText(self._buttonText())

    def setText(self, text: str):
        self.editor.setPlainText(text or "")

    def text(self) -> str:
        return self.editor.toPlainText()


class GraduateJudgeCacheManager(QObject):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    __instance = None

    def __new__(cls):
        if cls.__instance is None:
            cls.__instance = super().__new__(cls)
            cls.__instance.__init__()
            cls.__instance.caches = {}
            try:
                cls.__instance.load()
            except Exception:
                pass
            accounts.currentAccountChanged.connect(cls.__instance.onCurrentAccountChanged, Qt.UniqueConnection)

        return cls.__instance

    def add(self, uuid: str, score: int, comment_diction: Dict):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if not 0 <= score <= 3:
            raise ValueError("score \u5fc5\u987b\u4e3a '\u4f18', '\u826f', '\u5408\u683c', '\u4e0d\u5408\u683c' \u4e4b\u4e00")
        self.caches[uuid] = {
            "score": score,
            "comment": comment_diction
        }

    def delete(self, uuid: str):
        self.caches.pop(uuid)

    def get(self, uuid: str) -> Dict:
        data = self.caches.get(uuid)
        if not isinstance(data, dict):
            return {}
        data["score"] = data.get("score", 3)
        return data

    def clear(self):
        self.caches.clear()

    def save(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cache = AccountDataManager(accounts.current)
        cache.write_json("judge_cache.json", self.caches, True)

    def load(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cache = AccountDataManager(accounts.current)
        self.caches = cache.read_json("judge_cache.json")

    @pyqtSlot()
    def onCurrentAccountChanged(self):
        try:
            self.load()
        except Exception:
            pass


class GraduateJudgeOptionInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, questionnaire_title: str, qdata: GraduateQuestionnaireData, parent=None):
        super().__init__(parent=parent)
        self.qdata = qdata
        #
        self._maxSectionWidth = 850
        #
        self._cacheKey = str(questionnaire_title)

        #
        self.view = QWidget(self)
        self.view.setObjectName("GraduateJudgeOptionView")
        self.vBox = QVBoxLayout(self.view)
        self.vBox.setContentsMargins(16, 12, 16, 12)
        self.vBox.setSpacing(12)

        self.cache_manager = GraduateJudgeCacheManager()

        #
        self.title = SubtitleLabel(questionnaire_title, self)
        self.desc = CaptionLabel(self.tr('\u8bf7\u5148\u9009\u62e9\u603b\u4f53\u7b49\u7ea7\uff0c\u7136\u540e\u6839\u636e\u9700\u8981\u586b\u5199\u610f\u89c1\u5efa\u8bae\u3002'), self)
        self.desc.setTextColor("#606060", "#d2d2d2")

        #
        self.levelBox = ComboBox(self.view)
        self.texts = (self.tr('\u4f18\u79c0'), self.tr('\u826f\u597d'), self.tr('\u5408\u683c'), self.tr('\u4e0d\u5408\u683c'))
        for text in self.texts:
            self.levelBox.addItem(text)
        self.levelBox.setCurrentIndex(0)

        levelRow = QWidget(self.view)
        levelLayout = QHBoxLayout(levelRow)
        levelLayout.setContentsMargins(0, 0, 0, 0)
        levelLayout.setSpacing(8)

        levelLayout.addWidget(BodyLabel(self.tr('\u603b\u4f53\u7b49\u7ea7'), self))
        levelLayout.addStretch(1)
        levelLayout.addWidget(self.levelBox)
        #
        _policy = QSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        levelRow.setSizePolicy(_policy)
        levelRow.setMaximumWidth(self._maxSectionWidth)
        #

        #
        self.sections: List[_CollapsibleTextSection] = []
        self.sectionById: Dict[str, _CollapsibleTextSection] = {}

        text_questions = [q for q in (self.qdata.questions or []) if q.view == 'textarea']
        #
        if not text_questions:
            text_questions = [GraduateQuestionItem(id="__default__", name=self.tr('\u610f\u89c1\u4e0e\u5efa\u8bae'), view="textarea")]

        for i, q in enumerate(text_questions):
            expanded = (i == 0)
            placeholder = self.tr('\u53ef\u4ee5\u7559\u7a7a\uff1a{}').format(q.name)
            section = _CollapsibleTextSection(q.name, placeholder=placeholder, expanded=expanded, max_width=self._maxSectionWidth, parent=self.view)
            self.sections.append(section)
            self.sectionById[q.id] = section

        #
        self.vBox.addWidget(self.title, alignment=Qt.AlignHCenter)
        self.vBox.addWidget(self.desc, alignment=Qt.AlignHCenter)
        self.vBox.addWidget(levelRow, alignment=Qt.AlignHCenter)
        for sec in self.sections:
            self.vBox.addWidget(sec, 0, Qt.AlignHCenter)
        self.vBox.addStretch(1)

        self.setWidget(self.view)
        self.setWidgetResizable(True)

        #
        self.setObjectName("GraduateJudgeOptionInterface")
        self.view.setObjectName("view")
        self.setStyleSheet("""
        GraduateJudgeOptionInterface, #view{
            background-color: transparent;
        }
        QScrollArea {
            border: none;
            background-color: transparent;
        }
        """)

        self.load()

    def save(self):
        self.cache_manager.add(self._cacheKey, 3 - self.texts.index(self.currentLevelText()), self.textsByQuestionId())
        self.cache_manager.save()

    def load(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        data = self.cache_manager.get(self._cacheKey)
        if data:
            self.levelBox.setCurrentIndex(3 - data.get("score", 3))
            for qid, text in data.get("comment", {}).items():
                if qid in self.sectionById:
                    self.sectionById[qid].setText(text)

    #
    def currentLevelText(self) -> str:
        return self.levelBox.currentText()

    def currentLevel(self) -> int:
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        return 3 - self.levelBox.currentIndex()

    def textsByQuestionId(self) -> Dict[str, str]:
        return {qid: sec.text() for qid, sec in self.sectionById.items()}


class GraduateJudgeOptionMessageBox(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, title: str, data: GraduateQuestionnaireData, parent=None):
        super().__init__(parent)

        self.interface = GraduateJudgeOptionInterface(title, data, self)
        self.viewLayout.addWidget(self.interface, 1)

        self.yesButton.setText(self.tr('\u63d0\u4ea4'))
        self.cancelButton.setText(self.tr('\u4fdd\u5b58\u4f46\u4e0d\u63d0\u4ea4'))

        self.cancelButton.clicked.disconnect()
        self.cancelButton.clicked.connect(self.onSaveButtonClicked)
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self.onYesButtonClicked)

    @pyqtSlot()
    def onSaveButtonClicked(self):
        self.interface.save()
        self.reject()

    @pyqtSlot()
    def onYesButtonClicked(self):
        self.interface.save()
        self.accept()
