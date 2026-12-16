"""Start and stop the Mac executor connection loop."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone

from commands import execute_command, log_command, supported_commands
from eve_executor import load_config
from ws_client import WebSocketClient

StatusFn = Callable[[str, str], None]
LogFn = Callable[[str], None]


def mask_token(token: str) -> str:
    if not token:
        return "(no token)"
    if len(token) <= 4:
        return "•" * len(token)
    return ("•" * (len(token) - 4)) + token[-4:]


class ExecutorRuntime:
    def __init__(self, on_status: StatusFn | None = None, on_log: LogFn | None = None):
        self.on_status = on_status or (lambda _state, _detail: None)
        self.on_log = on_log or (lambda _line: None)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._client: WebSocketClient | None = None
        self.state = "stopped"
        self.detail = "Not running"
        self.last_activity = ""

    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running():
            return
        self._stop.clear()
        self._set_status("starting", "Starting")
        self._thread = threading.Thread(target=self._serve, name="eve-executor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        client = self._client
        if client is not None:
            client.close()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=3)
        self._thread = None
        self._set_status("stopped", "Stopped")

    def _set_status(self, state: str, detail: str) -> None:
        self.state = state
        self.detail = detail
        self.on_status(state, detail)

    def _note(self, line: str) -> None:
        self.last_activity = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
        self.on_log(line)

    def _serve(self) -> None:
        try:
            server, token = load_config()
        except Exception as err:
            self._set_status("error", str(err))
            return
        while not self._stop.is_set():
            client = WebSocketClient(server)
            self._client = client
            try:
                self._set_status("connecting", f"Connecting to {server}")
                client.connect()
                client.send_json({"type": "auth", "token": token})
                reply = client.recv_json()
                if reply.get("type") != "auth" or reply.get("ok") is not True:
                    raise ConnectionError("executor token was rejected")
                client.send_json({"type": "hello", "commands": supported_commands()})
                self._set_status("connected", f"Connected to {server}")
                self._note(f"{datetime.now(timezone.utc).isoformat()} connected {server}")
                while not self._stop.is_set():
                    message = client.recv_json()
                    command = str(message.get("command") or "")
                    result = execute_command(command)
                    kind = "accepted" if result["ok"] else "rejected"
                    self._note(
                        f"{datetime.now(timezone.utc).isoformat()} {kind} {command} {result['status']}"
                    )
                    client.send_json(
                        {
                            "id": message.get("id"),
                            "ok": result["ok"],
                            "status": result["status"],
                        }
                    )
            except Exception as err:
                if self._stop.is_set():
                    break
                self._set_status("reconnecting", str(err))
                self._note(f"{datetime.now(timezone.utc).isoformat()} reconnecting {err}")
                client.close()
                self._stop.wait(2)
            finally:
                client.close()
                if self._client is client:
                    self._client = None
        self._set_status("stopped", "Stopped")


def run_headless() -> None:
    runtime = ExecutorRuntime(
        on_log=lambda line: print(line, flush=True),
        on_status=lambda state, detail: print(f"{state}: {detail}", flush=True),
    )
    runtime.start()
    try:
        while runtime.running():
            time.sleep(0.2)
    except KeyboardInterrupt:
        runtime.stop()
