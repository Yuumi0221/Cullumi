from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import Any

# PyInstaller windowed builds start with SW_HIDE, and child processes inherit it.
# SW_SHOWNORMAL lets the system dialog actually appear.
_SW_SHOWNORMAL = 1
_DIALOG_LOCK = threading.Lock()


def _visible_window_startupinfo() -> subprocess.STARTUPINFO | None:
    if not hasattr(subprocess, "STARTUPINFO"):
        return None
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = _SW_SHOWNORMAL
    return startupinfo


def _foreground_dialog_script(body: str) -> str:
    # The page may be open in a browser, which is a different process and already
    # owns the foreground. An unowned dialog is created behind that window, so the
    # click looks like it did nothing. A topmost owner keeps the dialog in front.
    return (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$owner=New-Object System.Windows.Forms.Form;"
        "$owner.TopMost=$true;$owner.ShowInTaskbar=$false;"
        "$owner.FormBorderStyle='None';$owner.StartPosition='CenterScreen';"
        "$owner.Size=New-Object System.Drawing.Size(1,1);$owner.Opacity=0;"
        "$owner.Show();$owner.Activate();"
        f"try{{{body}}}finally{{$owner.Dispose()}}"
    )


def _run_powershell_dialog(script: str) -> str:
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
        capture_output=True,
        startupinfo=_visible_window_startupinfo(),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError("无法打开系统文件选择窗口")
    return result.stdout.decode("utf-8", errors="replace").strip().lstrip("\ufeff")


def _webview_dialog(kind: str, **options: Any) -> str | None:
    try:
        import webview

        if not webview.windows:
            return None
        window = webview.windows[0]
        if not window.events.shown.is_set():
            return None
        kinds = {
            "FOLDER": webview.FileDialog.FOLDER,
            "OPEN": webview.FileDialog.OPEN,
            "SAVE": webview.FileDialog.SAVE,
        }
        selected = window.create_file_dialog(kinds[kind], **options)
        if isinstance(selected, (list, tuple)):
            return str(selected[0]) if selected else ""
        return str(selected or "")
    except Exception:
        return None


def choose_directory(title: str) -> str:
    with _DIALOG_LOCK:
        selected = _webview_dialog("FOLDER")
        if selected is not None:
            return selected
        safe_title = title.replace("'", "''")
        return _run_powershell_dialog(
            _foreground_dialog_script(
                "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
                f"$d.Description='{safe_title}';"
                "if($d.ShowDialog($owner) -eq 'OK'){"
                "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();"
                "[Console]::Write($d.SelectedPath)}"
            )
        )


def choose_csv(title: str) -> str:
    with _DIALOG_LOCK:
        selected = _webview_dialog(
            "OPEN", allow_multiple=False, file_types=("CSV 文件 (*.csv)",)
        )
        if selected is not None:
            return selected
        safe_title = title.replace("'", "''")
        return _run_powershell_dialog(
            _foreground_dialog_script(
                "$d=New-Object System.Windows.Forms.OpenFileDialog;"
                f"$d.Title='{safe_title}';"
                "$d.Filter='CSV 文件 (*.csv)|*.csv|所有文件 (*.*)|*.*';"
                "if($d.ShowDialog($owner) -eq 'OK'){"
                "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();"
                "[Console]::Write($d.FileName)}"
            )
        )


def choose_save_csv(title: str, default_dir: Path, default_name: str) -> str:
    with _DIALOG_LOCK:
        selected = _webview_dialog(
            "SAVE",
            directory=str(default_dir),
            save_filename=default_name,
            file_types=("CSV 文件 (*.csv)",),
        )
        if selected is not None:
            return selected
        safe_title = title.replace("'", "''")
        safe_dir = str(default_dir).replace("'", "''")
        safe_name = default_name.replace("'", "''")
        return _run_powershell_dialog(
            _foreground_dialog_script(
                "$d=New-Object System.Windows.Forms.SaveFileDialog;"
                f"$d.Title='{safe_title}';$d.InitialDirectory='{safe_dir}';"
                f"$d.FileName='{safe_name}';"
                "$d.Filter='CSV 文件 (*.csv)|*.csv';$d.DefaultExt='csv';"
                "$d.AddExtension=$true;"
                "if($d.ShowDialog($owner) -eq 'OK'){"
                "[Console]::OutputEncoding=[Text.UTF8Encoding]::new();"
                "[Console]::Write($d.FileName)}"
            )
        )
