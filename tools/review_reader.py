"""初読専用の短命な App Server。標準出力は親が読む記録に限定する。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import threading
import tomllib
from uuid import uuid4

from reader_wsl import isolated, setup
from review_novel import PRIVATE, load_work
from review_session import Reading, ReviewStopped, require


ROOT = Path(__file__).resolve().parents[1]
MODEL = "gpt-6.3-astra"


class Reader:
    def __init__(self, proc):
        self.proc = proc
        self.seq = 0
        self.thread = None

    def _send(self, method, params, ident=None):
        message = {"method": method, "params": params}
        if ident is not None:
            message["id"] = ident
        self.proc.stdin.write(json.dumps(message).encode("ascii") + b"\n")
        self.proc.stdin.flush()

    def _receive(self):
        line = self.proc.stdout.readline()
        require(line, "Codex との接続が切れました")
        msg = json.loads(line)
        require(not ("method" in msg and "id" in msg), "初読側からの操作要求を拒否しました")
        method = msg.get("method")
        if method in ("item/started", "item/completed"):
            params = msg["params"]
            require(params["threadId"] == self.thread, "別スレッドの応答です")
            kind = params["item"]["type"]
            require(kind in ("userMessage", "agentMessage", "reasoning"),
                    "ツール実行または履歴の圧縮を検出しました")
        require(method not in ("thread/compacted", "thread/closed", "error"),
                "初読の会話を継続できません")
        return msg

    def _request(self, method, **params):
        self.seq += 1
        self._send(method, params, self.seq)
        while True:
            msg = self._receive()
            if msg.get("id") == self.seq:
                require("result" in msg, f"Codex が {method} を拒否しました")
                return msg["result"]
            require(msg.get("method") not in ("turn/completed", "item/completed"),
                    "応答の順序が異常です")

    def _check(self):
        rate = self._request("account/rateLimits/read")["rateLimits"]
        require(rate.get("limitId") == "codex" and
                all(rate[key]["usedPercent"] < 95 for key in ("primary", "secondary"))
                and rate["credits"]["hasCredits"] is False,
                "利用枠不足または追加クレジットあり。次の配信を停止しました")
        servers = self._request("mcpServerStatus/list", limit=100)
        require(servers["data"] == [] and not servers.get("nextCursor"), "MCP 接続があります")
        cfg = self._request("config/read", includeLayers=False)["config"]
        require(cfg["default_permissions"] == "reader" and cfg["approval_policy"] == "never"
                and cfg["web_search"] == "disabled", "初読の権限設定が一致しません")
        for feature in ("shell_tool", "apps", "plugins", "view_image", "memories",
                        "code_mode_host", "request_permissions_tool", "image_generation"):
            require(cfg["features"].get(feature) is False, f"{feature} の停止を確認できません")

    def start(self, instructions):
        require(self.thread is None, "初読の再起動を拒否しました")
        self._request("initialize", clientInfo={"name": "novel_reader", "version": "1"})
        self._send("initialized", {})
        account = self._request("account/read", refreshToken=False)["account"] or {}
        require(account.get("type") == "chatgpt" and account.get("planType") == "plus",
                "ChatGPT Plus のログインを確認できません")
        self._check()
        thread = self._request("thread/start", model=MODEL, ephemeral=True,
                               approvalPolicy="never", cwd="/work",
                               developerInstructions=instructions)
        require(thread["modelProvider"] == "openai" and thread["approvalPolicy"] == "never"
                and thread["sandbox"]["type"] == "readOnly", "初読スレッドの設定が不正です")
        self.thread = thread["thread"]["id"]
        require(self.thread, "初読スレッドがありません")

    def ask(self, payload):
        require(self.thread, "隔離確認前の配信を拒否しました")
        self._check()
        text = json.dumps(payload, ensure_ascii=False)
        result = self._request("turn/start", threadId=self.thread, effort="low",
                               input=[{"type": "text", "text": text}])
        turn_id = result["turn"]["id"]
        replies = []
        while True:
            msg = self._receive()
            method = msg.get("method")
            params = msg.get("params", {})
            if method == "item/completed":
                require(params["turnId"] == turn_id, "異なる配信への応答です")
                item = params["item"]
                if item["type"] == "agentMessage" and item.get("phase") != "commentary":
                    replies.append(item["text"])
            if method == "turn/completed":
                turn = params["turn"]
                require(params["threadId"] == self.thread and turn["id"] == turn_id
                        and turn["status"] == "completed" and len(replies) == 1,
                        "初読の応答を確定できません")
                return replies[0]


def bounded(proc, operation, *args):
    timer = threading.Timer(240, proc.kill)
    timer.start()
    try:
        return operation(*args)
    finally:
        timer.cancel()


def review(private, slug, directory):
    role = ROOT / ".codex" / "agents" / "first-reader.toml"
    instructions = tomllib.loads(role.read_text(encoding="utf-8"))["developer_instructions"]
    reading = Reading(load_work(private, slug), directory)
    with isolated() as proc:
        reader = Reader(proc)
        bounded(proc, reader.start, instructions)
        reading.run(lambda data: bounded(proc, reader.ask, data))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("install", help="Ubuntu のユーザーキャッシュに固定版を展開")
    commands.add_parser("check", help="ログイン不要の隔離試験")
    commands.add_parser("run", help="初読を開始").add_argument("slug")
    args = parser.parse_args()
    try:
        if args.mode == "run":
            directory = ROOT / ".work" / "reviews" / uuid4().hex
            print(f"初読記録 {directory}", flush=True)
            review(PRIVATE, args.slug, directory)
            print("初読完了")
        else:
            setup(args.mode)
    except ReviewStopped as exc:
        parser.exit(1, f"初読停止　{exc}\n")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        # Never echo raw RPC responses, authentication data or child process arguments.
        parser.exit(1, f"初読停止　{type(exc).__name__}。入力と WSL の起動条件を確認してください。\n")


if __name__ == "__main__":
    main()
