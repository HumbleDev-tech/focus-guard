"""
IPC Client for Focus-Guard Daemon via Unix Domain Socket.
"""
import os
import json
import socket
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("focus-guard.client.ipc")

DEFAULT_SOCKET_PATHS = [
    "/run/focus-guard/focus-guard.sock",
    "/tmp/focus_guard_dev.sock"
]


class FocusIPCClient:
    def __init__(self, socket_path: Optional[str] = None):
        self.socket_path = socket_path
        self.timeout = 1.0

    def _resolve_socket_path(self) -> Optional[str]:
        """Finds the first existing socket path."""
        if self.socket_path and os.path.exists(self.socket_path):
            return self.socket_path
        for p in DEFAULT_SOCKET_PATHS:
            if os.path.exists(p):
                return p
        return self.socket_path or DEFAULT_SOCKET_PATHS[0]

    def send_command(self, payload: Dict[str, Any], timeout: Optional[float] = None) -> Dict[str, Any]:
        """Sends a JSON request to the daemon and returns parsed JSON response."""
        effective_timeout = timeout if timeout is not None else self.timeout
        sock_path = self._resolve_socket_path()
        if not sock_path or not os.path.exists(sock_path):
            return {
                "status": "offline",
                "error": "Daemon socket not found. Is focus-guard service running?"
            }

        client_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client_sock.settimeout(effective_timeout)

        try:
            client_sock.connect(sock_path)
            message = json.dumps(payload) + "\n"
            client_sock.sendall(message.encode("utf-8"))

            buffer = ""
            while True:
                raw_chunk = client_sock.recv(8192)
                if not raw_chunk:
                    break
                chunk = raw_chunk.decode("utf-8", errors="replace")
                buffer += chunk
                if "\n" in buffer or len(buffer) >= 65536:
                    break

            if not buffer:
                return {"status": "offline", "error": "Daemon closed connection with no response."}

            return json.loads(buffer.strip())
        except socket.timeout:
            return {"status": "error", "error": "Request timed out waiting for daemon response."}
        except ConnectionRefusedError:
            return {"status": "offline", "error": "Connection refused. Focus-Guard daemon is not active."}
        except Exception as e:
            logger.debug(f"IPC communication error: {e}")
            return {"status": "offline", "error": str(e)}
        finally:
            try:
                client_sock.close()
            except Exception:
                pass

    def get_status(self) -> Dict[str, Any]:
        """Fetches current blocking state and remaining times with fast 0.8s timeout."""
        return self.send_command({"action": "status"}, timeout=0.8)

    def get_config(self) -> Dict[str, Any]:
        """Fetches configuration from daemon."""
        return self.send_command({"action": "get_config"})

    def save_config(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Saves updated configuration to the daemon."""
        return self.send_command({"action": "save_config", "config": config})

    def request_bypass(self, duration_minutes: int) -> Dict[str, Any]:
        """Requests a timed bypass (15, 30, 45 mins)."""
        return self.send_command({
            "action": "bypass",
            "duration_minutes": duration_minutes
        })

    def request_emergency_bypass(self, duration_minutes: int = 15, phrase: str = "") -> Dict[str, Any]:
        """Requests an emergency bypass during night curfew."""
        return self.send_command({
            "action": "emergency_bypass",
            "duration_minutes": duration_minutes,
            "phrase": phrase
        })

    def cancel_bypass(self) -> Dict[str, Any]:
        """Cancels an active bypass immediately."""
        return self.send_command({"action": "cancel_bypass"})

    def lock_now(self, duration_minutes: int = 0) -> Dict[str, Any]:
        """Forces an immediate manual lock."""
        return self.send_command({
            "action": "lock",
            "duration_minutes": duration_minutes
        })

    def unlock_now(self) -> Dict[str, Any]:
        """Unlocks manual mode if permissible."""
        return self.send_command({"action": "unlock"})

    unlock = unlock_now

    def request_selective_lock(self, domains: list, duration_minutes: int) -> Dict[str, Any]:
        """Requests a selective lock on specified domains for a duration."""
        return self.send_command({
            "action": "selective_lock",
            "domains": domains,
            "duration_minutes": duration_minutes
        })

    def cancel_selective_lock(self) -> Dict[str, Any]:
        """Cancels an active selective lock."""
        return self.send_command({"action": "cancel_selective_lock"})

    def is_daemon_alive(self) -> bool:
        """Pings daemon to check health."""
        res = self.get_status()
        return res.get("status") == "ok"


IPCClient = FocusIPCClient
ipc_client = FocusIPCClient()


try:
    from PyQt6.QtCore import QThread, pyqtSignal
    from PyQt6.QtWidgets import QApplication
    HAS_PYQT6 = True
except ImportError:
    HAS_PYQT6 = False
    QThread = object  # type: ignore


if HAS_PYQT6:
    class IPCStatusPoller(QThread):
        """
        Non-blocking background thread poller for Focus-Guard daemon status.
        Runs socket I/O outside the Qt main thread, preventing UI freezes on Wayland/X11.
        """
        status_updated = pyqtSignal(dict)

        def __init__(self, ipc_client: FocusIPCClient, interval_ms: int = 2000, parent=None):
            super().__init__(parent)
            self.ipc = ipc_client
            self.interval_ms = interval_ms
            self._running = True
            import threading
            self._wake_event = threading.Event()

            # Ensure clean thread shutdown when application exits
            app = QApplication.instance()
            if app:
                try:
                    app.aboutToQuit.connect(self.stop)
                except Exception:
                    pass

        def set_interval(self, interval_ms: int):
            """Dynamically adjust polling frequency (e.g. 5000ms idle, 1000ms countdown)."""
            self.interval_ms = max(500, interval_ms)

        def trigger_now(self):
            """Immediately wakes the poller to fetch status without waiting for interval."""
            self._wake_event.set()

        def start(self, priority=None):
            """Ensures thread running state is reset before starting or restarting."""
            self._running = True
            self._wake_event.clear()
            if priority is not None:
                super().start(priority)
            else:
                super().start()

        def stop(self):
            """Signals the thread to terminate cleanly and waits for safe exit."""
            self._running = False
            self._wake_event.set()
            if self.isRunning():
                self.wait(2500)

        def __del__(self):
            try:
                self.stop()
            except Exception:
                pass

        def run(self):
            self._running = True
            while self._running:
                try:
                    res = self.ipc.get_status()
                    if self._running:
                        self.status_updated.emit(res)
                except Exception as e:
                    if self._running:
                        self.status_updated.emit({"status": "offline", "error": str(e)})

                self._wake_event.wait(timeout=self.interval_ms / 1000.0)
                self._wake_event.clear()
else:
    class IPCStatusPoller:  # type: ignore
        def __init__(self, *args, **kwargs):
            raise ImportError("PyQt6 is required to use IPCStatusPoller")

