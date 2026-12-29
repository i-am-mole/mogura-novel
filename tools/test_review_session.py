from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from review_novel import load_work
from review_reader import Reader
from review_session import Reading, ReviewStopped


class TestReading(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = self.root / "-demo"
        self.book.mkdir()
        (self.book / "index.md").write_text(
            "# title\n試験\n# tags\n- 短編\n# status\n連載中\n# outline\n窓辺の話\n",
            encoding="utf-8")
        self.story("a", 400, "最後", "未読の結末")
        self.story("z", 10, "最初", "前半後半")
        self.story("-draft", 12, "草稿", "秘密")
        self.story("_memo", 13, "メモ", "秘密")
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def story(self, name, number, title, text):
        (self.book / f"{name}.md").write_text(
            f"# title\n{title}\n# number\n{number}\n# content\n{text}\n", encoding="utf-8")

    def session(self, **kw):
        return Reading(load_work(self.root, "-demo"), self.root / "records", **kw)

    def test_material_alias_is_rejected(self):
        self.story("-settei", 1, "設定", "秘密")
        alias = self.book / "alias.md"
        try:
            alias.hardlink_to(self.book / "-settei.md")
        except PermissionError:
            # Windows の制限環境でもリンク数による停止判定を検査する。
            self.story("alias", 1, "設定", "秘密")
            stat = Path.stat

            def linked(path, *args, **kwargs):
                if path == alias and kwargs.get("follow_symlinks", True):
                    return SimpleNamespace(st_nlink=2)
                return stat(path, *args, **kwargs)

            self.enterContext(patch.object(Path, "stat", linked))
        with self.assertRaisesRegex(ValueError, "リンク"):
            self.session()

    def test_order_and_seal(self):
        for mode in ("settei", "-settei"):
            with self.subTest(mode=mode):
                self.story(mode, 30, "資料", "秘密")
                session = self.session()
                session.directory = self.root / mode
                messages = []

                def ask(data):
                    self.assertEqual(len(list(session.directory.glob("*.json"))), len(messages))
                    messages.append(data)
                    return f"  初読{len(messages)}\n"

                session.run(ask)
                self.assertEqual([m["stage"] for m in messages], ["toc", "episode", "episode", "finish"])
                self.assertEqual(messages[0]["outline"], "窓辺の話")
                self.assertEqual([e["title"] for e in messages[0]["toc"]], ["最初", "最後"])
                self.assertNotIn("秘密", str(messages))
                self.assertNotIn("未読の結末", str(messages[:2]))
                self.assertEqual(messages[2]["content"], "未読の結末")
                self.assertEqual(json.loads(session.path(1).read_bytes())["response"], "  初読2\n")
                with self.assertRaises(ReviewStopped):
                    session.run(ask)
                (self.book / f"{mode}.md").unlink()

    def test_split_episode(self):
        received = []

        def ask(data):
            if data["stage"] == "episode":
                received.append(data["content"])
                if not data["last"]:
                    return "受信"
            return "感想"

        session = self.session(chunk_size=2)
        session.run(ask)
        self.assertEqual("".join(received), "前半後半未読の結末")
        self.assertEqual(len(session.records), 4)

    def test_ack_cannot_unlock_first_episode(self):
        session = self.session()
        with self.assertRaisesRegex(ReviewStopped, "受信確認"):
            session.run(lambda data: "受信" if data["stage"] == "toc" else self.fail("本文を配信"))
        self.assertFalse(session.path(0).exists())

    def test_bad_ack_stops(self):
        session = self.session(chunk_size=2)
        with self.assertRaises(ReviewStopped):
            session.run(lambda data: "感想")
        self.assertEqual(len(session.records), 1)

    def test_stop_on_blank_or_lost_session(self):
        session = self.session()
        calls = []

        def ask(data):
            calls.append(data["stage"])
            return "予想" if len(calls) == 1 else "  "

        with self.assertRaises(ReviewStopped):
            session.run(ask)
        self.assertEqual(calls, ["toc", "episode"])
        self.assertFalse(session.path(1).exists())
        with self.assertRaises(ReviewStopped):
            session.run(ask)

    def test_changed_record_stops_before_next_episode(self):
        session = self.session()

        def ask(data):
            if data["stage"] == "episode":
                session.path(0).write_bytes(b"changed")
            return "感想"

        with self.assertRaisesRegex(ReviewStopped, "変わり"):
            session.run(ask)
        self.assertFalse(session.path(1).exists())

    def test_never_overwrites_a_record(self):
        session = self.session()
        session.directory.mkdir()
        session.path(0).write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            session.run(lambda _: self.fail("既存セッションに配信"))
        self.assertEqual(session.path(0).read_bytes(), b"original")


class TestReader(unittest.TestCase):
    def test_reject_unexpected_events(self):
        for message in [
            {"id": 1, "method": "item/tool/call"},
            {"method": "item/started", "params": {"threadId": "t", "item": {"type": "commandExecution"}}},
            {"method": "thread/compacted"},
            {"method": "item/completed", "params": {"threadId": "other", "item": {"type": "agentMessage"}}},
            {"method": "error"},
        ]:
            reader = Reader(SimpleNamespace(stdout=BytesIO(json.dumps(message).encode())))
            reader.thread = "t"
            with self.assertRaises(ReviewStopped):
                reader._receive()

    def test_limits_mcp_and_permissions(self):
        for mode in ("low", "paid", "mcp", "search"):
            reader = Reader(None)
            rate = {"limitId": "codex", "primary": {"usedPercent": 96 if mode == "low" else 10},
                    "secondary": {"usedPercent": 20}, "credits": {"hasCredits": mode == "paid"}}
            results = iter([{"rateLimits": rate}, {"data": [1] if mode == "mcp" else []},
                            {"config": {"default_permissions": "reader", "approval_policy": "never",
                                        "web_search": "live"}}])
            reader._request = lambda *a, **kw: next(results)
            with self.assertRaises(ReviewStopped):
                reader._check()
