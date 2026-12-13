"""Tk status window for the Mac executor."""

from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path

from eve_executor import load_config, save_config
from runtime import ExecutorRuntime, mask_token

HERE = Path(__file__).resolve().parent
ICON = HERE / "assets" / "icon.gif"

BG = "#101826"
CARD = "#182438"
INK = "#F4F7FB"
MUTED = "#9AABC2"
LINE = "#2A3B55"
TEAL = "#2EC4B6"
TEAL_DARK = "#1F8F86"
CORAL = "#E06A5C"
CORAL_DARK = "#B24E43"
GOLD = "#F0C35C"
GOLD_DARK = "#C49A3A"
SLATE = "#3D5270"
SLATE_DARK = "#2C3D56"
AMBER = "#E0A145"

STATE_COLOR = {
    "stopped": MUTED,
    "starting": AMBER,
    "connecting": AMBER,
    "connected": TEAL,
    "reconnecting": AMBER,
    "error": CORAL,
}


class ActionButton:
    def __init__(self, parent, title: str, explanation: str, color: str, hover: str, command, ink: str = "#102018"):
        self.command = command
        self.color = color
        self.hover = hover
        self.ink = ink
        self.enabled = True
        self.box = tk.Frame(parent, bg=CARD)
        self.button = tk.Label(
            self.box,
            text=title,
            bg=color,
            fg=ink,
            font=("Helvetica", 12, "bold"),
            padx=16,
            pady=8,
            cursor="hand2",
        )
        self.button.pack(fill=tk.X)
        self.help = tk.Label(
            self.box,
            text=explanation,
            bg=CARD,
            fg=MUTED,
            font=("Helvetica", 10),
            wraplength=148,
            justify=tk.LEFT,
            anchor="w",
        )
        self.help.pack(fill=tk.X, pady=(6, 0))
        self.button.bind("<Button-1>", self._click)
        self.button.bind("<Enter>", self._enter)
        self.button.bind("<Leave>", self._leave)

    def pack(self, **kwargs) -> None:
        self.box.pack(**kwargs)

    def configure_state(self, enabled: bool) -> None:
        self.enabled = enabled
        if enabled:
            self.button.config(bg=self.color, fg=self.ink, cursor="hand2")
        else:
            self.button.config(bg=LINE, fg=MUTED, cursor="arrow")

    def set_title(self, title: str) -> None:
        self.button.config(text=title)

    def _click(self, _event=None) -> None:
        if self.enabled:
            self.command()

    def _enter(self, _event=None) -> None:
        if self.enabled:
            self.button.config(bg=self.hover)

    def _leave(self, _event=None) -> None:
        if self.enabled:
            self.button.config(bg=self.color)


