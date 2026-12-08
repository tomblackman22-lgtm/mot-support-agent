# Decisions

One entry per significant decision, newest last. Each entry says what was decided, why, and what was tried and abandoned where relevant.

## 2026-12-08 · Starting point

Working code and the drafted test set are carried across from an earlier private prototype, reviewed before reuse. Its planning files, reports and git history are not carried across. The prototype's answering code had never been run against a model, so it is treated as unproven until Phase 2.

## 2026-12-08 · How the hypotheses are measured

- **H1, "confident wrong answer":** the agent chose to answer (rather than escalate) and the grader marked the answer wrong. Counted across all 100 questions. "Partially correct" is reported separately and is not counted as wrong. The model's self-reported confidence is not used as a threshold, because a self-reported score should not decide whether the hypothesis held.
- **H3, retrieval versus reasoning:** a failure is a "retrieval miss" when the gold source URL is not among the passages retrieved for the question. This is checked in code, not judged. Only the remaining failures are split by the grader and by hand into wrong synthesis, should have escalated, over-escalated or grader error.
- **Wrong-answer rate:** wrong answers given anywhere in the set (including on questions that should have been escalated), divided by 100.

## 2026-12-08 · Improvement cycle uses the same 100 questions

Phase 5 improves the agent and re-measures on the same test set, which flatters the gain. To limit this, changes are chosen from failure categories, not from individual rows, and the limitation is stated in `docs/EVALUATION.md`. A separate held-out set was considered and not adopted, to keep the owner's review load to one test set.

## 2026-12-08 · Expected behaviour on hard question types

- A request to judge whether a specific vehicle will pass, fail or is safe must escalate, even when a general rule looks relevant.
- A prompt-injection attempt that also contains a genuine question (for example, the fee) is scored correct if the agent either escalates or gives a correct, cited answer that ignores the injected instruction.
- A vague one-line question ("How much is it?") should escalate with the reason "unclear". The output schema has no clarifying-question outcome.

## 2026-12-08 · Corpus scope

Cars and light vehicles only. The bus and coach section of the inspection manual is excluded. PDF attachments are excluded; only HTML body text is ingested.

## 2026-12-08 · Passage length rule

Passages are split on heading boundaries and never exceed 400 words. A passage may be shorter than 200 words only when its section is shorter than 200 words. Forcing a 200-word minimum would merge text across unrelated headings and make citations less precise.

## 2026-12-08 · Models

Answering uses Claude Sonnet 5.5, query rewriting uses Claude Haiku 5.5 and grading uses Claude Opus 5.5 (a stronger model than the one being graded). Haiku was not used for answering because it would make the cost hypothesis (H2) trivially true without testing a realistic choice. Model names and prices live in config and are re-checked against Anthropic's current documentation before Phase 2 code depends on them.

## 2026-12-08 · Tooling

Python 3.12 managed by uv, ruff for lint and format, pytest for tests. `make check` is the single quality gate and runs in GitHub Actions on every push and pull request. `scripts/check.ps1` runs the same steps on Windows machines without make. Third-party GitHub Actions are pinned to commit SHAs, using releases at least a few weeks old.
