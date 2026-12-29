"""読書順を所有するのは親。初読側には任意の話数を選ぶ操作を渡さない。"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

from novel import Novel
from review_novel import reader_data


class ReviewStopped(RuntimeError):
    pass


def require(condition, reason: str) -> None:
    if not condition:
        raise ReviewStopped(reason)


class Reading:
    """一回のスナップショットを目次、本編、総評の順に一度だけ配信する。"""

    def __init__(self, novel: Novel, directory: Path, chunk_size: int = 12000):
        self.novel = novel
        self.directory = directory
        self.index = reader_data(novel)
        self.chunk_size = chunk_size
        require(chunk_size > 0, "分割単位が不正です")
        self.records: list[bytes] = []
        self.started = False

    def verify(self):
        for i, saved in enumerate(self.records):
            require(self.path(i).read_bytes() == saved, "確定済みの初読記録が変わりました")

    def path(self, i):
        return self.directory / f"{i:05d}.json"

    def _seal(self, label, response):
        require(isinstance(response, str) and response.strip(), "感想が空です")
        require(response.strip() != "受信", "受信確認だけでは感想を確定できません")
        self.verify()
        data = json.dumps({"order": len(self.records), "title": label,
                           "response": response}, ensure_ascii=False).encode("utf-8")
        with self.path(len(self.records)).open("xb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        self.records.append(data)
        self.verify()
        print(data.decode("utf-8"), flush=True)

    def run(self, ask: Callable[[dict], str]):
        require(not self.started, "中断したセッションは再利用できません")
        self.started = True
        self.directory.mkdir(parents=True, exist_ok=False)
        self._seal("目次", ask({"stage": "toc", **self.index}))
        for pos, entry in enumerate(self.index["toc"], 1):
            self.verify()
            chapter = reader_data(self.novel, pos)
            require(chapter["title"] == entry["title"], "目次と題名が一致しません")
            content = chapter["content"]
            require(content.strip(), "本文が空です")
            for start in range(0, len(content), self.chunk_size):
                end = start + self.chunk_size
                last = end >= len(content)
                reply = ask({"stage": "episode", "position": pos, "title": chapter["title"],
                             "content": content[start:end], "last": last})
                if not last:
                    require(reply.strip() == "受信", "分割本文の受信確認に失敗しました")
            self._seal(chapter["title"], reply)
        self.verify()
        self._seal("読了総評", ask({"stage": "finish"}))
