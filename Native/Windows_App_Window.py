"""Reuse the installed Core Bot web app window on Windows."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import os
import re
import time
from uuid import UUID


class PropertyKey(ctypes.Structure):
    _fields_ = [("fmtid", ctypes.c_ubyte * 16), ("pid", wintypes.DWORD)]


class PropVariant(ctypes.Structure):
    _fields_ = [
        ("vt", wintypes.USHORT),
        ("reserved", wintypes.USHORT * 3),
        ("value", ctypes.c_void_p * 2),
    ]


def _app_user_model_id(hwnd, shell, ole):
    iid = (ctypes.c_ubyte * 16).from_buffer_copy(UUID("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99").bytes_le)
    key = PropertyKey((ctypes.c_ubyte * 16).from_buffer_copy(UUID("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3").bytes_le), 5)
    store = ctypes.c_void_p()
    shell.SHGetPropertyStoreForWindow.argtypes = (wintypes.HWND, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
    if shell.SHGetPropertyStoreForWindow(hwnd, iid, ctypes.byref(store)) < 0:
        return None

    table = ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(table[2])
    get_value = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(PropertyKey), ctypes.POINTER(PropVariant)
    )(table[5])
    value = PropVariant()
    try:
        if get_value(store, ctypes.byref(key), ctypes.byref(value)) >= 0 and value.vt == 31 and value.value[0]:
            return ctypes.wstring_at(value.value[0])
        return None
    finally:
        ole.PropVariantClear(ctypes.byref(value))
        release(store)


def _process_image(pid, kernel):
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    )
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        image = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(image))
        if kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(size)):
            return image.value
        return None
    finally:
        kernel.CloseHandle(handle)


def _matches_app(image, app_user_model_id, brave, registered_id):
    return (
        bool(image) and os.path.normcase(image) == os.path.normcase(os.fspath(brave))
        and app_user_model_id == registered_id
    )


def workspace_windows(brave, registered_id):
    """Return visible top level Windows handles for this registered Brave app."""
    if not re.fullmatch(r"Brave\._crx_[a-p]{1,32}", registered_id):
        raise ValueError("Invalid registered Brave AppUserModelID")

    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    shell = ctypes.WinDLL("shell32")
    ole = ctypes.WinDLL("ole32")
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = (callback, wintypes.LPARAM)
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    images = {}
    windows = []

    @callback
    def collect(hwnd, _):
        if not user.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in images:
            images[pid.value] = _process_image(pid.value, kernel)
        image = images[pid.value]
        if image and os.path.normcase(image) == os.path.normcase(os.fspath(brave)):
            if _matches_app(image, _app_user_model_id(hwnd, shell, ole), brave, registered_id):
                windows.append(hwnd)
        return True

    initialized = ole.CoInitializeEx(None, 2)
    try:
        if not user.EnumWindows(collect, 0):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        if initialized >= 0:
            ole.CoUninitialize()
    return windows


@contextmanager
def _activation_lock(app_id):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = kernel.CreateMutexW(None, False, f"Local\\PurpleIndustries.CoreBot.Window.{app_id}")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    acquired = False
    try:
        status = kernel.WaitForSingleObject(handle, 12_000)
        if status not in (0, 0x80, 0x102):  # acquired, abandoned, timed out
            raise ctypes.WinError(ctypes.get_last_error())
        acquired = status in (0, 0x80)
        yield acquired
    finally:
        if acquired:
            kernel.ReleaseMutex(handle)
        kernel.CloseHandle(handle)


def _focus(hwnd):
    user = ctypes.WinDLL("user32")
    user.IsIconic.argtypes = (wintypes.HWND,)
    user.ShowWindowAsync.argtypes = (wintypes.HWND, ctypes.c_int)
    user.SetForegroundWindow.argtypes = (wintypes.HWND,)
    if user.IsIconic(hwnd):
        user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
    user.SetForegroundWindow(hwnd)


def open_or_reuse(brave, app_id, registered_id, launch, *, focus=True):
    """Serialize workspace launches and wait for a new window to register before releasing the lock."""
    if not re.fullmatch("[a-p]{32}", app_id):
        raise ValueError("Invalid Brave app identifier")
    with _activation_lock(app_id) as acquired:
        if not acquired:
            return "launch in progress"
        windows = workspace_windows(brave, registered_id)
        if windows:
            if focus:
                _focus(windows[0])
            return "reused existing window"
        launch(["--profile-directory=Default", f"--app-id={app_id}"])
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if workspace_windows(brave, registered_id):
                return "opened workspace window"
            time.sleep(0.2)
        return "window registration unconfirmed"
