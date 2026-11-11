from PyQt5.QtCore import pyqtSlot, Qt, pyqtSignal
from PyQt5.QtWidgets import QWidget, QVBoxLayout
from qfluentwidgets import ScrollArea, MessageBoxBase, SubtitleLabel, ToolTipFilter, ComboBox, ToolTipPosition, \
    PlainTextEdit, CaptionLabel

from app.threads.ProcessWidget import ProcessThread
from app.utils import StyleSheet, accounts
from jwxt import QuestionnaireTemplate


class JudgeAllOptionInterface(ScrollArea):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    submitButtonClicked = pyqtSignal()

    def __init__(self, thread_: ProcessThread, parent=None):
        super().__init__(parent=parent)
        self.thread_ = thread_

        self.setObjectName("JudgeAllOptionInterface")

        self.view = QWidget(self)
        self.view.setObjectName("view")
        self.vBoxLayout = QVBoxLayout(self.view)

        self.title = SubtitleLabel('\u5168\u90e8\u8bc4\u6559', self)
        self.detailLabel = CaptionLabel('\u4e00\u952e\u8bc4\u6559\u6240\u6709\u672a\u8bc4\u6559\u8bfe\u7a0b', self)
        self.detailLabel.setTextColor("#606060", "#d2d2d2")

        #
        self.scoreBox = ComboBox(self.view)
        self.textArea = PlainTextEdit(self.view)

        #
        self.scoreBox.setToolTip(self.tr('\u9009\u62e9\u9884\u5148\u8bbe\u7f6e\u7684\u95ee\u5377\u5206\u6570'))
        self.scoreBox.setToolTipDuration(1000)
        self.scoreBox.installEventFilter(ToolTipFilter(self.scoreBox, showDelay=300, position=ToolTipPosition.TOP))

        #
        if accounts.current.type is not None and accounts.current.type == accounts.current.POSTGRADUATE:
            self.scoreBox.addItem(self.tr('\u4f18'), userData=3)
            self.scoreBox.addItem(self.tr('\u826f'), userData=2)
            self.scoreBox.addItem(self.tr('\u5408\u683c'), userData=1)
            self.scoreBox.addItem(self.tr('\u4e0d\u5408\u683c'), userData=0)

            self.textArea.setPlaceholderText(self.tr('\uff08\u53ef\u4ee5\u7559\u7a7a\uff09\u8bf7\u5199\u4e0b\u5bf9\u8bfe\u7a0b\u7684\u8bc4\u4ef7\u3002\n\u6240\u6709\u4e3b\u89c2\u9898\u76ee\u5747\u4f1a\u88ab\u8bbe\u7f6e\u4e3a\u6b64\u7b54\u6848\uff0c\u5982\u679c\u60f3\u66f4\u8be6\u7ec6\u7684\u586b\u5199\u95ee\u5377\uff0c\u8bf7\u9010\u5f20\u586b\u5199\u3002'))
        else:
            score_dict = {QuestionnaireTemplate.Score.HUNDRED: '100\u5206',
                          QuestionnaireTemplate.Score.EIGHTY: '80\u5206',
                          QuestionnaireTemplate.Score.SIXTY: '60\u5206',
                          QuestionnaireTemplate.Score.FORTY: '40\u5206'}
            for one in QuestionnaireTemplate.Score:
                self.scoreBox.addItem(self.tr(score_dict[one]), userData=one)

            self.textArea.setPlaceholderText(self.tr('\uff08\u53ef\u4ee5\u7559\u7a7a\uff09\u8bf7\u5199\u4e0b\u8001\u5e08\u6559\u5b66\u65b9\u9762\u7684\u4f18\u70b9\u6216\u6709\u5f85\u6539\u8fdb\u7684\u5730\u65b9\uff0c\u4ee5\u53ca\u5bf9\u6240\u4f7f\u7528\u6559\u6750\u7684\u610f\u89c1'))


        self.vBoxLayout.addWidget(self.title, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addWidget(self.detailLabel, alignment=Qt.AlignHCenter)
        self.vBoxLayout.addWidget(self.scoreBox)
        self.vBoxLayout.addWidget(self.textArea, stretch=1)

        self.textArea.setFocus()

        StyleSheet.JUDGE_OPTION_INTERFACE.apply(self)

        self.setWidget(self.view)
        self.setWidgetResizable(True)

    @pyqtSlot()
    def onSubmitButtonClicked(self):
        self.submitButtonClicked.emit()

    def getText(self):
        return self.textArea.toPlainText().strip() or '\u8be5\u8bfe\u7a0b\u6574\u4f53\u6559\u5b66\u60c5\u51b5\u826f\u597d\uff0c\u6682\u65e0\u8fdb\u4e00\u6b65\u5efa\u8bae\u3002'

    def getScore(self):
        return self.scoreBox.currentData()


class JudgeAllOptionMessageBox(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, thread_: ProcessThread, parent=None):
        super().__init__(parent)

        self.interface = JudgeAllOptionInterface(thread_, self)
        self.viewLayout.addWidget(self.interface, 1)

        self.yesButton.setText(self.tr('\u5f00\u59cb'))
        self.cancelButton.setText(self.tr('\u53d6\u6d88'))

        self.cancelButton.clicked.disconnect()
        self.cancelButton.clicked.connect(self.onCancelButtonClicked)
        self.yesButton.clicked.disconnect()
        self.yesButton.clicked.connect(self.onYesButtonClicked)

    def getText(self):
        return self.interface.getText()

    def getScore(self):
        return self.interface.getScore()

    @pyqtSlot()
    def onCancelButtonClicked(self):
        self.reject()

    @pyqtSlot()
    def onYesButtonClicked(self):
        self.interface.onSubmitButtonClicked()
        self.accept()
