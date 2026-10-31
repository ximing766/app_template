# -*- coding: utf-8 -*-
"""Embedded Python host for the packaged GUI.

The GUI ships this as ``uwb_pyhost.exe`` so it can run the NXP PnP ranging
scripts with an interpreter bundled inside the exe - the end user does not need
to install Python or pyserial.

Only pyserial is a hard dependency of the scripts; numpy / matplotlib / zmq are
optional (they are used only for plotting and the IPC mode, which the GUI never
enables - it always runs with ``noplot`` and without ``ipc``). They stay
unbundled to keep this host small.

Usage:  uwb_pyhost.exe  <script.py>  [script args...]
"""

import os
import sys


def _hide_console() -> None:
    """Hide the console window only when it was created *for us* (GUI launch).

    When launched from the packaged GUI with CREATE_NO_WINDOW there is no
    console at all. If that flag ever fails, Windows gives the child a new
    console - which we hide. When the host is run from a terminal it inherits
    the parent's console, which must stay visible, so we leave it alone.
    """
    if os.name != "nt":
        return
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if not hwnd:
            return
        # A console we own has a single attached process; an inherited one has
        # the parent shell attached too (>1).
        attached = (ctypes.c_uint * 16)()
        count = ctypes.windll.kernel32.GetConsoleProcessList(attached, 16)
        if count <= 1:
            ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def main() -> int:
    _hide_console()

    if len(sys.argv) < 2:
        sys.stderr.write("usage: uwb_pyhost <script.py> [args...]\n")
        return 2

    script = sys.argv[1]
    rest = sys.argv[2:]

    # Import the modules the PnP scripts rely on so PyInstaller bundles them
    # into this host (imports inside functions are still detected).
    import datetime  # noqa: F401
    import queue     # noqa: F401
    import signal    # noqa: F401
    import threading  # noqa: F401
    import time      # noqa: F401
    try:
        import serial  # noqa: F401  (pyserial - the one required dependency)
    except Exception as exc:  # pragma: no cover - should never happen in build
        sys.stderr.write(f"pyserial missing in host: {exc}\n")
        return 4

    try:
        sys.stdout.reconfigure(line_buffering=True)
        sys.stderr.reconfigure(line_buffering=True)
    except Exception:
        pass

    if not os.path.isfile(script):
        sys.stderr.write(f"script not found: {script}\n")
        return 3

    # Run the target script as ``__main__`` with its own argv.
    sys.argv = [script] + rest
    globals_dict = {
        "__name__": "__main__",
        "__file__": script,
        "__package__": None,
        "__builtins__": __builtins__,
    }
    with open(script, "rb") as fh:
        code = compile(fh.read(), script, "exec")
    exec(code, globals_dict, globals_dict)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback

        traceback.print_exc()
        raise SystemExit(1)
