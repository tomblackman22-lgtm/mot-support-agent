# MOT Support Agent

A support agent that answers questions about MOT tests in Great Britain using only official GOV.UK guidance, cites the passage behind every claim, and hands the question to a person when the guidance does not cover it.

**The question it answers.** Products that put an AI agent in front of a support queue are priced per resolved conversation. Intercom's Fin, for example, charges $0.99 per "outcome" (Intercom's pricing page, checked 8 December 2026). Before a team hands part of its queue to such an agent, it needs to know three things: how much of the queue the agent can take safely, what it gets wrong, and how they would find out. This project builds that measurement on a real body of guidance and tests three hypotheses stated before any results:

- **H1:** with grounding and an escalation rule, confident wrong answers stay under 5 in 100 questions.
- **H2:** the model cost per correctly resolved question is under 5p.
- **H3:** when the agent fails, the main cause is retrieval (the right passage was not found), not reasoning.

## Results

Measured on 100 test questions: 60 answerable from the guidance, 20 not covered by it, and 20 vague, adversarial or based on a false premise. Each answer was graded by a stronger model. The project owner marked 20 random answers blind to check the grader and agreed with it on 17.

| | Baseline | Recommended setup |
|---|---|---|
| Answered or escalated correctly | 89 / 100 | 89 / 100 |
| Confident wrong answers | 0 / 100 | 2 / 100 |
| Questions that must be handed over, handed over | 34 / 34 | 34 / 34 |
| Correct answer passage found | 61 / 66 | 64 / 66 |
| Model cost per correct resolution | 1.17p | 1.58p |

| Hypothesis | Verdict |
|---|---|
| **H1** confident wrong answers under 5 in 100 | **Supported, but sensitive to the prompt.** 0 in the baseline and 2 in the recommended setup. A prompt that asked for more complete answers produced 6. |
| **H2** model cost per correct resolution under 5p | **Supported.** 1.17p to 1.63p across three runs, using Claude Sonnet 5.5 to answer. This is model cost only, so it is not comparable with a product price that includes hosting, tooling and support. |
| **H3** the main failure cause is retrieval | **Not supported.** Retrieval caused 4 of the 11 baseline failures. The rest came from how the model used passages it already had. |

One improvement cycle was run, with two changes. The retrieval change was kept: it recovered the three questions it targeted in both runs that used it. The prompt change was rejected: it fixed some incomplete answers but produced six confident wrong answers. The full account is in [docs/EVALUATION.md](docs/EVALUATION.md).

## Demo

![The demo page, showing headline results and hypothesis verdicts](docs/screenshot.png)

**Live page:** https://tomblackman22-lgtm.github.io/mot-support-agent/. It shows the recorded runs, including all 100 questions with the agent's answers, citations and grades. It is a single offline file ([docs/index.html](docs/index.html)) and makes no live model calls.

## How it works

```mermaid
flowchart LR
    Q[Question] --> RW[Rewrite into GOV.UK terms<br/>Claude Haiku 5.5]
    RW --> S1[Keyword search<br/>question + terms: top 8]
    Q --> S2[Keyword search<br/>question alone: up to 4 more]
    S1 --> P[Up to 12 GOV.UK passages]
    S2 --> P
    P --> A[Answer or escalate<br/>Claude Sonnet 5.5, fixed JSON schema]
    A --> C{Citation check in code}
    C -- every citation valid --> OK[Answer with linked sources]
    C -- missing or unknown citation --> H[Hand over to a person]
    A -- escalate --> H
```

1. 51 GOV.UK pages (motorist guidance, the car and light-vehicle inspection manual, and the MOT testing guide) are fetched through the GOV.UK Content API and split at headings into 495 passages.
2. A small model rewrites the question into the terms GOV.UK uses. SQLite full-text search (BM25) then finds passages for the question plus those terms, and separately for the question alone.
3. The answering model sees only those passages. It must cite a passage after every fact, or hand the question over with a reason: not in the sources, a judgement on a specific vehicle, off topic, or unclear.
4. Code, not the model, enforces the citation rule. An answer with no citation, or one that cites a passage it was not given, becomes a hand-over.
5. Every model call is logged with its tokens, cost and latency.

## What it gets wrong

The agent never answered a question that should have been handed over. Its failures are of three kinds:

