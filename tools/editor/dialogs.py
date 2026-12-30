from __future__ import annotations

import tkinter as tk
from tkinter import ttk, simpledialog

from editor.widgets import LineNumbers


class FormDialog(simpledialog.Dialog):
    def __init__(
        self,
        parent,
        title: str,
        fields,
        *,
        text_fields=(),
        defaults=None,
        content_font=("Arial", 11),
    ):
        self.fields = fields
        self.text_fields = set(text_fields)
        self.defaults = defaults or {}
        self.content_font = content_font
        self.widgets = {}
        self.result = None
        super().__init__(parent, title)

    def body(self, master):
        first = None
        for row, (key, label) in enumerate(self.fields):
            ttk.Label(master, text=label).grid(row=row, column=0, sticky="nw", padx=6, pady=5)
            if key in self.text_fields:
                widget = tk.Text(
                    master,
                    width=58,
                    height=5,
                    wrap="word",
                    undo=True,
                    font=self.content_font,
                    exportselection=False,
                )
                widget.insert("1.0", self.defaults.get(key, ""))
            else:
                widget = ttk.Entry(
                    master, width=58, font=self.content_font, exportselection=False
                )
                widget.insert(0, self.defaults.get(key, ""))
            if key == "content" and isinstance(widget, tk.Text):
                LineNumbers(widget).grid(row=row, column=1, sticky="nse", pady=5)
                widget.bind("<<Modified>>", lambda e: e.widget.edit_modified(False), add="+")
                widget.grid(row=row, column=2, sticky="nsew", padx=(0, 6), pady=5)
            else:
                widget.grid(row=row, column=1, columnspan=2, sticky="nsew", padx=6, pady=5)
            self.widgets[key] = widget
            if first is None:
                first = widget
        master.columnconfigure(2, weight=1)
        return first

    def buttonbox(self):
        super().buttonbox()
        # simpledialog.Dialog binds Return on the whole dialog to ``ok``.
        # A Text widget's class binding inserts the newline first, then the
        # event reaches that dialog binding and unintentionally submits it.
        self.bind("<Return>", self._return_pressed)

    def _return_pressed(self, event):
        if isinstance(event.widget, tk.Text):
            return "break"
        self.ok(event)
        return "break"

    def apply(self):
        values = {}
        for key, widget in self.widgets.items():
            if isinstance(widget, tk.Text):
                values[key] = widget.get("1.0", "end-1c")
            else:
                values[key] = widget.get()
        self.result = values


def ask_new_work(parent, *, content_font=("Arial", 11)):
    dialog = FormDialog(
        parent,
        "新しい作品",
        [
            ("slug", "work-slug（先頭-で非公開）"),
            ("title", "タイトル"),
            ("tags", "タグ（- タグ名）"),
            ("status", "連載ステータス"),
            ("outline", "あらすじ"),
        ],
        text_fields={"tags", "outline"},
        defaults={"tags": "- 一次創作", "status": "連載中"},
        content_font=content_font,
    )
    return dialog.result


def ask_new_story(parent, *, content_font=("Arial", 11)):
    dialog = FormDialog(
        parent,
        "新しい話",
        [
            ("slug", "episode-slug（先頭-で非公開）"),
            ("title", "タイトル"),
            ("number", "話数番号"),
            ("content", "本文"),
        ],
        text_fields={"content"},
        defaults={"number": "0"},
        content_font=content_font,
    )
    return dialog.result
