# Architecture

The project has two halves. The agent answers a question from GOV.UK guidance or hands it over. The measurement runs the agent over a fixed test set, grades every answer and reports the results. Both halves are a single Python package (`src/agent/`) driven by one command-line tool, `agent`.

## Components

| Component | File | What it does |
|---|---|---|
| Configuration | `config.py`, `config.yaml` | One place for paths, models, prices, effort levels and retrieval settings. Nothing tunable is hard-coded. |
| Ingestion | `ingest.py`, `sources.yaml` | Fetches the listed GOV.UK pages through the Content API, splits them into passages at headings, and stores them in SQLite with a full-text index. Writes a committed snapshot (`data/passages.jsonl`, `data/documents.jsonl`) so the repository works without refetching. |
| Retrieval | `retrieve.py` | Rewrites the question into GOV.UK terms with a small model, then runs two keyword searches and combines the results. |
| Answering | `answer.py` | Sends the passages and the question to the answering model with a fixed output schema, then enforces the citation rule in code. |
| Model calls | `llm.py` | A thin wrapper over the Anthropic Messages API. It requests JSON-schema output, turns refusals and truncation into hand-overs, and logs tokens, cost, latency and request id for every call. |
| Test set | `testset.py`, `evals/testset.csv` | Loads and validates the 100 questions, and maps each gold source URL to the stored passages. |
| Grading | `grade.py` | One grader call per question. Rules about decisions are applied in code, and the grader judges the content of the answer. |
| Evaluation | `evaluate.py` | Runs the agent and grader over the test set four questions at a time, resumes interrupted runs, computes the metrics, and writes `evals/results-<label>.md`. |
| Demo | `demo.py`, `demo_template.html` | Builds the offline page `docs/index.html` from the recorded runs. |
| CLI | `cli.py` | `ingest`, `verify-urls`, `search`, `ask`, `testset`, `eval`, `demo`. |

## Data flow

**Building the corpus (offline from then on)**

```
sources.yaml -> GOV.UK Content API -> HTML split at headings -> passages (up to 400 words)
            -> SQLite table + FTS5 index (data/passages.db, rebuilt on demand)
            -> committed snapshot (data/passages.jsonl)
```

Each passage keeps its page title, heading path, URL with section anchor, every heading anchor inside it, and the page's last-updated date. Passage ids are a hash of the page URL and the passage's position, so they stay stable while a page is unchanged. ETags make re-runs cheap, because unchanged pages are not downloaded again.

**Answering a question**

1. **Rewrite:** Claude Haiku 5.5 returns 3 to 12 search keywords in GOV.UK's vocabulary ("cost" becomes "fee", for example).
2. **Search 1:** the question plus the keywords, as a quoted OR-query, ranked by BM25 with heading and title weighted above body text. Top 8.
3. **Search 2:** the question alone. Up to 4 passages not already found are added. This exists because the keywords sometimes push the right passage down the ranking (`docs/EVALUATION.md`).
4. **Answer:** Claude Sonnet 5.5 receives the passages, each tagged with its id, and the question inside `<question>` tags. It returns `decision`, `answer_text`, `cited_passage_ids`, `confidence` and `escalation_reason`, constrained by a JSON schema.
5. **Check:** if an answer has no inline citation, or cites an id that was not supplied, code turns it into a hand-over and records why in `guard`.

**Measuring**

```
testset.csv -> agent (as above) -> grader (Claude Opus 5.5) -> outcome rules in code
            -> evals/runs/<label>.jsonl -> evals/results-<label>.md -> docs/index.html
```

The grader sees the question, the expected decision, the gold answer, the text of the gold passages and the text of the passages the agent cited. Code combines its verdict with the decisions into one of five outcomes, and records whether any gold passage was retrieved. That is how failures are split between retrieval and reasoning without asking a model.

## Why each technology was chosen

- **GOV.UK Content API**, not scraping. It is the published, structured way to read GOV.UK pages, needs no key, and the content is under the Open Government Licence. It returns ETags, so the corpus can be refreshed politely.
- **SQLite FTS5 with BM25**, not a vector database. The corpus is small (495 passages) and its vocabulary is formal and consistent. Keyword search is fast, free, deterministic and easy to inspect: `agent search` shows exactly why a passage was found. Embeddings were held back unless the failure analysis showed retrieval was the main problem. It did not (4 of 11 failures). The one vocabulary-gap failure (T100) is noted as the case embeddings would address.
- **A model rewrite step**, because members of the public and GOV.UK use different words. It uses the smallest model, because the task is simple and runs on every question.
- **Claude Sonnet 5.5 to answer.** It is a mid-priced model that follows citation and escalation rules reliably. Using the cheapest model would have made the cost hypothesis (H2) trivially true without testing a realistic choice.
- **Claude Opus 5.5 to grade.** A stronger model than the one being graded, checked by hand on a random sample.
- **JSON-schema output.** The answer's structure is guaranteed by the API rather than parsed out of free text, so decisions and citations can be checked in code.
- **Citation rule in code.** A rule the model must follow is a request; a rule code enforces is a guarantee.
- **uv, ruff and pytest.** These give reproducible installs from a lock file, one fast linter and formatter, and standard tests. `make check` runs in GitHub Actions on every push.
- **A static, self-contained demo page.** A live demo would need a hosted backend and an API key, both out of scope. The static page shows real recorded output, works offline and cannot run up a bill.

## What is deliberately not here

There are no helpdesk integrations, vehicle lookups, booking actions, user accounts, fine-tuning or hosted backend. These are out of scope by design: the project measures whether an agent can answer from guidance safely, not how to deploy one. Ideas that came up along the way are recorded in `docs/IDEAS.md` rather than built.
