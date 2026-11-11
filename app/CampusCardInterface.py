from PyQt5.QtCore import QDate
from PyQt5.QtWidgets import QTableWidgetItem
from qfluentwidgets import BodyLabel, CalendarPicker, PrimaryPushButton

from card import CampusCard, CardProfile
from .components.CampusPage import CampusPage
from .utils import accounts


class CampusCardInterface(CampusPage):
    def __init__(self, parent=None):
        super().__init__("campusCardInterface", '\u6821\u56ed\u5361', '\u67e5\u8be2\u4f59\u989d\u4e0e\u6d88\u8d39\u6d41\u6c34', parent)
        self._auto_loaded = False

        self.summary = BodyLabel(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u67e5\u8be2\u6700\u8fd1\u6d41\u6c34\u3002'), self.view)
        self.summary.setWordWrap(True)
        self.vBoxLayout.addWidget(self.summary)

        self.fromPicker = CalendarPicker(self.view)
        self.toPicker = CalendarPicker(self.view)
        self.toPicker.setDate(QDate.currentDate())
        self.fromPicker.setDate(QDate.currentDate().addDays(-90))
        self.refreshButton = PrimaryPushButton(self.tr('\u67e5\u8be2'), self.view)
        self.refreshButton.setFixedWidth(96)
        self.refreshButton.clicked.connect(self.refresh)
        self.add_toolbar(
            self.labeled(self.tr('\u5f00\u59cb'), self.fromPicker, width=40),
            self.labeled(self.tr('\u7ed3\u675f'), self.toPicker, width=40),
            self.refreshButton,
        )

        self.table = self.make_table([
            self.tr('\u65f6\u95f4'), self.tr('\u5546\u6237'), self.tr('\u7c7b\u578b'), self.tr('\u91d1\u989d'), self.tr('\u4f59\u989d'),
        ])
        self.vBoxLayout.addWidget(self.table, 1)

    def on_account_changed(self):
        self._auto_loaded = False
        self.summary.setText(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u67e5\u8be2\u6700\u8fd1\u6d41\u6c34\u3002'))
        self.table.setRowCount(0)

    def showEvent(self, event):
        super().showEvent(event)
        if self._auto_loaded or accounts.current is None:
            return
        self.refresh()

    def refresh(self):
        if not self.require_account():
            return
        start = self.fromPicker.getDate().toPyDate()
        end = self.toPicker.getDate().toPyDate()
        if start > end:
            self.warn(self.tr('\u65e5\u671f\u8303\u56f4\u9519\u8bef'), self.tr('\u5f00\u59cb\u65e5\u671f\u4e0d\u80fd\u665a\u4e8e\u7ed3\u675f\u65e5\u671f'))
            return

        def worker(session):
            profile = CardProfile(
                name=session.user_name,
                student_no=session.student_no,
                account=session.card_account,
            )
            util = CampusCard(session, profile)
            info = util.get_card_info()
            total, records = util.get_all_transactions(start, end, page_size=80)
            return info, total, records

        if self.start_job("campus_card", self.tr('\u6b63\u5728\u767b\u5f55\u6821\u56ed\u5361...'), worker, self._on_result):
            self._auto_loaded = True

    def _on_result(self, payload):
        info, total, records = payload
        status = []
        if info.lost:
            status.append(self.tr('\u5df2\u6302\u5931'))
        if info.frozen:
            status.append(self.tr('\u5df2\u51bb\u7ed3'))
        extra = f"\uff08{' / '.join(status)}\uff09" if status else ""
        self.summary.setText(
            self.tr('{name}  {sno}  \u4f59\u989d {balance:.2f} \u5143  \u672a\u7ed3\u7b97 {pending:.2f} \u5143  \u5171 {total} \u7b14{extra}').format(
                name=info.name, sno=info.student_no, balance=info.balance,
                pending=info.pending_amount, total=total, extra=extra,
            )
        )
        self.table.setRowCount(len(records))
        for row, item in enumerate(records):
            self.table.setItem(row, 0, QTableWidgetItem(item.time))
            self.table.setItem(row, 1, QTableWidgetItem(item.merchant))
            self.table.setItem(row, 2, QTableWidgetItem(item.type_name))
            self.table.setItem(row, 3, QTableWidgetItem(f"{item.amount:.2f}"))
            self.table.setItem(row, 4, QTableWidgetItem(f"{item.balance:.2f}"))
        self.success(self.tr('\u67e5\u8be2\u6210\u529f'), self.tr('\u5df2\u66f4\u65b0\u6821\u56ed\u5361\u6d41\u6c34'))
