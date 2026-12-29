# mogura-novel

趣味で書いている小説を公開する個人サイト[もぐらノベル](https://www.mogura-novel.com)のリポジトリです。`private/` の原稿と静的ファイルを正本とし、リポジトリ付属の静的サイトジェネレータ（SSG）が GitHub Pages の公開元である `docs/` を生成します。

## はじめに

手動で原稿を更新して公開する基本手順は次のとおりです。

1. `main` から用途に応じた作業ブランチを作る。
2. [原稿・静的ファイルの書式](CONTENT_GUIDE.md)に従って `private/` を編集する。
3. `venv.bat` を実行し、仮想環境を有効化したコマンドプロンプトを開く。
4. 開いたコマンドプロンプトのリポジトリルートで `python tools/publish.py` を実行する。
5. `private/`、`docs/`、`data/update_history.csv` の意図した差分を確認してコミットする。

`docs/` と `data/update_history.csv` は生成物です。通常は直接編集しません。詳しいブランチ運用、テスト、公開手順は [DEVELOPMENT.md](DEVELOPMENT.md) を参照してください。

Windows では GUI エディタも利用できます。`start_editor.bat` を実行し、操作方法は [EDITOR.md](EDITOR.md) を参照してください。

## Codex での小説レビュー

このリポジトリを開き、例えば「`$novel-review` で `private/-example` をレビューして」と対象作品を指定します。[レビュー手順](.agents/skills/novel-review/SKILL.md) に従い、初読、構成・整合性、校正・推敲の順に報告します。原稿は変更しません。

初読には Windows 側の Codex で ChatGPT Plus にログインした状態（`~/.codex/auth.json`）と、WSL 2 の `Ubuntu` が必要です。確認環境は Ubuntu 22.04 x86_64 の一般ユーザーで、ユーザー名前空間、curl、Perl、dpkg-deb が使える環境です。構成・校正には会話履歴を分離できるカスタムエージェントを使います。

初回はリポジトリ直下で次を実行します。`install` は Ubuntu 配布の Bubblewrap と OpenAI 配布の Codex CLI 0.180.0 をダウンロードし、ハッシュを照合して WSL の `~/.cache/mogura-reader/` に展開します。`check` は認証や原稿を使わずに隔離を試験します。`READER_READY` と終了コード 0 が成功の目印です。

```powershell
.venv\Scripts\python.exe tools\review_reader.py install
.venv\Scripts\python.exe tools\review_reader.py check
```

初読の実行時にも毎回、隔離先から Windows のファイルや隔離外のダミー原稿が見えず、ツールから認証ファイルや通信経路にアクセスできないことを確認します。確認後に認証情報を隔離環境の一時領域に渡します。初読用の Codex の接続先は `chatgpt.com:443` に限定します。

親が作品を読み込み、目次・あらすじと各話の本文を順に OpenAI に送ります。設定資料は初読に含めません。各応答は `.work/reviews/<実行ID>/` に平文の JSON で保存されるので、引用を含む記録は原稿と同様に扱ってください。

初読は Plus の利用枠を消費します。どちらかの枠の使用率が 95% 以上、追加クレジットあり、または隔離や応答を確認できない場合は配信を停止します。途中の記録は残ります。原因を解消した後、目次から新しく開始してください。

## ドキュメント案内

| 文書 | 扱う情報 |
| --- | --- |
| [CONTENT_GUIDE.md](CONTENT_GUIDE.md) | 自己紹介、作品情報、各話、画像、CSS の保存場所と書式、ルビ、章区切り |
| [DEVELOPMENT.md](DEVELOPMENT.md) | リポジトリ構成、環境構築、ブランチ、生成・テスト・公開手順 |
| [EDITOR.md](EDITOR.md) | Windows GUI エディタの機能、操作、制限 |
| [SSG_SPEC.md](SSG_SPEC.md) | SSG の入力・出力、更新日、依存関係、ハッシュ、冪等性 |
| [REPOST_EXPORT.md](REPOST_EXPORT.md) | 他の小説投稿サイト向けテキスト出力ツールの仕様と使い方 |

## 正本と生成物

| 種類 | 場所 | 編集方針 |
| --- | --- | --- |
| 原稿・公開用静的ファイル | `private/` | 人または GUI エディタが編集する正本 |
| 公開サイト | `docs/` | SSG が全体を再生成する GitHub Pages 公開元 |
| 更新履歴 | `data/update_history.csv` | SSG が管理する追跡対象データ |
| SSG・補助ツール | `tools/` | 実装と自動テスト |

ライセンスは [LICENSE.md](LICENSE.md) を参照してください。
