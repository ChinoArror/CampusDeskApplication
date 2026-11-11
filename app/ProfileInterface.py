from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel
from qfluentwidgets import BodyLabel, PrimaryPushButton

from hello import HelloProfile
from .components.CampusPage import CampusPage
from .utils import accounts


class ProfileInterface(CampusPage):
    def __init__(self, parent=None):
        super().__init__("profileInterface", '\u5b66\u7c4d\u6863\u6848', '\u8bc1\u4ef6\u7167\u3001\u4e66\u9662\u5b66\u9662\u4e0e\u8f85\u5bfc\u5458\u8054\u7cfb\u65b9\u5f0f', parent)
        self._auto_loaded = False
        self.refreshButton = PrimaryPushButton(self.tr('\u5237\u65b0\u6863\u6848'), self.view)
        self.refreshButton.setFixedWidth(140)
        self.refreshButton.clicked.connect(self.refresh)
        self.add_toolbar(self.refreshButton)

        self.content = QFrame(self.view)
        self.contentLayout = QHBoxLayout(self.content)
        self.contentLayout.setContentsMargins(0, 8, 0, 0)
        self.contentLayout.setSpacing(16)
        self.photo = QLabel(self.content)
        self.photo.setFixedSize(140, 180)
        self.photo.setAlignment(Qt.AlignCenter)
        self.photo.setText(self.tr('\u6682\u65e0\u7167\u7247'))
        self.fields = BodyLabel(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u67e5\u8be2\u3002'), self.content)
        self.fields.setWordWrap(True)
        self.fields.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.contentLayout.addWidget(self.photo, 0, Qt.AlignTop)
        self.contentLayout.addWidget(self.fields, 1)
        self.vBoxLayout.addWidget(self.content)
        self.vBoxLayout.addStretch(1)

    def on_account_changed(self):
        self._auto_loaded = False
        self.fields.setText(self.tr('\u6253\u5f00\u672c\u9875\u4f1a\u81ea\u52a8\u67e5\u8be2\u3002'))
        self._clear_photo()

    def _clear_photo(self):
        self.photo.clear()
        self.photo.setText(self.tr('\u6682\u65e0\u7167\u7247'))

    def showEvent(self, event):
        super().showEvent(event)
        if self._auto_loaded or accounts.current is None:
            return
        self._auto_loaded = True
        self.refresh()

    def refresh(self):
        if not self.require_account():
            return
        self.fields.setText(self.tr('\u6b63\u5728\u67e5\u8be2\u5b66\u7c4d\u6863\u6848...'))
        self._clear_photo()

        def worker(session):
            profile = HelloProfile(session).get_profile()
            photo = b""
            if profile.picture_url:
                try:
                    response = session.get(profile.picture_url, timeout=15)
                    content_type = response.headers.get("Content-Type", "")
                    if response.ok and (content_type.startswith("image") or response.content[:2] in (b"\xff\xd8", b"\x89P")):
                        photo = response.content
                except Exception:
                    photo = b""
            return profile, photo

        self.start_job("hello", self.tr('\u6b63\u5728\u767b\u5f55\u5b66\u7c4d\u7cfb\u7edf...'), worker, self._on_result)

    def _on_result(self, payload):
        profile, photo = payload
        lines = [
            f"{self.tr('\u59d3\u540d')}\uff1a{profile.name}",
            f"{self.tr('\u5b66\u53f7')}\uff1a{profile.student_no}",
            f"{self.tr('\u6027\u522b')}\uff1a{profile.sex}",
            f"{self.tr('\u5e74\u7ea7')}\uff1a{profile.grade}",
            f"{self.tr('\u6821\u533a')}\uff1a{profile.campus}",
            f"{self.tr('\u4e66\u9662 / \u5b66\u9662')}\uff1a{profile.academy} / {profile.department}",
            f"{self.tr('\u4e13\u4e1a')}\uff1a{profile.major}",
            f"{self.tr('\u73ed\u7ea7')}\uff1a{profile.class_name}",
            f"{self.tr('\u5b66\u5236 / \u5165\u5b66')}\uff1a{profile.schooling_len} / {profile.enter_school_date}",
            f"{self.tr('\u73ed\u4e3b\u4efb')}\uff1a{profile.class_teacher}  {profile.class_teacher_phone}",
            f"{self.tr('\u8f85\u5bfc\u5458')}\uff1a{profile.counselor}  {profile.counselor_phone}",
            f"{self.tr('\u8f85\u5bfc\u5458\u529e\u516c\u5ba4')}\uff1a{profile.counselor_office}",
        ]
        self.fields.setText("\n".join(lines))
        self._clear_photo()
        if photo:
            pixmap = QPixmap()
            if pixmap.loadFromData(photo):
                self.photo.setPixmap(pixmap.scaled(140, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.success(self.tr('\u67e5\u8be2\u6210\u529f'), self.tr('\u5df2\u66f4\u65b0\u5b66\u7c4d\u6863\u6848'))
