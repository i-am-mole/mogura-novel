"""Windows 側の親から、隔離した WSL 内の Codex だけを起動する。"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import struct
import subprocess
import threading

from review_session import ReviewStopped, require


SCRIPTS = Path(__file__).resolve().parent / "reader"


def socket_filter() -> str:
    # seccomp_data: nr, arch, instruction_pointer, args[6] (linux x86_64).
    # Reject other ABIs and x32. Allow socket() only for UNIX, INET, INET6,
    # and NETLINK_ROUTE (required to set up the nested loopback interface).
    load, eq, ge, ret = 0x20, 0x15, 0x35, 0x06
    allow, eperm = 0x7fff0000, 0x50001
    program = [
        (load, 0, 0, 4), (eq, 1, 0, 0xc000003e), (ret, 0, 0, eperm),
        (load, 0, 0, 0), (ge, 9, 0, 0x40000000), (eq, 0, 7, 41),
        (load, 0, 0, 16),
        (eq, 5, 0, 1), (eq, 4, 0, 2), (eq, 3, 0, 10),
        (eq, 0, 3, 16), (load, 0, 0, 32), (eq, 0, 1, 0),
        (ret, 0, 0, allow), (ret, 0, 0, eperm),
    ]
    code = b"".join(struct.pack("<HBBI", *row) for row in program)
    return base64.b64encode(code).decode("ascii")


def command(mode):
    def script(name):
        return (SCRIPTS / name).read_text(encoding="utf-8")

    require(mode in ("install", "check", "run"), "起動モードが不正です")
    return ["wsl.exe", "-d", "Ubuntu", "--cd", "/tmp", "--exec", "/bin/bash",
            "--noprofile", "--norc", "-c", script("launch.sh"), "reader", mode,
            socket_filter(), script("relay.pl"), script("inside.sh")]


def environment():
    return dict(os.environ, WSLENV="", BASH_ENV="")


def setup(mode):
    require(mode in ("install", "check"), "認証を伴う実行はできません")
    subprocess.run(command(mode), env=environment(), check=True,
                   stdin=subprocess.DEVNULL, timeout=1800 if mode == "install" else 60)


@contextmanager
def isolated():
    # Never put a credential in argv, diagnostics, a Windows temp file or a bind mount.
    cache = Path.home() / ".codex" / "auth.json"
    require(cache.is_file() and not cache.is_symlink(), "Windows の Codex ログインが必要です")
    proc = subprocess.Popen(command("run"), env=environment(),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    timer = threading.Timer(60, proc.kill)
    timer.start()
    try:
        require(proc.stdout.readline().strip() == b"READER_READY",
                "隔離検査に失敗しました。check で起動条件を確認してください")
        timer.cancel()
        with cache.open("rb") as source:
            credential = source.read(1024 * 1024)
        require(0 < len(credential) < 1024 * 1024, "認証キャッシュが不正です")
        auth = json.loads(credential)
        require(isinstance(auth, dict) and auth.get("tokens") and not auth.get("OPENAI_API_KEY"),
                "ChatGPT 専用の認証キャッシュが必要です")
        del auth
        proc.stdin.write(f"{len(credential)}\n".encode("ascii"))
        proc.stdin.write(credential)
        proc.stdin.flush()
        del credential
        yield proc
    finally:
        timer.cancel()
        try:
            proc.stdin.close()
            proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
            proc.wait()
        proc.stdout.close()
    if proc.returncode:
        raise ReviewStopped("WSL の終了処理に失敗しました")