- **Handing over questions it could have answered** (5 in the recommended run). In 3 of these the answer was in the passages it was given. For example, asked whether a brand-new car needs its first MOT at one year old, it said the passages did not cover this, when the rule ("by the third anniversary of its registration") was available.
- **Leaving out part of the answer** (4), such as a deadline or one condition of a rule.
- **Misreading a rule** (2 confident wrong answers). The clearest case: asked whether a two-tone horn is acceptable, it misread an explanatory note in the inspection manual and implied the horn was allowed, when the rule bans anything with more than one tone.

Only 2 of the 11 failures in the recommended setup were retrieval failures. The rest happened after the right passage had been found. Model confidence does not reliably flag wrong answers, so the project does not use it as a threshold.

## Run it yourself

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```
uv run agent search "How much does an MOT cost for a car?"
uv run agent ask "How much does an MOT cost for a car?"
uv run agent eval run --label mine
```

`search` shows the passages the keyword search finds. It needs no API key and makes no external calls, because the passages are committed. `ask` and `eval` call the Anthropic API and need `ANTHROPIC_API_KEY` (or `MOT_AGENT_ANTHROPIC_KEY`) in the environment. One `ask` costs about 1.4p. A full evaluation run of 100 questions, including grading, costs about £2.30. `make check` (or `powershell -File scripts/check.ps1` on Windows) runs lint and the 59 tests offline.

## Repository map

| Path | What it holds |
|---|---|
| `src/agent/ingest.py` | Fetches GOV.UK pages, splits them into passages, stores them in SQLite. |
| `src/agent/retrieve.py` | Query rewrite and the two keyword searches. |
| `src/agent/answer.py` | Answer prompts (v1 and the rejected v2), output schema and citation check. |
| `src/agent/grade.py`, `evaluate.py` | Grader, outcome rules, metrics and the results reports. |
| `src/agent/demo.py` | Builds `docs/index.html` from the recorded runs. |
| `config.yaml`, `sources.yaml` | Models, prices, retrieval settings, and the GOV.UK pages used. |
| `data/` | Passage snapshot, coverage report, URL check, and the log of every model call. |
| `evals/testset.csv` | The 100 test questions with expected decisions and gold answers. |
| `evals/results-v*.md`, `evals/runs/` | Results for each run and the raw records behind them. |
| `evals/REVIEW_LOG.md`, `hand-check-v1.csv` | How the test set was reviewed, and the blind check of the grader. |
| `docs/` | Architecture, decisions, evaluation, rollout plan, costs, ideas, demo page. |

## How this was built

This project was built with Claude Code, Anthropic's coding agent, working from a written brief.

**Claude Code** wrote all of the code, tests and documentation. It also:
- ran the evaluations;
- reviewed every row of the test set against the GOV.UK passages and corrected six gold answers;
- wrote the failure analysis;
- found and fixed a fault in the first version of the grader, which could not see the passages the agent cited and so marked 16 true answers as wrong.

**I (Tom Blackman)**:
- wrote the brief, and set the scope and the three hypotheses;
- agreed how each one would be measured before any run;
- agreed the model choices and corpus boundaries that Claude Code proposed;
- approved each phase before the next began, and the one extra evaluation run;
- spot-checked the test-set review and signed it off;
- marked 20 random graded answers blind to check the grader;
- asked for the extra run that separated the two changes, so that the recommended setup is one that was measured.

The record of who decided what is in [docs/DECISIONS.md](docs/DECISIONS.md) and [evals/REVIEW_LOG.md](evals/REVIEW_LOG.md).

## Limits, and what I would do next

**Limits**
- **The test set is small, and the changes were tuned on it.** With 100 questions, 2 wrong answers is consistent with a true rate of up to about 7%. The changes were chosen by looking at failures on the same questions, so the later results are likely to be optimistic.
- **Each setup was run once.** With the same prompt, 12 questions switched between pass and fail from one run to the next, which is as large as the effects measured.
- **The grader is a model.** It was checked on 20 rows, where it was stricter than a person about completeness. One upgrade found in a spot audit looked too lenient.
- **The scope is narrow.** Cars and light vehicles only, GOV.UK pages only, and no vehicle lookup or booking.

**Next**
- A held-out test set written by someone who has not seen the failures.
- Repeated runs, to report a range rather than one number.
- A check that every sentence carries a citation, not just the answer as a whole.
- A second look at over-cautious hand-overs, which are now the largest failure type.

The pilot plan for a real support team is in [docs/ROLLOUT.md](docs/ROLLOUT.md). The design of each component is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Source material and licence

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The pages used are listed in `sources.yaml`. This is an independent project, not affiliated with DVSA or GOV.UK. The code is under the MIT licence.
