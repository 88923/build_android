from __future__ import annotations

import os
import queue
import threading
from pathlib import Path

from . import prereqs

INSTALL_ORDER = ("java", "android_sdk", "gradle")


def _gui_disabled() -> bool:
    return os.environ.get("BUILD_ANDROID_NO_GUI", "").strip().lower() in ("1", "true", "yes")


def _run_install(
    key: str,
    progress: prereqs.ProgressFn,
    compile_sdk: int,
    sdk_packages: list[str] | None,
) -> None:
    if key == "java":
        prereqs.install_java(progress)
    elif key == "android_sdk":
        prereqs.install_android_sdk(progress, compile_sdk, sdk_packages)
    elif key == "gradle":
        prereqs.install_gradle(progress)


def _console_install(
    keys: list[str],
    compile_sdk: int,
    sdk_packages: list[str] | None,
) -> bool:
    print("[setup] Missing build tools: " + ", ".join(prereqs.TOOL_LABELS[k] for k in keys))
    print(f"[setup] They will be installed into {prereqs.tools_dir()} (no admin rights needed).")
    try:
        answer = input("[setup] Install them now? [y/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("y", "yes"):
        return False
    installed = False
    for key in keys:
        try:
            _run_install(key, print, compile_sdk, sdk_packages)
            installed = True
        except Exception as exc:
            print(f"[setup] Failed to install {prereqs.TOOL_LABELS[key]}: {exc}")
    return installed


def offer_install(
    missing: list[str],
    compile_sdk: int = prereqs.DEFAULT_COMPILE_SDK,
    sdk_packages: list[str] | None = None,
) -> bool:
    """Open the setup GUI for *missing* tools.

    Returns True when something was installed, so the caller should retry.
    Falls back to a console prompt when no GUI can be shown.
    """
    keys = [key for key in INSTALL_ORDER if key in missing and key in prereqs.TOOL_LABELS]
    if not keys:
        return False

    if _gui_disabled():
        return _console_install(keys, compile_sdk, sdk_packages)

    try:
        import tkinter as tk

        root = tk.Tk()
    except Exception as exc:
        print(f"[setup] Could not open the setup GUI ({exc}).")
        return _console_install(keys, compile_sdk, sdk_packages)

    dialog = SetupDialog(root, keys, compile_sdk, sdk_packages)
    root.mainloop()
    return dialog.retry


class SetupDialog:
    def __init__(
        self,
        root,
        keys: list[str],
        compile_sdk: int,
        sdk_packages: list[str] | None,
    ) -> None:
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.keys = keys
        self.compile_sdk = compile_sdk
        self.sdk_packages = sdk_packages
        self.retry = False
        self.busy = False
        self.queue: queue.Queue = queue.Queue()
        self.vars: dict[str, tk.BooleanVar] = {}
        self.status_labels: dict[str, ttk.Label] = {}
        self.checkbuttons: list[ttk.Checkbutton] = []

        root.title("build_android - Install Missing Build Tools")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        container = ttk.Frame(root, padding=16)
        container.grid(row=0, column=0, sticky="nsew")

        ttk.Label(
            container,
            text="Some tools needed for the Android build are missing.",
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            container,
            text=(
                "Select what to install and click Install. Tools are downloaded into\n"
                f"{prereqs.tools_dir()} - no administrator rights needed."
            ),
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(4, 12))

        rows = ttk.Frame(container)
        rows.grid(row=2, column=0, sticky="ew")
        for index, key in enumerate(keys):
            var = tk.BooleanVar(value=True)
            self.vars[key] = var
            checkbox = ttk.Checkbutton(rows, text=prereqs.TOOL_LABELS[key], variable=var)
            checkbox.grid(row=index * 2, column=0, sticky="nw", pady=(6, 0))
            self.checkbuttons.append(checkbox)
            ttk.Label(
                rows,
                text=prereqs.TOOL_DESCRIPTIONS[key],
                wraplength=460,
                justify="left",
            ).grid(row=index * 2, column=1, sticky="w", padx=(12, 0), pady=(6, 0))
            status = ttk.Label(rows, text="", wraplength=460, justify="left")
            status.grid(row=index * 2 + 1, column=1, sticky="w", padx=(12, 0))
            self.status_labels[key] = status

        self.summary = ttk.Label(container, text="", wraplength=560, justify="left")
        self.summary.grid(row=3, column=0, sticky="w", pady=(12, 0))

        buttons = ttk.Frame(container)
        buttons.grid(row=4, column=0, sticky="e", pady=(12, 0))
        self.install_button = ttk.Button(buttons, text="Install", command=self._start_install)
        self.install_button.pack(side="left", padx=(0, 8))
        self.cancel_button = ttk.Button(buttons, text="Cancel", command=self._on_close)
        self.cancel_button.pack(side="left")
        self.install_button.focus_set()

        self.root.after(100, self._poll)

    def _selected(self) -> list[str]:
        return [
            key
            for key in INSTALL_ORDER
            if key in self.keys and self.vars[key].get()
        ]

    def _start_install(self) -> None:
        if self.busy:
            return
        selected = self._selected()
        if not selected:
            self.summary.configure(text="Select at least one tool to install.")
            return
        if "android_sdk" in selected and "java" in self.keys and not prereqs.java_available():
            self.vars["java"].set(True)
            selected = self._selected()
            self.status_labels["java"].configure(
                text="Will be installed first - the SDK tools need Java."
            )

        self.busy = True
        self.summary.configure(text="Installing - this may take a few minutes...")
        self.install_button.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        for checkbox in self.checkbuttons:
            checkbox.configure(state="disabled")
        for label in self.status_labels.values():
            label.configure(text="")
        threading.Thread(target=self._worker, args=(selected,), daemon=True).start()

    def _worker(self, selected: list[str]) -> None:
        installed: list[str] = []
        errors: list[str] = []
        try:
            for key in selected:
                self.queue.put(("status", key, "Starting..."))
                try:
                    progress = lambda text, k=key: self.queue.put(("status", k, text))
                    _run_install(key, progress, self.compile_sdk, self.sdk_packages)
                    self.queue.put(("status", key, "Installed ✓"))
                    installed.append(key)
                except Exception as exc:
                    self.queue.put(("status", key, f"Failed: {exc}"))
                    errors.append(key)
        finally:
            self.queue.put(("done", installed, errors))

    def _poll(self) -> None:
        try:
            while True:
                message = self.queue.get_nowait()
                if message[0] == "status":
                    _, key, text = message
                    self.status_labels[key].configure(text=text)
                elif message[0] == "done":
                    _, installed, errors = message
                    self._finish(installed, errors)
        except queue.Empty:
            pass
        try:
            self.root.after(100, self._poll)
        except Exception:
            pass

    def _finish(self, installed: list[str], errors: list[str]) -> None:
        self.busy = False
        if errors:
            self.retry = self.retry or bool(installed)
            self.summary.configure(
                text="Some installations failed - see the details above, fix the issue and retry."
            )
            self.install_button.configure(state="normal", text="Retry")
            self.cancel_button.configure(state="normal", text="Close")
            for key in installed:
                self.vars[key].set(False)
            for checkbox in self.checkbuttons:
                checkbox.configure(state="normal")
            return
        if installed:
            self.retry = True
            self.summary.configure(text="All set - click Continue to retry the build.")
            self.install_button.configure(state="disabled")
            self.cancel_button.configure(state="normal", text="Continue", command=self._on_close)
            return
        self.summary.configure(text="Nothing was installed.")
        self.install_button.configure(state="normal")
        self.cancel_button.configure(state="normal", text="Close")
        for checkbox in self.checkbuttons:
            checkbox.configure(state="normal")

    def _on_close(self) -> None:
        if self.busy:
            return
        self.root.destroy()


def _project_android_dir() -> Path:
    cwd = Path.cwd()
    candidate = cwd / "android"
    return candidate if candidate.is_dir() else cwd


def main() -> int:
    android_dir = _project_android_dir()
    missing = [
        key for key in INSTALL_ORDER if not prereqs.tool_available(key, android_dir=android_dir)
    ]
    if not missing:
        print("[setup] All build tools are already available.")
        return 0
    if offer_install(missing):
        print("[setup] Installation finished.")
        return 0
    print("[setup] No tools were installed.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
