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

Passages are split on heading boundaries and never exceed 400 words. While a passage is under 200 words, the next section of the same page is merged into it if the result stays within 400 words; the later section's heading is kept as a line of text, so nothing is lost. Text never crosses a page boundary, so a passage is under 200 words only when the rest of its page could not be added.

Tried and abandoned: merging only within one top-level heading. On the live corpus that left 249 of 615 passages under 200 words, including 8-to-30-word page introductions cut off from the section that follows them. The page-boundary rule gives 495 passages, 425 of them 200-400 words, 70 shorter and none longer.

## 2026-12-08 · Ingestion mechanics

- **Source:** the GOV.UK Content API (`https://www.gov.uk/api/content/<path>`), no key needed. Guides carry their parts inline; manuals list child sections, which are fetched one level down. Checked live on 2026-12-08.
- **Politeness:** one request per second, with a user agent naming the project.
- **Change detection:** each page's ETag is stored. A re-run sends `If-None-Match`; GOV.UK answers `304` with an empty body for unchanged pages (checked live), and they are left as they are. Pages dropped from `sources.yaml`, or from their manual's contents, are removed.
- **Snapshot:** `data/passages.jsonl` and `data/documents.jsonl` are committed instead of the SQLite file: they diff cleanly and rebuild the database on first use. The documents file keeps the ETags, so a fresh clone's first re-run also skips unchanged pages.
- **Citations:** a passage's URL carries the GOV.UK heading anchor where one exists, so a citation opens at the right section. `agent verify-urls` checks every page returns 200 and every anchor exists.
- **Passage ids:** a hash of the page URL and the passage's position on the page, so ids stay stable while a page is unchanged. The test set refers to gold sources by URL, not id, so a changed page cannot silently break it.

## 2026-12-08 · Models

Answering uses Claude Sonnet 5.5, query rewriting uses Claude Haiku 5.5 and grading uses Claude Opus 5.5 (a stronger model than the one being graded). Haiku was not used for answering because it would make the cost hypothesis (H2) trivially true without testing a realistic choice. Model names and prices live in config and are re-checked against Anthropic's current documentation before Phase 2 code depends on them.

## 2026-12-08 · Tooling

Python 3.12 managed by uv, ruff for lint and format, pytest for tests. `make check` is the single quality gate and runs in GitHub Actions on every push and pull request. `scripts/check.ps1` runs the same steps on Windows machines without make. Third-party GitHub Actions are pinned to commit SHAs, using releases at least a few weeks old.

## 2026-12-08 · API key variable

The code reads `ANTHROPIC_API_KEY` and, if that is not set, `MOT_AGENT_ANTHROPIC_KEY`. The Claude desktop app removes `ANTHROPIC_API_KEY` from the shells it starts (checked: every other user variable reached the shell, that one did not, even after a reboot). The second name keeps the key in the environment without a key file on disk. A `.env` file and running live commands by hand were considered and rejected.

## 2026-12-08 · Model calls

- Anthropic Python SDK pinned to 2.13.0, a release more than two weeks old at the time; newer 2.x releases were days old.
- Prices in `config.yaml` were checked against Anthropic's pricing page on 2026-12-08 (Sonnet 5.5 $2/$10, Haiku 5.5 $0.10/$0.50 up to 100,000-token prompts, Opus 5.5 $4/$20 per million input/output tokens). Thinking tokens arrive in `output_tokens` and are priced as output.
- Structured output uses `output_config.format` with a JSON schema; forced tool use is not available on these models.
- Thinking is left adaptive and depth is set with `effort` (answer medium, rewrite low). `max_tokens` is 8,000 for answers because it includes thinking tokens; 1,024 risked truncation.
- No server-side refusal fallback. A fallback would silently answer with a different model, which would contaminate a measurement of one model. A refusal becomes an escalation and is logged.
- No prompt caching. The system prompt is under the minimum cacheable length, and the passages differ per question.

## 2026-12-08 · Code checks on answers

An answer is turned into an escalation (and the reason recorded in `guard`) when it has no inline citation, or cites an id that was not among the passages supplied. The check does not require a citation on every sentence: a sentence of the agent's own arithmetic ("that is March 2027") passes. Whether that is acceptable is left to the grader in Phase 4.

## 2026-12-08 · First live finding: the rewrite step is not deterministic

The same question ("first registered in March 2024, when is the first MOT due?") failed on one run and passed on the next. The rewrite model chose different keywords; on the failing run the answering passage fell outside the top 8. Not fixed in Phase 2: it is an early sign for H3, and the improvement cycle in Phase 5 is the place to measure and address it.

## 2026-12-08 · How rows are graded

