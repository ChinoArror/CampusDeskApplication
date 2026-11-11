from collections.abc import Callable

from PyQt5.QtCore import pyqtSlot, Qt, QObject
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
from qfluentwidgets import ScrollArea, MessageBoxBase, SubtitleLabel, ToolTipFilter, ComboBox, ToolTipPosition, \
    PlainTextEdit, FlyoutViewBase, BodyLabel, PrimaryPushButton, Flyout, CaptionLabel, PushButton

from app.threads.JudgeThread import JudgeChoice
from app.threads.ProcessWidget import ProcessThread
from app.utils import StyleSheet, accounts, AccountDataManager
from jwxt import QuestionnaireTemplate
from qms import QMSQuestionnaire


class _CustomFlyoutView(FlyoutViewBase):

    def __init__(self,on_confirm: Callable, on_cancel: Callable, parent=None):
        super().__init__(parent)
        #
        self._on_cancel = on_cancel
        self._on_confirm = on_confirm
        self.vBoxLayout = QVBoxLayout(self)
        self.buttonHBoxLayout = QHBoxLayout()
        self.label = BodyLabel(self.tr('\u6b64\u529f\u80fd\u4ec5\u5728\u95ee\u5377\u586b\u5199\u5931\u8d25\u65f6\u4f7f\u7528\uff0c\u8bf7\u4e0d\u8981\u968f\u610f\u66f4\u6539'), self)
        self.confirm_button = PrimaryPushButton(self.tr('\u4ecd\u7136\u66f4\u6539'), self)
        self.cancel_button = PushButton(self.tr('\u64a4\u9500'), self)

        self.confirm_button.clicked.connect(self.onConfirmButtonClicked)
        self.cancel_button.clicked.connect(self.onCancelButtonClicked)

        self.confirm_button.setFixedWidth(140)
        self.buttonHBoxLayout.addWidget(self.confirm_button)
        self.buttonHBoxLayout.addWidget(self.cancel_button)
        self.vBoxLayout.setSpacing(12)
        self.vBoxLayout.setContentsMargins(20, 16, 20, 16)
        self.vBoxLayout.addWidget(self.label)
        self.vBoxLayout.addLayout(self.buttonHBoxLayout)

    @pyqtSlot()
    def onConfirmButtonClicked(self):
        self._on_confirm()
        self.parent().close()

    @pyqtSlot()
    def onCancelButtonClicked(self):
        self._on_cancel()
        self.parent().close()


class JudgeCacheManager(QObject):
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

    def add(self, questionnaire: QMSQuestionnaire, score: QuestionnaireTemplate.Score, class_type: QuestionnaireTemplate.Type, comment: str):
        #
        uuid = questionnaire.JXBID + questionnaire.BPR
        self.caches[uuid] = {
            "score": score.value,
            "class_type": class_type.value,
            "comment": comment
        }

    def delete(self, questionnaire: QMSQuestionnaire):
        uuid = questionnaire.JXBID + questionnaire.BPR
        self.caches.pop(uuid)

    def get(self, questionnaire: QMSQuestionnaire):
        uuid = questionnaire.JXBID + questionnaire.BPR
        data = self.caches.get(uuid, None)
        if data is not None:
            data["score"] = QuestionnaireTemplate.Score(data["score"])
            data["class_type"] = QuestionnaireTemplate.Type(data["class_type"])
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


class JudgeOptionInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, questionnaire: QMSQuestionnaire, thread_: ProcessThread, finished: bool, parent=None):
        super().__init__(parent=parent)
        self.questionnaire = questionnaire
        self.thread_ = thread_
        self.finished_ = finished

        self.setObjectName("JudgeOptionInterface")

        self.view = QWidget(self)
        self.view.setObjectName("view")
        self.vBoxLayout = QVBoxLayout(self.view)

        self.title = SubtitleLabel(questionnaire.KCM + " " + questionnaire.BPJS, self)
        self.detailLabel = CaptionLabel(questionnaire.WJMC, self)
        self.detailLabel.setTextColor("#606060", "#d2d2d2")

        #
        self.optionHLayout = QHBoxLayout()
        self.scoreBox = ComboBox(self.view)
        self.classTypeBox = ComboBox(self.view)
        #
        self.last_class_index = None

        #
        self.classTypeBox.setToolTip(self.tr('\u9009\u62e9\u95ee\u5377\u7684\u7c7b\u578b'))
        self.scoreBox.setToolTip(self.tr('\u9009\u62e9\u9884\u5148\u8bbe\u7f6e\u7684\u95ee\u5377\u5206\u6570'))
        self.classTypeBox.setToolTipDuration(1000)
        self.scoreBox.setToolTipDuration(1000)
        self.scoreBox.installEventFilter(ToolTipFilter(self.scoreBox, showDelay=300, position=ToolTipPosition.TOP))
        self.classTypeBox.installEventFilter(
            ToolTipFilter(self.classTypeBox, showDelay=300, position=ToolTipPosition.TOP))

        #
        type_dict = {QuestionnaireTemplate.Type.THEORY: '\u7406\u8bba\u8bfe',
                     QuestionnaireTemplate.Type.IDEOLOGY: '\u601d\u653f\u8bfe',
                     QuestionnaireTemplate.Type.GENERAL: '\u901a\u8bc6\u8bfe',
                     QuestionnaireTemplate.Type.EXPERIMENT: '\u5b9e\u9a8c\u8bfe',
                     QuestionnaireTemplate.Type.PROJECT: '\u9879\u76ee\u8bbe\u8ba1\u8bfe',
                     QuestionnaireTemplate.Type.PHYSICAL: '\u4f53\u80b2\u8bfe'}
        for one in QuestionnaireTemplate.Type:
            self.classTypeBox.addItem(self.tr(type_dict[one]), userData=one)

        #
        score_dict = {QuestionnaireTemplate.Score.HUNDRED: '100\u5206',
                      QuestionnaireTemplate.Score.EIGHTY: '80\u5206',
                      QuestionnaireTemplate.Score.SIXTY: '60\u5206',
                      QuestionnaireTemplate.Score.FORTY: '40\u5206'}
        for one in QuestionnaireTemplate.Score:
            self.scoreBox.addItem(self.tr(score_dict[one]), userData=one)

        #
        for item in self.classTypeBox.items:
            if item.text in questionnaire.WJMC:
                self.classTypeBox.setCurrentIndex(self.classTypeBox.items.index(item))
                self.last_class_index = self.classTypeBox.currentIndex()
                break
        self.classTypeBox.setVisible(False)

        self.textArea = PlainTextEdit(self.view)
        if '\u7406\u8bba\u8bfe' in questionnaire.WJMC:
            self.textArea.setPlaceholderText(self.tr('\uff08\u53ef\u4ee5\u7559\u7a7a\uff09\u8bf7\u5199\u4e0b\u8001\u5e08\u6559\u5b66\u65b9\u9762\u7684\u4f18\u70b9\u6216\u6709\u5f85\u6539\u8fdb\u7684\u5730\u65b9\uff0c\u4ee5\u53ca\u5bf9\u6240\u4f7f\u7528\u6559\u6750\u7684\u610f\u89c1'))
        else:
            self.textArea.setPlaceholderText(self.tr('\uff08\u53ef\u4ee5\u7559\u7a7a\uff09\u8bf7\u5199\u4e0b\u8001\u5e08\u6559\u5b66\u65b9\u9762\u7684\u4f18\u70b9\u4ee5\u53ca\u6709\u5f85\u6539\u8fdb\u7684\u5730\u65b9'))

        self.optionHLayout.addWidget(self.scoreBox)
        self.optionHLayout.addWidget(self.classTypeBox)

        self.vBoxLayout.addWidget(self.title, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addWidget(self.detailLabel, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addLayout(self.optionHLayout)
        self.vBoxLayout.addWidget(self.textArea, stretch=1)

        #
        self.load()

        self.classTypeBox.currentTextChanged.connect(self.onModifyClassTypeClicked)
        self.textArea.setFocus()

        StyleSheet.JUDGE_OPTION_INTERFACE.apply(self)

        self.setWidget(self.view)
        self.setWidgetResizable(True)

    def save(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cache = JudgeCacheManager()
        cache.add(self.questionnaire, self.scoreBox.currentData(), self.classTypeBox.currentData(), self.textArea.toPlainText())
        cache.save()

    def load(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        cache = JudgeCacheManager()
        data = cache.get(self.questionnaire)
        if data is not None:
            self.scoreBox.setCurrentIndex(self.scoreBox.findData(data["score"]))
            self.classTypeBox.setCurrentIndex(self.classTypeBox.findData(data["class_type"]))
            self.textArea.setPlainText(data["comment"])

    @pyqtSlot()
    def cancelModifyClassType(self):
        self.classTypeBox.setCurrentIndex(self.last_class_index)

    @pyqtSlot()
    def confirmModifyClassType(self):
        self.last_class_index = self.classTypeBox.currentIndex()

    @pyqtSlot()
    def onModifyClassTypeClicked(self):
        #
        if self.classTypeBox.currentIndex() == self.last_class_index:
            return
        flyout = Flyout.make(
            target=self.classTypeBox,
            view=_CustomFlyoutView(on_confirm=self.confirmModifyClassType, on_cancel=self.cancelModifyClassType),
            parent=self
        )
        flyout.closed.connect(self.cancelModifyClassType)

    @pyqtSlot()
    def onSubmitButtonClicked(self):
        self.thread_.questionnaire = self.questionnaire
        subjective_answer = self.textArea.toPlainText().strip()
        if not subjective_answer:
            subjective_answer = self.tr('\u8be5\u8bfe\u7a0b\u6574\u4f53\u6559\u5b66\u60c5\u51b5\u826f\u597d\uff0c\u6682\u65e0\u8fdb\u4e00\u6b65\u5efa\u8bae\u3002')
        self.thread_.score = QuestionnaireTemplate.score_to_int(self.scoreBox.currentData())
        self.thread_.msgAll = subjective_answer
        if self.finished_:
            self.thread_.choice = JudgeChoice.EDIT
        else:
            self.thread_.choice = JudgeChoice.JUDGE
        self.thread_.start()


class JudgeOptionMessageBox(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, questionnaire: QMSQuestionnaire, thread_: ProcessThread, finished: bool, parent=None):
        super().__init__(parent)

        self.interface = JudgeOptionInterface(questionnaire, thread_, finished, self)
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
        self.interface.onSubmitButtonClicked()
        self.accept()
