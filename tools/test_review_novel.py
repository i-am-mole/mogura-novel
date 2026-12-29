import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest

from review_novel import load_work, materials, reader_data


class TestReviewNovel(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name) / "-book"
        self.work.mkdir()
        (self.work / "index.md").write_text(
            "# title\n作品\n# tags\n- 短編\n# status\n連載中\n# outline\n概要\n"
            "# chapters\n前: 100\n後: 500\n", encoding="utf-8"
        )
        self.story("z", 10, "冒頭", "現在の本文")
        self.story("a", 400, "結末", "未来の本文")
        for name in ("-draft.md", "_memo.md"):
            (self.work / name).write_text("対象外", encoding="utf-8")

    def story(self, slug, number, title, content):
        (self.work / f"{slug}.md").write_text(
            f"# title\n{title}\n# number\n{number}\n# content\n{content}\n",
            encoding="utf-8",
        )

    def load(self):
        return load_work(self.work.parent, self.work.name)

    def test_order_and_visibility(self):
        novel = self.load()
        self.assertEqual(materials(novel), {"material": None})
        toc = reader_data(novel)
        self.assertEqual(toc["toc"], [
            {"chapter": "前", "title": "冒頭"},
            {"chapter": "後", "title": "結末"},
        ])
        self.assertEqual(set(toc), {"title", "tags", "status", "outline", "toc"})
        self.assertNotIn("本文", json.dumps(toc, ensure_ascii=False))
        self.assertEqual(reader_data(novel, 1), {"title": "冒頭", "content": "現在の本文"})
        self.assertEqual(reader_data(novel, 2)["content"], "未来の本文")
        for pos in (-1, 0, 3):
            with self.assertRaises(ValueError):
                reader_data(novel, pos)

    def test_both_publication_modes_keep_material_out_of_reading(self):
        expected = reader_data(self.load())
        for slug in ("settei", "-settei"):
            with self.subTest(slug=slug):
                self.story(slug, 20, "秘密", "設定本文")
                novel = self.load()
                self.assertEqual(reader_data(novel), expected)
                self.assertEqual(reader_data(novel, 2)["title"], "結末")
                self.assertEqual(materials(novel)["material"]["content"], "設定本文")
                (self.work / f"{slug}.md").unlink()

    def test_invalid_private_material_only_affects_materials(self):
        (self.work / "-settei.md").write_text("未完成", encoding="utf-8")
        self.assertEqual(len(reader_data(self.load())["toc"]), 2)
        with self.assertRaisesRegex(ValueError, "-settei.md"):
            materials(self.load())

    def test_ambiguous_material(self):
        for slug in ("settei", "-settei"):
            self.story(slug, 0, "設定", "資料")
        with self.assertRaisesRegex(ValueError, "両方"):
            materials(self.load())

    def test_flat_public_work(self):
        (self.work / "index.md").write_text(
            "# title\n作品\n# tags\n- 短編\n# status\n完結済\n# outline\n概要\n",
            encoding="utf-8",
        )
        self.work.rename(self.work.parent / "book")
        novel = load_work(self.work.parent, "book")
        self.assertIsNone(reader_data(novel)["toc"][0]["chapter"])

    def test_invalid_work_and_duplicate_numbers(self):
        with self.assertRaises(ValueError):
            load_work(self.work.parent, "../-book")
        self.story("other", 10, "重複", "本文")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.load()

    def test_no_main_story(self):
        for name in ("a.md", "z.md"):
            (self.work / name).unlink()
        self.story("settei", 0, "設定", "資料")
        with self.assertRaisesRegex(ValueError, "本編"):
            reader_data(self.load())

    def test_reader_configuration(self):
        agents = Path(__file__).resolve().parents[1] / ".codex" / "agents"
        configs = [tomllib.loads(p.read_text(encoding="utf-8")) for p in agents.glob("*.toml")]
        roles = {config["name"]: config for config in configs}
        self.assertTrue({"first_reader", "story_editor", "proofreader"} <= roles.keys())
        reader = roles["first_reader"]
        for key in ("shell_tool", "apps", "plugins", "memories", "request_permissions_tool"):
            self.assertIs(reader["features"][key], False)
        self.assertIs(reader["skills"]["include_instructions"], False)
