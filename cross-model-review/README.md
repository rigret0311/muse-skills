# Cross-Model Review — 別系統モデルによる相互検収

成果物の公開・納品前に、作成した系統とは別のモデル系統へ「外部検収員」として審査させる仕組みです。審査側は背景情報を持たず、成果物と固定の裁判プロンプトだけを受け取り、実際に手順を再現実行して報告します。

Before publishing or delivering a deliverable, have a different model family review it as an outside inspector: no background context, a fixed judge prompt, and an actual re-execution of the deliverable's steps. Findings are merged by rule — fix what both families flag, verify what only one flags, and take the stricter verdict when they disagree.

## 内容

- `SKILL.md` — 裁判プロンプトのテンプレート、派遣方法（最低2系統）、統合ルール、モデル系統ごとの「癖」と期待値の留保

## ポイント

- 作る側と審す側を分ける。審査は報告のみで、審査側は成果物を改変しない
- 片方だけの指摘は、再現・裏取りしてから修正する。片方の沈黙は「問題なし」の証拠にならない
- 相互検収は検出を保証しない。一次情報の照合の代替ではなく、検収の層を1枚増やす手段として位置づける

## 由来

中国語圏の実践（@RealYDT、2026-10-20）を一般化したものです。

## License

MIT — see [LICENSE](LICENSE).
