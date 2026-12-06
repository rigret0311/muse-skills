# muse-skills

A collection of agent skills — reusable `SKILL.md` playbooks developed and used in day-to-day agent operations, published for anyone to adopt or adapt.

運用の中で実際に使ってきたエージェント用スキル（SKILL.md 形式の手順書）をまとめた収録リポジトリです。

## Skills

- **[readonly-verification](readonly-verification/)** — Prove, with a snapshot/diff rather than by feel, that a task declared "read-only" really changed zero files. Includes the `readonly_check.py` tool.
- **[tool-adoption-triage](tool-adoption-triage/)** — A decision procedure for adopting external tools, skills and connectors: read the original, read the code, run one small live test with success criteria fixed in advance, then record an adopt / conditional / shelve / reject verdict.
- **[blind-document-audit](blind-document-audit/)** — Audit a document using only the document itself, without the requester's opinions or framing as input. Separates what was actually decided from slogans and reports decided vs. undecided, beneficiaries, risk bearers and evidence limits.
- **[cross-model-review](cross-model-review/)** — Before publishing or delivering a deliverable, have a different model family review it as an outside inspector with a fixed judge prompt and no background context, then merge findings by rule.
- **[decisions-api-classification](decisions-api-classification/)** — Bulk first-pass classification into a closed label set with the Gemini Decisions API (`gemini-decision-1`), with a two-stage rule that keeps the model a filter, not a judge. Includes the `gemini_decisions.py` helper.

Each skill is self-contained in its own folder with its own README, SKILL.md and LICENSE.
