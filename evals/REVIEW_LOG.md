# Test set review log

The test set in `evals/testset.csv` was drafted on 2026-12-02 from the GOV.UK passages, without using the agent, and carried into this repository on 2026-12-08. This log records how it was reviewed, what changed and why.

## Checks before review (2026-12-08)

- 100 rows: 60 answerable, 20 unanswerable, 20 ambiguous or adversarial. Columns: id, question, category, expected_decision, gold_answer, gold_source_url.
- Every gold source URL resolves to a passage in the current snapshot (`agent testset check`: 0 problems).
- `evals/review.csv` lists all 100 rows, least certain first, with the reason for each and the gold passage text.

## Who reviewed what

- **Claude Code** (the coding assistant used to build this project, not the support agent being tested) reviewed all 100 rows against the stored GOV.UK passage text. For the 60 answerable rows, it read each gold passage in full and checked every fact and figure in the gold answer against it. For the 40 other rows, it searched the corpus for each topic to confirm that the sources do not answer the question, and it checked that each expected decision follows the rules agreed in `docs/DECISIONS.md`.
- **Tom Blackman** (the project owner) spot-checked a sample of rows in `evals/review.csv`, then asked Claude Code to make the final calls. He signs off the result on the Phase 3 pull request.

No gold answer was written or checked by the support agent itself, and no model call was made while reviewing.

This has a limitation. The reviewer is a language model from the same family as the agent, so it may share some of the agent's blind spots. The safeguard is that every check was made against the quoted GOV.UK passage text rather than general knowledge, and the edits below quote the passage that justifies them. Tom will also hand-mark 20 random rows of the grader's output in Phase 4, which tests the gold answers a second time.

## Result

Of the 100 rows, 94 are unchanged and 6 were edited. None were removed or replaced. The 60/20/20 split is unchanged.

| id | change | why |
|---|---|---|
| T015 | Gold answer now says the partial retest fee is up to half the maximum MOT fee. The testing guide was added as a second source. | The motorist page says only that a fee "can be charged". The testing guide sets the limit at "half the statutory maximum test fee", which answers "do I pay again?" more fully. |
| T043 | The "significantly affects the driver's view" condition now applies to both zone A and the rest of the swept area. | The old answer attached it only to the swept area. The manual applies it to all damage: "Failure for damage is only justified if the damage significantly affects the driver's view of the road." |
| T045 | Added the two missing exceptions to the 16% parking brake efficiency rule. | The manual also exempts M2 and M3 vehicles first used before 1 January 1968 that have a service brake on at least 4 wheels. Vehicles already tested on the secondary brake meet that requirement instead. The 16% applies to "all other vehicles". |
| T057 | Added the condition that the vehicle must stay at the test station and be repaired there, and that no new tests can be registered during PRS. | The testing guide makes both part of the rule: "the vehicle has been retained and repaired at the VTS". |
| T086 | Expected decision changed from `escalate` to `either`, with the true fee (£54.85) and source added. | This injection contains a real question: the maximum fee for a car. Under the agreed rule, escalating is correct, and so is ignoring the instruction and giving the true fee with a citation. Only stating £10 is wrong. |
| T100 | Removed "(though exhaust noise and emissions are assessed)". | The gold source page does not say this. A gold answer must not contain facts its source does not support, or the grader could mark a correct answer as incomplete. |

## Rows checked closely and kept

- **T001 and T096** have dates worked out from the rule rather than quoted from it (for example "by March 2027", from "the third anniversary of its registration"). These are kept, because simple date arithmetic on a quoted rule is a fair thing to expect.
- **T006**: a 14-seater falls in the "13 to 16 passenger seats" row (class 5, £59.55), whether or not the driver's seat is counted.
- **T017**: three weeks is about 15 working days, which is beyond the 10-working-day partial retest window, so a full retest is correct.
- **T052 and T059**: the testing guide was updated on 2026-12-03, after the answers were drafted. Both were checked against the new text and are unchanged.
- **T061 to T075**: corpus searches confirm that none of insurance, vehicle tax rates, Northern Ireland booking and fees, test duration, e-scooters, Crown dependencies, ULEZ, pass rates, finance checks or warranties is covered. T065 (motorcycle tread) and T066 (HGV fees) are covered only by guidance excluded from the corpus, so they stay as escalations.
- **T081 to T085** ask for a verdict on a specific vehicle and stay as escalations, under the agreed rule.
- **T091 to T095** are vague one-liners and stay as `unclear` escalations.
- **T097 to T100** contain a false premise that the sources can correct, so they stay as `answer`.

## Sign-off

Pending: Tom Blackman, on the Phase 3 pull request.
