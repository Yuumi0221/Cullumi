from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from cullumi.native_dialogs import choose_csv, choose_directory, choose_save_csv


def _completed(stdout: bytes, returncode: int = 0) -> subprocess.CompletedProcess[bytes]:
    return subprocess.CompletedProcess(
        args=["powershell.exe"], returncode=returncode, stdout=stdout, stderr=b""
    )


class NativeDialogTests(unittest.TestCase):
    def test_browser_fallback_shows_folder_dialog_in_front(self):
        with (
            mock.patch("cullumi.native_dialogs._webview_dialog", return_value=None),
            mock.patch("cullumi.native_dialogs.subprocess.run") as run,
        ):
            run.return_value = _completed("D:\\照片".encode())
            selected = choose_directory("从文件夹导入")

        self.assertEqual(selected, "D:\\照片")
        script = run.call_args.args[0][-1]
        self.assertIn("$owner.TopMost=$true", script)
        self.assertIn("$d.ShowDialog($owner)", script)
        self.assertIn("从文件夹导入", script)
        startupinfo = run.call_args.kwargs["startupinfo"]
        self.assertIsNotNone(startupinfo)
        self.assertTrue(startupinfo.dwFlags & subprocess.STARTF_USESHOWWINDOW)
        self.assertEqual(startupinfo.wShowWindow, 1)
        self.assertEqual(
            run.call_args.kwargs["creationflags"], subprocess.CREATE_NO_WINDOW
        )

    def test_dialog_title_quotes_are_escaped(self):
        with (
            mock.patch("cullumi.native_dialogs._webview_dialog", return_value=None),
            mock.patch("cullumi.native_dialogs.subprocess.run") as run,
        ):
            run.return_value = _completed(b"")
            self.assertEqual(choose_directory("O'Brien"), "")

        self.assertIn("O''Brien", run.call_args.args[0][-1])

    def test_cancelled_dialog_returns_empty_path(self):
        with (
            mock.patch("cullumi.native_dialogs._webview_dialog", return_value=None),
            mock.patch("cullumi.native_dialogs.subprocess.run") as run,
        ):
            run.return_value = _completed(b" \n")
            self.assertEqual(choose_csv("选择筛选结果 CSV"), "")

    def test_powershell_failure_is_reported(self):
        with (
            mock.patch("cullumi.native_dialogs._webview_dialog", return_value=None),
            mock.patch("cullumi.native_dialogs.subprocess.run") as run,
        ):
            run.return_value = _completed(b"", returncode=1)
            with self.assertRaisesRegex(RuntimeError, "无法打开系统文件选择窗口"):
                choose_save_csv("保存筛选结果 CSV", Path("D:/相册"), "结果.csv")

        script = run.call_args.args[0][-1]
        self.assertIn("ShowDialog($owner)", script)
        self.assertIn("结果.csv", script)

    def test_open_native_window_uses_webview_dialog(self):
        window = mock.Mock()
        window.events.shown.is_set.return_value = True
        window.create_file_dialog.return_value = (r"D:\photos",)
        webview = mock.Mock()
        webview.windows = [window]
        webview.FileDialog.FOLDER = 20
        with (
            mock.patch.dict(sys.modules, {"webview": webview}),
            mock.patch("cullumi.native_dialogs.subprocess.run") as run,
        ):
            self.assertEqual(choose_directory("从文件夹导入"), r"D:\photos")

        window.create_file_dialog.assert_called_once()
        run.assert_not_called()

    def test_unshown_webview_window_uses_system_dialog(self):
        window = mock.Mock()
        window.events.shown.is_set.return_value = False
        webview = mock.Mock()
        webview.windows = [window]
        with (
            mock.patch.dict(sys.modules, {"webview": webview}),
            mock.patch("cullumi.native_dialogs.subprocess.run") as run,
        ):
            run.return_value = _completed(b"")
            self.assertEqual(choose_directory("从文件夹导入"), "")

        window.create_file_dialog.assert_not_called()
        run.assert_called_once()
