# -*- coding: utf-8 -*-
"""Launch the NXP PnP UWB ranging scripts as child processes.

The two boards share the same base firmware; the role is selected by launching
either the Initiator or the Responder variant of ``DS-TWR_Unicast_*.py``. The
raw UCI traffic can optionally be piped through ``viki.pl`` for a human
readable, decoded log.

Design notes
------------
* The scripts open the COM port themselves, so this module never touches
  :class:`SerialManager`. The selected port/baud is handed to the script as
  command line arguments (``<role> <COMx> baud=<n> notime noplot``).
* Everything is asynchronous: two :class:`QProcess` objects form a small
  pipeline (python -> perl) whose output is streamed back through signals. The
  GUI thread never blocks on I/O.
* Output is decoded, ANSI-colour stripped and line-buffered before it is
  emitted, so partial frames split across process reads are still shown as a
  single line.
"""

import os
import re
import shutil
import subprocess
import sys

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

# Strip ANSI "set graphics rendition" escape sequences emitted by viki.pl.
_ANSI_RE = re.compile(r"\x1B\[[0-9;?]*[ -/]*[@-~]")

# Role -> (script file name, role argument accepted by the script / .bat)
ROLE_SCRIPTS = {
    "initiator": "DS-TWR_Unicast_Initiator.py",
    "responder": "DS-TWR_Unicast_Responser.py",
}
ROLE_ARG = {"initiator": "i", "responder": "r"}

DEFAULT_BAUDRATE = 460800


