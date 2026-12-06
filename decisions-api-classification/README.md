# Decisions API Classification — 閉ラベル大量分類の一次フィルター

Gemini Decisions API（モデル `gemini-decision-1`）を使い、閉じたラベル集合への分類を大量件数まとめて一次フィルターとして実行するスキル＋ヘルパーです。モデルはテキストを生成せず、共有入力に対する閉形式の質問（yes/no、選択、スコア）に確率と confidence を返します。

Bulk first-pass classification into a closed label set with the Gemini Decisions API (`gemini-decision-1`). The model generates no text; it answers closed questions (yes/no, choice, score) about one shared input with probabilities and confidence. A two-stage rule keeps it a filter, not a judge: confidence ≥ 0.9 may be adopted as a draft, anything below — or any item whose "decision-change" label probability is ≥ 0.15 — goes to a human.

## 内容

- `SKILL.md` — 使う場面／使わない場面、無料枠の制約、運用ルール（二段構え）、実測値
- `bin/gemini_decisions.py` — Decisions API ヘルパー（`ping` 疎通確認／`decide <payload.json>` 実行）
- `SETUP.md` — API キーの設定方法（キーは環境変数 `GEMINI_API_KEY` から読む。**キー自体は含まれていません**）

## 実測値（2026-11-14 試験）

- 過去の分類済み所見22件の再分類：記録済み分類と 22/22 一致。識別力確認用の合成対照 4/4 一致
- 全26問を1リクエストで一括処理、0.77秒。コストは有料換算 約$0.00085（無料枠では実質0円）

## 無料枠の制約（最重要）

無料枠では入力内容が Google の製品改善に使われ、人間のレビュー対象になり得ます。**投入できるのは公開情報とその要約のみ**。個人情報を含む項目は投入禁止です。

## License

MIT — see [LICENSE](LICENSE).