class ExecutorWindow:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Eve Executor")
        self.root.geometry("900x860")
        self.root.minsize(820, 780)
        self.root.configure(bg=BG)
        if ICON.exists():
            try:
                self._icon = tk.PhotoImage(file=str(ICON))
                self.root.iconphoto(True, self._icon)
            except tk.TclError:
                self._icon = None

        self.events: queue.Queue[tuple[str, str]] = queue.Queue()
        self.runtime = ExecutorRuntime(on_status=self._queue_status, on_log=self._queue_log)
        self.token_visible = False

        server, token = self._safe_config()
        self._build(server, token)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.after(100, self._drain)

    def _build(self, server: str, token: str) -> None:
        header = tk.Frame(self.root, bg=CARD, padx=20, pady=16)
        header.pack(fill=tk.X)
        if getattr(self, "_icon", None) is not None:
            tk.Label(header, image=self._icon, bg=CARD).pack(side=tk.LEFT, padx=(0, 14))
        titles = tk.Frame(header, bg=CARD)
        titles.pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Label(titles, text="Eve Executor", bg=CARD, fg=INK, font=("Helvetica", 22, "bold")).pack(anchor="w")
        tk.Label(
            titles,
            text="Mac control panel for Eve commands. The shared token stays hidden.",
            bg=CARD,
            fg=MUTED,
            font=("Helvetica", 11),
        ).pack(anchor="w", pady=(2, 0))
        self.badge = tk.Label(
            header,
            text="Stopped",
            bg=LINE,
            fg=INK,
            font=("Helvetica", 11, "bold"),
            padx=12,
            pady=6,
        )
        self.badge.pack(side=tk.RIGHT)

        body = tk.Frame(self.root, bg=BG, padx=20, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        status_card = tk.Frame(body, bg=CARD, padx=16, pady=14)
        status_card.pack(fill=tk.X)
        tk.Label(status_card, text="Connection", bg=CARD, fg=INK, font=("Helvetica", 13, "bold")).pack(anchor="w")
        self.status = tk.Label(status_card, text="Stopped", bg=CARD, fg=MUTED, font=("Helvetica", 16, "bold"))
        self.status.pack(anchor="w", pady=(6, 0))
        self.detail = tk.Label(status_card, text="Not running", bg=CARD, fg=MUTED, font=("Helvetica", 11), anchor="w")
        self.detail.pack(anchor="w")
        self.server = tk.Label(status_card, text=f"Server  {server}", bg=CARD, fg=INK, font=("Helvetica", 11), anchor="w")
        self.server.pack(anchor="w", pady=(8, 0))
        self.token = tk.Label(status_card, text=f"Token  {mask_token(token)}", bg=CARD, fg=INK, font=("Helvetica", 11), anchor="w")
        self.token.pack(anchor="w")
        self.activity = tk.Label(status_card, text="Last activity  none", bg=CARD, fg=MUTED, font=("Helvetica", 11), anchor="w")
        self.activity.pack(anchor="w", pady=(4, 0))

        config = tk.Frame(body, bg=CARD, padx=16, pady=14)
        config.pack(fill=tk.X, pady=(12, 0))
        tk.Label(config, text="Server and token", bg=CARD, fg=INK, font=("Helvetica", 13, "bold")).pack(anchor="w")
        tk.Label(
            config,
            text="Use a wss:// address. Save only while the executor is stopped.",
            bg=CARD,
            fg=MUTED,
            font=("Helvetica", 10),
        ).pack(anchor="w", pady=(2, 8))

        form = tk.Frame(config, bg=CARD)
        form.pack(fill=tk.X)
        tk.Label(form, text="Server", bg=CARD, fg=MUTED, font=("Helvetica", 10)).grid(row=0, column=0, sticky="w")
        self.server_entry = tk.Entry(form, bg="#0E1624", fg=INK, insertbackground=INK, relief=tk.FLAT, font=("Helvetica", 11))
        self.server_entry.insert(0, server)
        self.server_entry.grid(row=0, column=1, sticky="we", padx=(10, 0), ipady=5)
        tk.Label(form, text="Token", bg=CARD, fg=MUTED, font=("Helvetica", 10)).grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.token_entry = tk.Entry(
            form,
            bg="#0E1624",
            fg=INK,
            insertbackground=INK,
            relief=tk.FLAT,
            font=("Helvetica", 11),
            show="•",
        )
        self.token_entry.insert(0, token)
        self.token_entry.grid(row=1, column=1, sticky="we", padx=(10, 0), pady=(8, 0), ipady=5)
        form.columnconfigure(1, weight=1)
        self.notice = tk.Label(config, text="", bg=CARD, fg=GOLD, font=("Helvetica", 10), anchor="w")
        self.notice.pack(anchor="w", pady=(8, 0))

        actions = tk.Frame(body, bg=BG)
        actions.pack(fill=tk.X, pady=(14, 0))
        self.start_btn = ActionButton(
            actions,
            "Start",
            "Connect to the Eve server and run incoming commands.",
            TEAL,
            TEAL_DARK,
            self.start,
        )
        self.stop_btn = ActionButton(
            actions,
            "Stop",
            "Disconnect and stop accepting commands.",
            CORAL,
            CORAL_DARK,
            self.stop,
        )
        self.save_btn = ActionButton(
            actions,
            "Save",
            "Store the server address and token on this Mac.",
            GOLD,
            GOLD_DARK,
            self.save,
        )
        self.show_btn = ActionButton(
            actions,
            "Show token",
            "Reveal or hide the token in the edit field.",
            SLATE,
            SLATE_DARK,
            self.toggle_token,
            ink=INK,
        )
        self.clear_btn = ActionButton(
            actions,
            "Clear log",
            "Empty the command log shown in this window.",
            SLATE,
            SLATE_DARK,
            self.clear_log,
            ink=INK,
        )
        for button in (self.start_btn, self.stop_btn, self.save_btn, self.show_btn, self.clear_btn):
            button.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))
        self.stop_btn.configure_state(False)

        log_card = tk.Frame(body, bg=CARD, padx=16, pady=14)
        log_card.pack(fill=tk.BOTH, expand=True, pady=(14, 0))
        tk.Label(log_card, text="Command log", bg=CARD, fg=INK, font=("Helvetica", 13, "bold")).pack(anchor="w")
        tk.Label(
            log_card,
            text="Accepted and rejected commands appear here with the time.",
            bg=CARD,
            fg=MUTED,
            font=("Helvetica", 10),
        ).pack(anchor="w", pady=(2, 8))
        self.log = tk.Text(
            log_card,
            height=10,
            bg="#0E1624",
            fg=INK,
            insertbackground=INK,
            relief=tk.FLAT,
            font=("Menlo", 11),
            wrap=tk.WORD,
            state=tk.DISABLED,
        )
        self.log.pack(fill=tk.BOTH, expand=True)
        self.root.update_idletasks()
        needed = max(860, self.root.winfo_reqheight() + 24)
        self.root.geometry(f"900x{needed}")
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(400, lambda: self.root.attributes("-topmost", False))

    def _safe_config(self) -> tuple[str, str]:
        try:
            return load_config()
        except Exception:
            return "wss://127.0.0.1:8788/executor", ""

    def _queue_status(self, state: str, detail: str) -> None:
        self.events.put(("status", f"{state}\n{detail}"))

    def _queue_log(self, line: str) -> None:
        self.events.put(("log", line))

    def save(self) -> None:
        if self.runtime.running():
            self.notice.config(text="Stop the executor before saving.", fg=AMBER)
            return
        try:
            save_config(self.server_entry.get(), self.token_entry.get())
        except Exception as err:
            self.notice.config(text=str(err), fg=CORAL)
            return
        server, token = load_config()
        self.server.config(text=f"Server  {server}")
        self.token.config(text=f"Token  {mask_token(token)}")
        self.notice.config(text="Saved.", fg=TEAL)

    def toggle_token(self) -> None:
        self.token_visible = not self.token_visible
        self.token_entry.config(show="" if self.token_visible else "•")
        self.show_btn.set_title("Hide token" if self.token_visible else "Show token")

    def clear_log(self) -> None:
        self.log.config(state=tk.NORMAL)
        self.log.delete("1.0", tk.END)
        self.log.config(state=tk.DISABLED)

    def start(self) -> None:
        self.runtime.start()
        self.start_btn.configure_state(False)
        self.stop_btn.configure_state(True)
        self.save_btn.configure_state(False)

    def stop(self) -> None:
        self.runtime.stop()
        self.start_btn.configure_state(True)
        self.stop_btn.configure_state(False)
        self.save_btn.configure_state(True)

    def close(self) -> None:
        self.runtime.stop()
        self.root.destroy()

    def _set_state_look(self, state: str, label: str) -> None:
        color = STATE_COLOR.get(state, MUTED)
        self.status.config(text=label, fg=color)
        self.badge.config(text=label, bg=color, fg="#102018" if state == "connected" else INK)

    def _drain(self) -> None:
        while True:
            try:
                kind, payload = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                state, detail = payload.split("\n", 1)
                labels = {
                    "starting": "Starting",
                    "connecting": "Connecting",
                    "connected": "Connected",
                    "reconnecting": "Reconnecting",
                    "stopped": "Stopped",
                    "error": "Error",
                }
                self._set_state_look(state, labels.get(state, state.title()))
                self.detail.config(text=detail)
                self.activity.config(text=f"Last activity  {self.runtime.last_activity or 'none'}")
                if state in ("stopped", "error"):
                    self.start_btn.configure_state(True)
                    self.stop_btn.configure_state(False)
                    self.save_btn.configure_state(True)
            else:
                self.log.config(state=tk.NORMAL)
                self.log.insert(tk.END, payload + "\n")
                self.log.see(tk.END)
                self.log.config(state=tk.DISABLED)
                self.activity.config(text=f"Last activity  {self.runtime.last_activity or 'none'}")
        self.root.after(100, self._drain)

    def run(self) -> None:
        self.root.mainloop()


def run_gui() -> None:
    ExecutorWindow().run()
