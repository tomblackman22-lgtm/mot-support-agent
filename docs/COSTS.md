# Costs

Every external charge is logged here. The budget ceiling is £15; work stops for approval before total spend passes it.

| Date | Phase | What | Calls | Cost (USD) | Cost (GBP) | Running total (GBP) |
|---|---|---|---|---|---|---|
| 2026-12-08 | 1 | GOV.UK Content API (free) | 51 | 0.00 | £0.00 | £0.00 |
| 2026-12-08 | 2 | Live acceptance tests: 7 questions (Sonnet 5.5 answer + Haiku 5.5 rewrite) and 1 search with rewrite | 15 | 0.0854 | £0.07 | £0.07 |
| 2026-12-08 | 4 | Baseline evaluation: 100 questions answered (Haiku 5.5 rewrite + Sonnet 5.5 answer), graded by Opus 5.5 twice (grader v1, then v2), plus a 3-row dry run and the calls cut short when the account ran out of credit | 406 | 3.4119 | £2.70 | £2.76 |
| 2026-12-08 | 5 | Improvement run v2: 100 questions answered with both changes (12 passages per answer) and graded by Opus 5.5 | 300 | 3.0523 | £2.41 | £5.17 |
| 2026-12-08 | 5 | Ablation run v3: baseline prompt with the new retrieval, 100 questions answered and graded (agreed with the owner as an extra run) | 300 | 2.8756 | £2.27 | £7.45 |

Per-call detail (tokens, cost, latency, request id) is in `data/cost_log.jsonl`. GBP uses the rate in `config.yaml` (0.79).
