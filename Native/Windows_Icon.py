"""Write the Core Bot icon into a staged Windows executable."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import struct


ICON = 3
ICON_GROUP = 14
ELECTRON_ICON_GROUP = 1
ELECTRON_ICON_LANGUAGE = 1033
FIRST_ICON_ID = 1000


def icon_resources(data):
    reserved, kind, count = struct.unpack_from("<HHH", data)
    if (reserved, kind) != (0, 1) or not 1 <= count <= 16:
        raise ValueError("Expected a Windows ICO file")
    group = bytearray(data[:6])
    payloads = []
    entries_end = 6 + 16 * count
    for index in range(count):
        position = 6 + 16 * index
        length, offset = struct.unpack_from("<II", data, position + 8)
        if length == 0 or offset < entries_end or offset + length > len(data):
            raise ValueError("Invalid Windows icon image bounds")
        resource_id = FIRST_ICON_ID + index
        group.extend(data[position:position + 12])
        group.extend(struct.pack("<H", resource_id))
        payloads.append((ICON, resource_id, data[offset:offset + length]))
    return [*payloads, (ICON_GROUP, ELECTRON_ICON_GROUP, bytes(group))]


def set_executable_icon(executable, icon):
    resources = icon_resources(icon.read_bytes())
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    begin = kernel.BeginUpdateResourceW
    begin.argtypes = (wintypes.LPCWSTR, wintypes.BOOL)
    begin.restype = wintypes.HANDLE
    update = kernel.UpdateResourceW
    update.argtypes = (wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                       wintypes.WORD, ctypes.c_void_p, wintypes.DWORD)
    update.restype = wintypes.BOOL
    end = kernel.EndUpdateResourceW
    end.argtypes = (wintypes.HANDLE, wintypes.BOOL)
    end.restype = wintypes.BOOL

    handle = begin(str(executable), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        for kind, resource_id, payload in resources:
            buffer = ctypes.create_string_buffer(payload)
            if not update(handle, kind, resource_id, ELECTRON_ICON_LANGUAGE, buffer, len(payload)):
                raise ctypes.WinError(ctypes.get_last_error())
    except BaseException:
        end(handle, True)
        raise
    if not end(handle, False):
        raise ctypes.WinError(ctypes.get_last_error())
