# Readonly Verification — 読み取り専用タスクの副作用ゼロ検証

「読み取り専用で調査・照合した」と言うとき、本当に1ファイルも変更されていないことを、感覚ではなくスナップショットと差分で示すためのスキル＋ツールです。

A skill + tool for proving, with a snapshot/diff rather than by feel, that a task declared "read-only" really changed zero files.

## 内容

- `SKILL.md` — 検証の手順と報告ルール（変更0件なら証拠として報告する／差分が出たら「読み取り専用だった」と言わず中身をそのまま報告する）
- `scripts/readonly_check.py` — スナップショット／差分チェッカー（Python 3、標準ライブラリのみ）

## 使い方

```sh
# タスク前：スナップショットを取る（JSON は対象ディレクトリの「外」に置く）
python3 scripts/readonly_check.py snapshot <対象ディレクトリ> --out /tmp/snap.json

# タスク後：差分を見る（終了コード：差分なし=0／差分あり=1／エラー=2）
python3 scripts/readonly_check.py diff <対象ディレクトリ> --snap /tmp/snap.json

# 内容変更（mtime が変わらない書き換え）まで検出したい場合
python3 scripts/readonly_check.py snapshot <対象ディレクトリ> --out /tmp/snap.json --hash
```

## 由来

ドイツ語圏の実践（@binancechiller「読み取り実行で変更ファイル0件を自動検証」）を実装したものです。

## License

MIT — see [LICENSE](LICENSE).
