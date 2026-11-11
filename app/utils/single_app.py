# app/utils/single_app.py
from PyQt5.QtWidgets import QApplication
from PyQt5.QtNetwork import QLocalSocket, QLocalServer

class SingleApplication(QApplication):
    "Legacy implementation reference. See SOURCE_GUIDE.md."
    def __init__(self, argv, app_id):
        super().__init__(argv)
        self.app_id = app_id
        
        #
        self.socket = QLocalSocket()
        self.socket.connectToServer(self.app_id)
        
        self.is_already_running = False

        if self.socket.waitForConnected(500):
            #
            self.is_already_running = True
            #
            self.socket.write(b"WAKE_UP")
            self.socket.flush()
            self.socket.waitForBytesWritten(500)
        else:
            #
            self.server = QLocalServer()
            #
            self.server.removeServer(self.app_id)
            self.server.listen(self.app_id)
            self.server.newConnection.connect(self.handle_new_connection)
            
            #
            self.activation_window = None

    def handle_new_connection(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        socket = self.server.nextPendingConnection()
        if socket.waitForReadyRead(500):
            message = socket.readAll().data()
            if message == b"WAKE_UP":
                self.activate_window()

    def activate_window(self):
        "Legacy implementation reference. See SOURCE_GUIDE.md."
        if self.activation_window:
            self.activation_window.show()
            self.activation_window.raise_()
            self.activation_window.activateWindow()
            if self.activation_window.isMinimized():
                self.activation_window.showNormal()