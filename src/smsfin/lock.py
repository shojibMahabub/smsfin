"""Single-instance lock so overlapping scheduled runs cannot double-send reports."""
from __future__ import annotations
import os
import time
from contextlib import contextmanager

class Busy(Exception):
    pass

@contextmanager
def single_instance(path, stale_after: int = 7200):
    """Hold `path` for the duration; a lock older than stale_after seconds is treated as left by a crash."""
    try:
        age = time.time() - os.path.getmtime(path)
        if age > stale_after:
            os.remove(path)
    except OSError:
        pass
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise Busy("another smsfin run is in progress") from None
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
