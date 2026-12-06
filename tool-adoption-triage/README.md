# Tool Adoption Triage — 外部ツールの導入判定

外部のツール・スキル・コネクタの候補が出たとき、「良さそう」で入れずに、原物の確認 → コード確認 → 実地テスト → 判定（採用／条件付き採用／見送り（残置）／却下）までを踏むための判定手順スキルです。

A decision procedure for adopting external tools, skills and connectors: read the original (not the review article), read the code, run one small live test with success criteria fixed in advance, then record an adopt / conditional / shelve / reject verdict — including the condition that would reopen a shelved candidate.

## 内容

- `SKILL.md` — 判定手順と境界（コード確認＋実地テストの前に本番へ入れない／テスト入力に個人情報・認証情報を入れない／新規課金や自動化の増加は判定材料を分離して人間の判断に回す）

## ポイント

- 既存の仕組みと重複する候補は「既に実施」として扱い、新規の発見の顔をさせない
- 見送り（残置）には「どの条件が変わったら再評価するか」を必ず添える
- 判定と根拠は記録に残し、試験配置のまま放置しない

## License

MIT — see [LICENSE](LICENSE).
