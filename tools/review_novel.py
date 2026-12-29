"""親エージェント用。目次、一話分の本文、設定資料を別々に返す。"""

import argparse
import json
from pathlib import Path
import re
import sys

from novel import Novel
from story import Story


PRIVATE = Path(__file__).resolve().parents[1] / "private"


def load_work(private: Path, slug: str) -> Novel:
    if not re.fullmatch(r"-?[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("作品ディレクトリ名を指定してください")
    directory = private / slug
    if directory.resolve() != private.resolve() / slug:
        raise ValueError("private 直下の作品を指定してください")
    # 別名のリンク経由で設定資料や後の話を本編に混入させない。
    for entry in directory.glob("*.md"):
        if entry.is_symlink() or entry.stat().st_nlink != 1:
            raise ValueError("レビュー対象にリンクを含めることはできません")
    novel = Novel.load_if_valid(directory / "index.md")
    if isinstance(novel, list):
        raise ValueError("\n".join(novel))
    return novel


def is_material(story: Story) -> bool:
    return story.path.name.casefold() == "settei.md"


def materials(novel: Novel) -> dict:
    material = next((s for s in novel.stories if is_material(s)), None)
    draft = novel.path.parent / "-settei.md"
    if draft.exists():
        if material:
            raise ValueError("settei.md と -settei.md が両方あります")
        result = Story.load_if_valid(draft)
        if isinstance(result, list):
            raise ValueError(f"{draft.name}: " + "\n".join(result))
        material = result
    if material is None:
        return {"material": None}
    return {"material": {"title": material.title, "content": material.content}}


def reader_data(novel: Novel, position: int | None = None) -> dict:
    stories = [s for s in novel.stories if not is_material(s)]
    if not stories:
        raise ValueError("レビュー対象の本編がありません")
    if position is not None:
        if not 1 <= position <= len(stories):
            raise ValueError(f"本編の順番は 1～{len(stories)} で指定してください")
        story = stories[position - 1]
        return {"title": story.title, "content": story.content}

    ordered = novel.get_stories_ordered()
    groups = ordered.items() if isinstance(ordered, dict) else [(None, ordered)]
    toc = [
        {"chapter": chapter, "title": story.title}
        for chapter, entries in groups
        for story in entries
        if not is_material(story)
    ]
    return {
        "title": novel.title,
        "tags": novel.tags,
        "status": novel.status,
        "outline": novel.outline,
        "toc": toc,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("toc", "read", "materials"):
        sub = commands.add_parser(command)
        sub.add_argument("slug", help="未公開作品は -- の後に -作品名 を指定")
        if command == "read":
            sub.add_argument("position", type=int, help="本編の先頭を1とした順番")
    args = parser.parse_args()
    try:
        novel = load_work(PRIVATE, args.slug)
        if args.command == "materials":
            data = materials(novel)
        elif args.command == "read":
            data = reader_data(novel, args.position)
        else:
            data = reader_data(novel)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
