"""
file_lock.py — File locking cross-platform
==========================================
Provee un context manager que adquiere un lock de archivo de forma segura
en Windows (msvcrt.locking) y Linux/Mac (fcntl.flock).

Uso:
    from core.file_lock import file_lock

    with file_lock("mi_recurso") as acquired:
        if acquired:
            # operar sobre el recurso compartido
            ...
"""

import sys
import time
from contextlib import contextmanager
from pathlib import Path

# Importar desde config para usar el LOCK_DIR correcto
# Se hace lazy para evitar circular imports desde otros modulos de core
def _get_lock_dir() -> Path:
    try:
        from config import LOCK_DIR
        return LOCK_DIR
    except ImportError:
        return Path.home() / ".motor_inteligente" / "locks"


@contextmanager
def file_lock(name: str, timeout: float = 5.0):
    """
    Lock de archivo cross-platform con timeout y retry loop.

    Args:
        name:    Nombre logico del lock (sin extension).
        timeout: Segundos maximos de espera antes de rendirse.

    Yields:
        acquired (bool): True si se obtuvo el lock, False si expiro el timeout.
    """
    lock_dir = _get_lock_dir()
    lock_dir.mkdir(parents=True, exist_ok=True)
    lockfile = lock_dir / f"{name}.lock"
    fd = None
    acquired = False

    try:
        fd = open(lockfile, "w")
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    msvcrt.locking(fd.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except (OSError, IOError):
                time.sleep(0.05)

        yield acquired

    finally:
        if fd:
            try:
                if acquired:
                    if sys.platform == "win32":
                        import msvcrt
                        msvcrt.locking(fd.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd.fileno(), fcntl.LOCK_UN)
            except (OSError, IOError):
                pass
            fd.close()
