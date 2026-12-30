from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import tkinter as tk

from editor.app import NovelEditorApp
from editor.document import RoundTripDocument
from editor.repository import Repository
from editor.widgets import LineNumbers, PairListEditor


class TestEditorInteractions(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        self.app = NovelEditorApp(self.root)
        self.app.window.withdraw()

    def tearDown(self):
        self.app.preview.close()
        self.app.window.update_idletasks()
        self.app.window.destroy()

    def test_rename_work_toggles_publication_and_keeps_selection(self):
        with TemporaryDirectory() as tmp, patch.object(self.app.preview, "build") as build:
            repo = self.app.repo = Repository(Path(tmp))
            repo.private.mkdir()
            doc = repo.new_work_document(
                "-book", title="作品", tags="- タグ", status="連載中", outline="概要"
            )
            doc.save(repo.state, updates={})
            self.app.refresh_tree(("work", "-book"))
            self.app.window.update()
            for slug, page in [("book", "book/index.html"), ("-book", "index.html")]:
                with patch("editor.app.simpledialog.askstring", return_value=slug):
                    self.app.rename_selected()
                self.app.window.update()
                self.assertEqual(self.app.tree.selection(), (f"work:{slug}",))
                self.assertEqual(self.app.current_doc.path, repo.private / slug / "index.md")
                build.assert_called_with(page, open_when_ready=True)

    def test_body_numbers_follow_newlines_wrapping_and_scroll(self):
        self.app.open_ref(
            ("story", "propeht-philina", "girl-who-was-expected-to-make-miracle")
        )
        body = self.app.field_widgets["content"]
        gutter = next(w for w in body.master.winfo_children() if isinstance(w, LineNumbers))
        self.app.window.attributes("-alpha", 0)
        self.app.window.deiconify()

        def numbers():
            self.app.window.update()
            return [int(gutter.itemcget(i, "text")) for i in gutter.find_all()]

        body.delete("1.0", "end")
        self.assertEqual(numbers(), [1])
        body.insert("1.0", "あ" * 250 + "\n\n本文\n")
        self.assertEqual(numbers(), [1, 2, 3, 4])
        self.assertGreater(body.dlineinfo("2.0")[1], 2 * body.dlineinfo("1.0")[3])
        body.insert("end", "本文\n" * 300)
        self.app.window.update()
        body.yview_scroll(1, "units")
        self.assertEqual(numbers()[0], 2)
        body.yview_moveto(1)
        self.assertEqual(numbers()[-1], 304)

    def test_save_preserves_story_view_and_cursor_after_tree_events(self):
        with TemporaryDirectory() as tmp, patch.object(self.app.preview, "build"):
            repo = self.app.repo = Repository(Path(tmp))
            repo.private.mkdir()
            repo.new_work_document(
                "book", title="作品", tags="- タグ", status="連載中", outline="概要"
            ).save(repo.state, updates={})
            doc = repo.new_story_document(
                "book", "one", title="第一話", number="1", content="本文\n" * 300
            )
            doc.save(repo.state, updates={})
            self.app.refresh_tree(("story", "book", "one"))
            self.app.window.attributes("-alpha", 0)
            self.app.window.deiconify()
            self.app.window.update()
            body = self.app.field_widgets["content"]
            body.insert("end", "追記")
            body.mark_set("insert", "end-2c")
            body.yview_moveto(1)
            self.app.window.update()
            view, cursor = body.yview(), body.index("insert")
            self.assertGreater(view[0], 0)
            for _ in range(2):
                self.assertTrue(self.app.save_current())
                self.app.window.update()
                self.assertIs(self.app.field_widgets["content"], body)
                self.assertEqual(body.yview(), view)
                self.assertEqual(body.index("insert"), cursor)
                self.assertFalse(self.app.is_dirty())
            self.assertIn("追記", doc.path.read_text(encoding="utf-8"))

    def test_save_rejects_h1_without_losing_draft_or_overwriting_file(self):
        with TemporaryDirectory(dir=self.app.repo.root / ".novel-editor") as tmp:
            path = Path(tmp) / "-settei.md"
            original = "# title\n設定\n# number\n0\n# content\n元の本文\n".encode()
            path.write_bytes(original)
            with patch.object(self.app.repo, "load_story", return_value=RoundTripDocument.load(path)):
                self.app.open_ref(("story", "-infiltrator", "-settei"))
            content = self.app.field_widgets["content"]
            content.delete("1.0", "end")
            draft = "# 妖\n## ミエズ\n本文"
            content.insert("1.0", draft)
            with patch("editor.app.messagebox.showerror") as error:
                self.assertFalse(self.app.save_current())
                self.assertIn("本文の1行目", error.call_args.args[1])
            self.assertEqual(content.get("1.0", "end-1c"), draft)
            self.assertTrue(self.app.is_dirty())
            self.assertEqual(path.read_bytes(), original)

    def test_ruby_button_uses_last_content_selection_after_focus_moves(self):
        self.app.open_ref(
            ("story", "propeht-philina", "girl-who-was-expected-to-make-miracle")
        )
        content = self.app.field_widgets["content"]
        self.assertIsInstance(content, tk.Text)
        selected = content.get("1.0", "1.2")
        content.tag_add("sel", "1.0", "1.2")
        self.app.last_content_widget = content

        with patch("editor.app.simpledialog.askstring", return_value="よみ"):
            self.app.insert_ruby()

        replacement = f"|{selected}<よみ>"
        self.assertEqual(content.get("1.0", f"1.0+{len(replacement)}c"), replacement)

    def test_content_widgets_default_to_arial_and_can_change(self):
        self.app.open_ref(("work", "kaminomori"))
        title = self.app.field_widgets["title"]
        links = self.app.field_widgets["external links"]
        self.assertIn("Arial", str(title.cget("font")))
        self.assertIsInstance(links, PairListEditor)
        self.assertIn("Arial", str(links.rows[0][1].cget("font")))

        self.app.content_font_var.set("Courier New")
        self.app._apply_content_font()

        self.assertIn("Courier New", str(title.cget("font")))
        self.assertIn("Courier New", str(links.rows[0][1].cget("font")))

    def test_search_activation_and_close(self):
        self.app.show_search()
        self.assertIsNone(self.app.search_dialog)
        self.app.open_ref(("self",))
        self.app.show_search()
        self.assertIsNone(self.app.search_dialog)
        self.app.open_ref(("work", "kaminomori"))
        self.app.show_search()
        dialog = self.app.search_dialog
        self.assertEqual(dialog.scope.get(), "file")
        self.app.show_search()
        self.assertIs(self.app.search_dialog, dialog)
        dialog.query.insert(0, "title")
        dialog.start()
        for _ in range(100):
            if dialog.iterator is None:
                break
            dialog.after_cancel(dialog.pending)
            dialog.step()
        self.assertTrue(dialog.hits)
        dialog.start()
        dialog.close()
        self.assertIsNone(self.app.search_dialog)

    def test_search_navigation_preserves_unsaved_changes_and_honors_cancel(self):
        self.app.open_ref(("work", "kaminomori"))
        title = self.app.field_widgets["title"]
        title.insert(0, "未保存")
        current = self.app.current_doc.path
        self.app.open_search_hit(current)
        self.assertTrue(title.get().startswith("未保存"))
        other = self.app.repo.private / "propeht-philina" / "index.md"
        with patch("editor.app.messagebox.askyesnocancel", return_value=None):
            self.app.open_search_hit(other)
        self.assertEqual(self.app.current_doc.path, current)
        self.assertTrue(title.get().startswith("未保存"))
        with patch("editor.app.messagebox.askyesnocancel", return_value=False):
            self.app.open_search_hit(other)
        self.assertEqual(self.app.current_doc.path, other)

    def test_search_disabled_when_group_selected(self):
        self.app.open_ref(("work", "kaminomori"))
        group = next(iid for iid in self.app.tree.get_children()
                     if iid not in self.app.tree_refs)
        self.app.tree.selection_set(group)
        self.app._tree_selected()
        self.assertFalse(self.app.can_search())
        self.assertIn("disabled", self.app.search_button.state())


if __name__ == "__main__":
    unittest.main()
