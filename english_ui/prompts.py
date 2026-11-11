"""Bridge campus login challenges from a provider thread to the English workspace."""

from queue import Empty, Queue

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QDialogButtonBox, QLabel, QLineEdit, QPushButton

from app.utils.mfa import MFAAction, MFAActionType, MFACancelledError
from app.utils.qt_mfa import QtMFAProvider

from desktop_ui.chrome import ModalPanel


class LoginPrompts(QtMFAProvider):
    image_requested = pyqtSignal(bytes, str, object)

    def __init__(self):
        super().__init__()
        self.window = None
        self.sms_panel = None
        self.requestMFA.connect(self._show_sms)
        self.sendResult.connect(self._sms_result)
        self.image_requested.connect(self._show_image)

    def solve_captcha(self, image, site):
        answers = Queue(maxsize=1)
        self.image_requested.emit(image, site, answers)
        try:
            answer = answers.get(timeout=180)
        except Empty:
            answer = ""
        if not answer:
            raise MFACancelledError("Image verification was canceled.")
        return answer

    def _show_image(self, image, site, answers):
        panel = ModalPanel(self.window, "Image verification")
        panel.content.addWidget(QLabel("Enter the characters shown by the campus sign-in service."))
        pixmap = QPixmap()
        if pixmap.loadFromData(image):
            picture = QLabel()
            picture.setPixmap(pixmap)
            panel.content.addWidget(picture)
        answer = QLineEdit(panel)
        answer.setPlaceholderText("Image characters")
        answer.setProperty("role", "field")
        panel.content.addWidget(answer)
        buttons = QDialogButtonBox()
        confirm = buttons.addButton("Continue", QDialogButtonBox.AcceptRole)
        confirm.setProperty("variant", "primary")
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(panel.accept)
        buttons.rejected.connect(panel.reject)
        panel.content.addWidget(buttons)
        panel.finished.connect(lambda result: answers.put_nowait(answer.text().strip() if result else ""))
        panel.finished.connect(panel.deleteLater)
        answer.setFocus()
        panel.open()

    def _show_sms(self, request):
        panel = ModalPanel(self.window, "Security verification")
        panel.setMinimumWidth(460)
        self.sms_panel = panel
        self.sms_request = request
        tail = request.phone_number[-4:]
        panel.content.addWidget(QLabel(f"Verify with the registered phone ending in {tail}."))
        self.sms_status = QLabel("Request a code to continue.")
        self.sms_status.setWordWrap(True)
        panel.content.addWidget(self.sms_status)
        self.send_button = QPushButton("Send code")
        self.send_button.clicked.connect(self._send_sms)
        panel.content.addWidget(self.send_button)
        code = QLineEdit(panel)
        code.setPlaceholderText("Verification code")
        code.setEchoMode(QLineEdit.Password)
        code.setProperty("role", "field")
        code.setEnabled(False)
        panel.content.addWidget(code)
        self.sms_code = code
        buttons = QDialogButtonBox()
        self.verify_button = buttons.addButton("Verify", QDialogButtonBox.AcceptRole)
        self.verify_button.setProperty("variant", "primary")
        self.verify_button.setEnabled(False)
        buttons.addButton("Cancel", QDialogButtonBox.RejectRole)
        buttons.accepted.connect(panel.accept)
        buttons.rejected.connect(panel.reject)
        code.textChanged.connect(lambda text: self.verify_button.setEnabled(bool(text.strip())))
        panel.content.addWidget(buttons)

        def finish(accepted):
            kind = MFAActionType.VERIFY_CODE if accepted else MFAActionType.CANCEL
            self.submit_action(MFAAction(kind, code.text().strip() if accepted else ""))
            self.sms_panel = None
            panel.deleteLater()

        panel.finished.connect(finish)
        panel.open()

    def _send_sms(self):
        self.send_button.setEnabled(False)
        self.sms_status.setText("Requesting a code...")
        self.submit_action(MFAAction(MFAActionType.SEND_CODE))

    def _sms_result(self, request, success, message):
        if self.sms_panel is None or request != self.sms_request:
            return
        if success:
            self.sms_status.setText("Code sent. Check your phone and enter the verification code.")
            self.sms_code.setEnabled(True)
            self.sms_code.setFocus()
        else:
            self.send_button.setEnabled(True)
            self.sms_status.setText("The campus service did not send a code. Try again or cancel.")
