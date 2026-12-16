from __future__ import annotations

import ctypes
from datetime import datetime
import faulthandler
import os
from pathlib import Path
import sys
import traceback

# Under pythonw.exe / .pyw on Windows, sys.stdout and sys.stderr are None.
# Redirect them to os.devnull so libraries expecting file-like streams never fail.
if sys.stdout is None:
    try:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass
if sys.stderr is None:
    try:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    except Exception:
        pass

_FAULT_LOG_HANDLE = None


def _show_native_error(title: str, message: str) -> None:
    """Display a native OS error dialog if startup fails before Qt is ready."""
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
        except Exception:
            pass


def _write_startup_crash(tb_text: str) -> Path:
    base_dir = Path(__file__).resolve().parent / "data"
    base_dir.mkdir(parents=True, exist_ok=True)
    log_path = base_dir / "crash_log.txt"
    try:
        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"\n=== Startup Crash at {datetime.now().isoformat()} ===\n{tb_text}\n")
    except Exception:
        pass
    return log_path


def _install_crash_handler(data_dir: Path) -> None:
    """Enable native faulthandler, Qt message logging, and global Python exception reporting."""
    global _FAULT_LOG_HANDLE
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir / "crash_log.txt"

    try:
        _FAULT_LOG_HANDLE = log_path.open("a", encoding="utf-8")
        faulthandler.enable(file=_FAULT_LOG_HANDLE, all_threads=True)
    except Exception:
        pass

    def _qt_message_handler(msg_type: QtMsgType, _context, message: str) -> None:
        if msg_type in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
            try:
                with log_path.open("a", encoding="utf-8") as f:
                    f.write(f"\n[Qt {msg_type.name} {datetime.now().isoformat()}] {message}\n")
            except Exception:
                pass

    qInstallMessageHandler(_qt_message_handler)

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return

        tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            with log_path.open("a", encoding="utf-8") as f:
                f.write(f"\n=== Crash at {datetime.now().isoformat()} ===\n{tb_text}\n")
        except Exception:
            pass

        if sys.stderr is not None:
            try:
                sys.stderr.write(tb_text + "\n")
            except Exception:
                pass

        if QApplication.instance() is not None:
            QMessageBox.critical(
                None,
                "Unexpected Application Error",
                f"An error occurred (details saved to data/crash_log.txt):\n\n{exc_type.__name__}: {exc_value}",
            )
        else:
            _show_native_error(
                "QuizMaster Pro - Startup Error",
                f"An error occurred (details saved to data/crash_log.txt):\n\n{exc_type.__name__}: {exc_value}",
            )

    sys.excepthook = _handle_exception


try:
    from PyQt6.QtCore import QtMsgType, qInstallMessageHandler
    from PyQt6.QtWidgets import QApplication, QMessageBox

    from app.storage.repository import QuizRepository
    from app.ui.icons import AppleProxyStyle, build_app_icon, ensure_ui_assets
    from app.ui.main_window import MainWindow
    from app.ui.widgets import ButtonHoverAnimator
except Exception as _import_exc:
    _tb = traceback.format_exc()
    _write_startup_crash(_tb)
    _show_native_error(
        "QuizMaster Pro - Startup Error",
        f"Failed to start QuizMaster Pro.\nEnsure PyQt6 is installed (pip install -r requirements.txt).\n\n{_import_exc}",
    )
    raise SystemExit(1)


def main() -> int:
    # Ensure Windows taskbar groups and displays our custom Apple-style app icon instead of Python's default
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("QuizMaster.Pro.Desktop.v31_6")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("QuizMaster Pro")
    app.setOrganizationName("QuizMaster")

    ensure_ui_assets()
    app.setStyle(AppleProxyStyle())
    app.setWindowIcon(build_app_icon())
    hover_animator = ButtonHoverAnimator(app)
    app.installEventFilter(hover_animator)

    repo = QuizRepository()
    _install_crash_handler(repo.base_dir)

    window = MainWindow(repo)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
