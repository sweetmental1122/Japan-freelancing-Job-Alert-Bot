"""二重起動の防止。

画面に出ないバックグラウンド常駐なので、うっかり2回起動しても気づけない。
2つ動くと同じ案件を2回通知してしまうため、起動時にロックを取る。
"""

from __future__ import annotations

import os
from pathlib import Path

#: Windows の名前付きミューテックス名 / POSIX のロックファイル名
MUTEX_NAME = "Global\\LancersBotSingleInstance"
LOCK_FILENAME = "lancers_bot.lock"

_handle = None  # ロックを保持し続けるための参照（GCされると解放されてしまう）


def acquire(lock_dir: Path) -> bool:
    """ロックを取得できたら True、既に別のプロセスが動いていたら False。"""
    global _handle

    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            _handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
            ERROR_ALREADY_EXISTS = 183
            return kernel32.GetLastError() != ERROR_ALREADY_EXISTS
        except Exception:
            return True  # 判定できないときは起動を妨げない

    try:
        import fcntl
    except ImportError:
        return True  # 判定できないときは起動を妨げない

    lock_dir.mkdir(parents=True, exist_ok=True)
    try:
        _handle = open(lock_dir / LOCK_FILENAME, "w")
        fcntl.flock(_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False  # 他のプロセスがロック中
    except OSError:
        return True
    _handle.write(str(os.getpid()))
    _handle.flush()
    return True