- **One grader call per row, with the decision rules in code.** The grader (Opus 5.5) judges only what code cannot: whether an answer's content matches the gold answer. It sees the question, the expected decision, the gold answer, the full text of the gold passages and the agent's output with its citations. Rules about decisions are applied in code. An answer to a question that must be escalated is wrong whatever the grader says, and every time code overrides the grader it is recorded and counted.
- **Five outcomes:** correct answer, correct escalation, partially correct, wrong answer, unnecessary escalation. A "correct resolution" (for H2) is a correct answer or a correct escalation. A "confident wrong answer" (for H1) is a wrong answer, and partially correct answers are reported separately.
- **The grader judges against the gold passages, not its own knowledge.** Extra detail in an answer counts as correct if the gold passage text supports it. This stops the grader from penalising accurate detail that the short gold answer leaves out.
- **Failure causes are decided in code, not by the grader.** "Retrieval" means none of the row's gold passages was retrieved. "Reasoning" means one was retrieved but the outcome was still a failure. "Decision" means the agent answered a question that must be escalated. When a gold URL names a whole page rather than a section, retrieving any passage from that page counts as a hit, which makes the retrieval measure slightly generous.
- **Hand check:** 20 rows are chosen with a fixed seed (20261208), and the owner marks them in `evals/hand-check-v1.csv` without seeing the grader's verdicts. Agreement is reported in the results file.
- **One run per configuration.** Phase 2 showed that the rewrite step varies between runs. A single run of 100 rows cannot separate small differences from that variation, and the results say so. Repeated runs are noted in `docs/IDEAS.md`.
- **Rows run four at a time.** The cost log is written under a lock, and an interrupted run resumes from `evals/runs/<label>.jsonl` without paying again for rows already done.

## 2026-12-08 · Grader v2: the grader also sees the passages the agent cited

The first full grading (grader v1) produced 16 "wrong" answers. Reading all 16 showed that each one was marked wrong for an extra fact that was true and came from a passage the agent had cited, but that the grader could not see, because it was shown only the gold passages. One example is DVSA's appeals email address in T018. This was a fault in the measurement, not in the agent. Grader v2 is also given the text of the cited passages, and must check that they say what the agent claims and apply to the question.

Only the grading was re-run. The agent's answers were not re-run or changed. The v1 verdicts are kept in `evals/runs/v1-grader-v1.jsonl`, and the results file shows both sets side by side. The change moved H1 from 16 to 0 confident wrong answers. A change that large in the agent's favour needs an independent check. A spot audit of the 17 rows that moved found one doubtful upgrade (T098), which was left as graded and recorded in `evals/notes-v1.md`. The owner's blind hand check of 20 rows is the independent check.

## 2026-12-08 · Recommended setup after Phase 5

v2 ran both Phase 5 changes together, so the owner agreed to one extra run (v3) of the baseline prompt with only the retrieval change. That way the recommended setup was measured rather than inferred. Based on v1, v2 and v3 (`docs/EVALUATION.md`), the default in `config.yaml` is now the baseline answer prompt (`answer_prompt: v1`) plus four extra passages from a search on the question alone (`question_only_extra: 4`). The v2 prompt is kept in code so its run can be reproduced, but it is not used. It raised confident wrong answers from 0 to 6. A wrong answer the customer acts on costs more than an escalation a person handles.

## 2026-12-08 · Demo page

`docs/index.html` is generated by `agent demo` from the committed run records and a template (`src/agent/demo_template.html`), not written by hand. Every number on the page therefore comes from the same files as the results tables. A test fails if the committed page differs from a fresh build. The page shows recorded runs, not live answers: a live demo would need a hosted backend and an API key, both of which are out of scope.

- **Self-contained:** styles, script and data are inline, with no fonts, images or scripts from elsewhere. A test checks this. Links out to GOV.UK and the repository are ordinary links.
- **Examples:** these come from the recommended setup (v3) and include failures. A build check confirms that each highlight's note matches its recorded outcome. That check caught T086, an injection that v3 answered correctly with the real fee rather than escalating.
- **Chart:** the chart uses the default categorical palette from the data-visualisation guidance, checked with its validator in both themes. Four light-mode colours fall below 3:1 contrast against white, so the chart has labels, a legend and a table view.
- **Themes:** light and dark follow the system setting, and a button overrides it.
- **Without JavaScript:** all four sections show in sequence.

## 2026-12-08 · Comparison price for the README

The README opens with the per-outcome price of a commercial support agent to show why the question matters. Intercom's Fin was checked on Intercom's own pricing pages on 2026-12-08: $0.99 per "outcome". Intercom uses that word rather than "resolution". The fin.ai page also states a $49 monthly minimum. Neither page shows a date. This project's model cost per correct resolution (about 1.6p) is not compared directly with that price. A product price covers hosting, integrations, tooling and support, which this project does not have, and Intercom's definition of an outcome differs from this project's grading.
