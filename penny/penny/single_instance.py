"""Istanza singola per utente: niente doppioni di Penny sul desktop.

Un file di lock evita la corsa fra due avvii; un socket locale permette al
secondo comando di chiedere all'istanza già aperta di mostrare i personaggi.
"""

from __future__ import annotations

import getpass
import hashlib
import os
import tempfile

from PySide6.QtCore import QLockFile
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance:
    def __init__(self, app_id: str = "penny-and-friends"):
        user = os.environ.get("UID") or os.environ.get("USERNAME") or getpass.getuser()
        digest = hashlib.sha256(f"{app_id}:{user}".encode("utf-8")).hexdigest()[:16]
        self.name = f"{app_id}-{digest}"
        self._lock = QLockFile(os.path.join(tempfile.gettempdir(), self.name + ".lock"))
        self._lock.setStaleLockTime(30_000)
        self.server: QLocalServer | None = None

    def try_start(self) -> bool:
        """Diventa l'istanza principale; False se ce n'è già una viva."""
        if not self._lock.tryLock(0):
            return False
        server = QLocalServer()
        try:
            server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        except Exception:
            pass
        QLocalServer.removeServer(self.name)
        if not server.listen(self.name):
            self._lock.unlock()
            return False
        self.server = server
        return True

    def notify_existing(self, message: str = "show", timeout_ms: int = 1800) -> bool:
        """Invia un comando all'istanza già aperta."""
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(timeout_ms):
            return False
        payload = (message.strip() or "show").encode("utf-8") + b"\n"
        socket.write(payload)
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        socket.disconnectFromServer()
        if socket.state() == QLocalSocket.LocalSocketState.ConnectedState:
            socket.waitForDisconnected(300)
        return True

    def unlock(self) -> None:
        self._lock.unlock()