def _app_base_dir() -> str:
    """Directory to resolve external resources against.

    * Frozen (PyInstaller): the folder holding the executable, so a user can
      drop an editable ``PnP`` folder next to the exe.
    * From source: the project root (parent of this package).
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pnp_dir() -> str:
    """Absolute path of the ``PnP`` folder that ships the scripts.

    Prefers a ``PnP`` folder beside the executable (editable), then falls back
    to the copy bundled inside the PyInstaller onefile archive.
    """
    external = os.path.join(_app_base_dir(), "PnP")
    if os.path.isdir(external):
        return external
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = os.path.join(meipass, "PnP")
        if os.path.isdir(bundled):
            return bundled
    return external


_PROBE_CACHE: dict = {}


def _python_has_serial(py: str) -> bool:
    """True when ``py`` can import pyserial (needed by the PnP scripts)."""
    key = py.lower()
    cached = _PROBE_CACHE.get(key)
    if cached is not None:
        return cached
    ok = False
    try:
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
        proc = subprocess.run(
            [py, "-c", "import serial"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            **kwargs,
        )
        ok = proc.returncode == 0
    except Exception:
        ok = False
    _PROBE_CACHE[key] = ok
    return ok


def find_python() -> "str | None":
    """Locate a Python interpreter able to run the PnP scripts.

    From source this is the current interpreter. When frozen, ``sys.executable``
    is the packaged GUI, not Python, so an external interpreter with pyserial is
    required - the same one the manual ``.bat`` scripts use.
    """
    if not getattr(sys, "frozen", False):
        return sys.executable

    candidates = []
    for name in ("python", "python3", "py"):
        path = shutil.which(name)
        if path and "windowsapps" not in path.lower():
            candidates.append(path)

    seen = set()
    unique = []
    for path in candidates:
        key = path.lower()
        if key not in seen:
            seen.add(key)
            unique.append(path)

    for path in unique:
        if _python_has_serial(path):
            return path
    return None


def host_exe_path() -> str:
    """Path of the bundled ``uwb_pyhost.exe`` shipped next to the GUI exe."""
    return os.path.join(_app_base_dir(), "uwb_pyhost.exe")


def resolve_interpreter():
    """Return ``(program, prefix_args)`` used to run a PnP python script.

    * Frozen GUI: prefer the bundled ``uwb_pyhost.exe`` (embedded Python +
      pyserial), so no external Python is needed. If it is missing, fall back
      to an external interpreter that has pyserial.
    * From source: the current interpreter.
    """
    if not getattr(sys, "frozen", False):
        return sys.executable, ["-u"]

    host = host_exe_path()
    if os.path.isfile(host):
        return host, []

    py = find_python()
    if py:
        return py, ["-u"]
    return None, []


def find_perl() -> "str | None":
    """Locate perl on PATH, then in common Windows Perl / Git installs."""
    found = shutil.which("perl")
    if found:
        return found

    candidates = [
        r"C:\Strawberry\perl\bin\perl.exe",
        r"C:\Perl64\bin\perl.exe",
        r"C:\Perl\bin\perl.exe",
    ]
    # Git for Windows bundles a Perl interpreter under <git>\usr\bin.
    git = shutil.which("git")
    if git:
        root = os.path.dirname(os.path.dirname(git))  # <git>\cmd\git.exe -> <git>
        candidates.append(os.path.join(root, "usr", "bin", "perl.exe"))

    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _no_console_modifier(args) -> None:
    """Add CREATE_NO_WINDOW so a windowed build does not pop console windows."""
    try:
        args.flags = int(args.flags or 0) | 0x08000000
    except Exception:
        pass


class UwbScriptRunner(QObject):
    """Manage one board: an optional ``viki.pl`` decoder plus the PnP script.

    Two modes share the same pipeline:

    * ``MODE_RANGE``   - configure the board and start ranging (PnP button).
    * ``MODE_MONITOR`` - only open the port and print what arrives (Open button);
      no UCI command is sent, so the board keeps whatever session it had.
    """

    MODE_RANGE = "range"
    MODE_MONITOR = "monitor"
    # The PnP pass leaves the board ranging and closes its own console.
    EXIT_AFTER_SECONDS = 5

    line_received = Signal(str, str)   # (role, text block; may contain newlines)
    started = Signal(str)              # role
    stopped = Signal(str, int)         # role, exit code
    failed = Signal(str, str)          # role, human readable message

    def __init__(self, role: str, parent=None, mode: str = MODE_RANGE):
        super().__init__(parent)
        self.role = role
        self.mode = mode
        self._py: QProcess | None = None
        self._viki: QProcess | None = None
        self._running = False
        self._use_viki = False
        # Per-stream line buffers so a frame split across reads is kept whole.
        self._py_buf = ""
        self._viki_buf = ""
        self._pnp = pnp_dir()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def is_running(self) -> bool:
        return self._running

    def start(self, com_port: str, baud: int = DEFAULT_BAUDRATE,
              use_viki: bool = False) -> tuple[bool, str]:
        """Start the board. Returns ``(ok, error_message)``."""
        if self._running:
            return False, "already running"

        script = os.path.join(self._pnp, ROLE_SCRIPTS[self.role])
        if not os.path.isfile(script):
            return False, f"script not found: {script}"
        if not com_port:
            return False, "no serial port selected"

        program, prepend = resolve_interpreter()
        if program is None:
            msg = ("No Python runtime available to launch the ranging script. "
                   "The bundled uwb_pyhost.exe is missing and no external "
                   "Python with pyserial was found.")
            self.line_received.emit(self.role, "(!) " + msg)
            return False, msg

        self._py_buf = ""
        self._viki_buf = ""
        self._use_viki = bool(use_viki)

        if self._use_viki:
            perl = find_perl()
            if perl is None:
                # No perl found: degrade gracefully to the raw log rather
                # than silently producing nothing.
                self._use_viki = False
                self.line_received.emit(
                    self.role,
                    "(!) perl not found - showing raw log instead of viki.",
                )
            else:
                self._start_viki(perl)

        if not self._start_python(program, prepend, script, com_port, baud):
            self._shutdown_viki()
            return False, "failed to start python process"

        return True, ""

    def stop(self) -> None:
        """Stop the session gracefully, then release the serial handle.

        When PnP mode (start_then_exit), the process exits on its own after the
        configured delay. When Monitor mode, we attempt to signal stdin closure
        (which causes start_stop_listener to exit). If the process doesn't finish
        quickly, terminate it.
        """
        py = self._py
        if py is not None and py.state() != QProcess.NotRunning:
            try:
                py.write(b"STOP\n")
                py.waitForBytesWritten(100)
                py.closeWriteChannel()
            except Exception:
                pass
            # Reduced timeout: process should exit quickly since stdin is closed
            if not py.waitForFinished(800):
                py.terminate()
                if not py.waitForFinished(300):
                    py.kill()
                    py.waitForFinished(300)

        self._shutdown_viki()
        # ``finished`` normally already cleared this; guard for the case where
        # the process had not started yet when stop() was requested.
        if self._running:
            self._running = False

    def dispose(self) -> None:
        """Best-effort teardown used on application shutdown."""
        self.stop()

    # ------------------------------------------------------------------
    # Process setup
    # ------------------------------------------------------------------

    def _start_viki(self, perl: str) -> None:
        self._viki = QProcess(self)
        self._viki.setProgram(perl)
        # ``-nostat`` suppresses the trailing statistics banner. The usage
        # banner is suppressed through VIKI_QUIET (see viki.pl).
        self._viki.setArguments(["viki.pl", "-nostat"])
        self._viki.setWorkingDirectory(self._pnp)

        env = QProcessEnvironment.systemEnvironment()
        env.insert("VIKI_QUIET", "1")
        self._viki.setProcessEnvironment(env)
        self._apply_no_console(self._viki)

        self._viki.readyReadStandardOutput.connect(self._on_viki_stdout)
        self._viki.readyReadStandardError.connect(self._on_viki_stdout)
        self._viki.finished.connect(self._on_viki_finished)
        self._viki.start()

    @staticmethod
    def _apply_no_console(proc: QProcess) -> None:
        try:
            proc.setCreateProcessArgumentsModifier(_no_console_modifier)
        except Exception:
            pass

    def _start_python(self, program: str, prepend, script: str,
                      com_port: str, baud: int) -> bool:
        self._py = QProcess(self)
        self._py.setProgram(program)
        # ``prepend`` is ``["-u"]`` for a real Python and ``[]`` for the bundled
        # uwb_pyhost.exe (which takes the script path as its first argument).
        args = list(prepend) + [
            script,
            ROLE_ARG[self.role],
            com_port,
            f"baud={int(baud)}",
            "notime",
            "noplot",
        ]
        if self.mode == self.MODE_MONITOR:
            # Monitor only: open port and print what arrives, no UCI command sent
            args.append("monitor-only")
        else:
            # Configure and start ranging, then let the board keep ranging while
            # this process exits so the port is free for the Open pass.
            args.extend(["start-then-exit", f"exit-after={self.EXIT_AFTER_SECONDS}"])
        self._py.setArguments(args)
        self._py.setWorkingDirectory(self._pnp)

        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        # Never pop a matplotlib window even though the script imports pyplot.
        env.insert("MPLBACKEND", "Agg")
        self._py.setProcessEnvironment(env)
        self._apply_no_console(self._py)

        # Redirect stdin to null device so the script's start_stop_listener() doesn't block
        self._py.setStandardInputFile(QProcess.nullDevice())

        self._py.readyReadStandardOutput.connect(self._on_py_stdout)
        self._py.readyReadStandardError.connect(self._on_py_stderr)
        self._py.started.connect(self._on_py_started)
        self._py.finished.connect(self._on_py_finished)
        self._py.errorOccurred.connect(self._on_py_error)

        self._running = True
        self._py.start()
        return True

    def _shutdown_viki(self) -> None:
        viki = self._viki
        self._viki = None
        # Mark the decoder as intentionally retired so its ``finished`` slot
        # does not report a spurious "decoder exited" fallback.
        self._use_viki = False
        if viki is None:
            return
        try:
            viki.closeWriteChannel()
        except Exception:
            pass
        if viki.state() != QProcess.NotRunning:
            if not viki.waitForFinished(1200):
                viki.terminate()
                viki.waitForFinished(800)
        viki.deleteLater()

    # ------------------------------------------------------------------
    # Python process signals
    # ------------------------------------------------------------------

    def _on_py_started(self) -> None:
        self.started.emit(self.role)

    def _on_py_stdout(self) -> None:
        if self._py is None:
            return
        data = bytes(self._py.readAllStandardOutput())
        if not data:
            return

        if self._use_viki and self._viki is not None and \
                self._viki.state() == QProcess.Running:
            # Forward the raw UCI lines straight into the decoder.
            self._viki.write(data)
            return

        self._py_buf += data.decode("utf-8", "replace")
        self._flush_py_lines()

    def _on_py_stderr(self) -> None:
        if self._py is None:
            return
        data = bytes(self._py.readAllStandardError())
        if not data:
            return
        # stderr is never piped through viki (matches the .bat behaviour).
        self._py_buf += data.decode("utf-8", "replace")
        self._flush_py_lines()

    def _flush_py_lines(self) -> None:
        if "\n" not in self._py_buf:
            return
        *lines, self._py_buf = self._py_buf.split("\n")
        block = _clean("\n".join(lines))
        if block:
            self.line_received.emit(self.role, block)

    def _on_py_error(self, error) -> None:
        # FailedToStart / Crashed / Timedout ...
        if error == QProcess.ProcessError.FailedToStart:
            self.failed.emit(
                self.role,
                "Python interpreter failed to start the ranging script.",
            )

    def _on_py_finished(self, exit_code: int, _status) -> None:
        # Flush any trailing partial line before announcing the stop.
        if self._py_buf:
            tail = _clean(self._py_buf)
            self._py_buf = ""
            if tail:
                self.line_received.emit(self.role, tail)

        self._shutdown_viki()
        was_running = self._running
        self._running = False
        py = self._py
        self._py = None
        if py is not None:
            py.deleteLater()
        if was_running:
            self.stopped.emit(self.role, int(exit_code))

    # ------------------------------------------------------------------
    # Decoder (viki) process signals
    # ------------------------------------------------------------------

    def _on_viki_stdout(self) -> None:
        if self._viki is None:
            return
        data = bytes(self._viki.readAllStandardOutput())
        if not data:
            return
        self._viki_buf += data.decode("utf-8", "replace")
        if "\n" not in self._viki_buf:
            return
        *lines, self._viki_buf = self._viki_buf.split("\n")
        block = _clean("\n".join(lines))
        if block:
            self.line_received.emit(self.role, block)

    def _on_viki_finished(self, _code: int, _status) -> None:
        # The decoder died mid-session: fall back to the raw python stream so
        # the user does not lose visibility.
        viki = self._viki
        self._viki = None
        if viki is not None:
            viki.deleteLater()
        if self._running and self._use_viki:
            self._use_viki = False
            self.line_received.emit(
                self.role, "(viki decoder exited - continuing with raw log)"
            )


def _clean(text: str) -> str:
    """Strip ANSI colours, normalise line endings, drop empty blocks."""
    text = strip_ansi(text).replace("\r\n", "\n").replace("\r", "\n")
    # Remove trailing blank lines but keep internal structure.
    return text.rstrip("\n")
