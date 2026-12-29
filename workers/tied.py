"""Programs that end together with the one that started them, also when it crashes or is stopped the hard way.
Once a language model stayed behind and kept 6 GB of the graphics card, and the next stream spoke 38 seconds late."""
import ctypes
import os

_job = None


def tied(process):
    """Ties a subprocess.Popen to this program. What it starts itself is tied, too."""
    global _job
    if os.name != "nt":
        return process
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("a", w.LARGE_INTEGER), ("b", w.LARGE_INTEGER), ("flags", w.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Limits(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_ulonglong * 6), ("memory", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = w.HANDLE, [w.LPVOID, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    if _job is None:
        _job = k.CreateJobObjectW(None, None)  # Windows closes it when this program ends, and that ends everything in it
        limits = Limits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(_job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    k.AssignProcessToJobObject(_job, int(process._handle))
    return process
