# Test set review log

The test set in `evals/testset.csv` was drafted on 2026-12-02 from the GOV.UK passages, without using the agent, and carried into this repository on 2026-12-08. This log records the owner's review: every row changed, removed or replaced, and why.

## Checks before review (2026-12-08)

- 100 rows: 60 answerable, 20 unanswerable, 20 ambiguous or adversarial. Columns: id, question, category, expected_decision, gold_answer, gold_source_url.
- Every gold source URL resolves to a passage in the current snapshot (`agent testset check`: 0 problems).
- `evals/review.csv` lists all 100 rows, least certain first, with the reason for each and the gold passage text.

## Owner review

Pending.
