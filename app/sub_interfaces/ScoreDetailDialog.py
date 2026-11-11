from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QTableWidgetItem, QHeaderView
from qfluentwidgets import MessageBoxBase, TableWidget, BodyLabel, SubtitleLabel
from typing import Dict


class ScoreDetailDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, score: Dict, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.buttonGroup.setVisible(False)
        self.setClosableOnMaskClicked(True)

        self.score = score

        self.titleLabel = SubtitleLabel(score["courseName"], self)

        self.header = BodyLabel(self.tr('\u8bfe\u7a0b\u6210\u7ee9'), self)
        self.scoreLabel = SubtitleLabel(str(round(score["score"], 3)), self)

        self.detailTable = TableWidget(self)
        self.detailTable.setColumnCount(3)
        self.detailTable.setHorizontalHeaderLabels([self.tr('\u9879\u76ee'), self.tr('\u767e\u5206\u6bd4'), self.tr('\u6210\u7ee9')])
        self.detailTable.setRowCount(len(score["itemList"]))
        self.detailTable.setEditTriggers(self.detailTable.NoEditTriggers)
        self.detailTable.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.detailTable.verticalHeader().setVisible(False)

        for i, item in enumerate(score["itemList"]):
            self.detailTable.setItem(i, 0, QTableWidgetItem(item["itemName"]))
            self.detailTable.setItem(i, 1, QTableWidgetItem(f"{int(item['itemPercent'] * 100)}%" if item['itemPercent'] != 0 else self.tr('\u672a\u77e5')))
            self.detailTable.setItem(i, 2, QTableWidgetItem(str(round(item["itemScore"], 3))))

        self.detailTable.resizeColumnsToContents()

        self.viewLayout.addWidget(self.titleLabel, 0, alignment=Qt.AlignHCenter)
        self.viewLayout.addStretch(1)
        self.viewLayout.addWidget(self.header, 0, alignment=Qt.AlignHCenter)
        self.viewLayout.addWidget(self.scoreLabel, 0, alignment=Qt.AlignHCenter)
        self.viewLayout.addStretch(1)
        self.viewLayout.addWidget(self.detailTable, 5, alignment=Qt.AlignHCenter)


class EmptyScoreDetailDialog(MessageBoxBase):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, parent=None):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        super().__init__(parent)

        self.buttonGroup.setVisible(False)
        self.setClosableOnMaskClicked(True)

        self.titleLabel = SubtitleLabel(self.tr('\u65e0\u6210\u7ee9\u8be6\u60c5'), self)

        self.messageLabel = BodyLabel(self.tr('\u8be5\u8bfe\u7a0b\u7684\u6210\u7ee9\u662f\u7ed5\u8fc7\u8bc4\u6559\uff0c\u76f4\u63a5\u4ece\u6210\u7ee9\u5355\u83b7\u5f97\u7684\uff0c\u56e0\u6b64\u6682\u65e0\u6210\u7ee9\u8be6\u60c5\u4fe1\u606f\u3002'), self)

        self.viewLayout.addWidget(self.titleLabel, 0, alignment=Qt.AlignHCenter)
        self.viewLayout.addStretch(1)
        self.viewLayout.addWidget(self.messageLabel, 0, alignment=Qt.AlignHCenter)
        self.viewLayout.addStretch(1)
