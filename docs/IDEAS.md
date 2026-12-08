# Ideas

Good ideas that are out of scope for this project. Recorded here so they are not built.

- Run each configuration several times and report the spread, to separate real changes from run-to-run variation in the rewrite step (seen in Phase 2).
- A held-out test set written by people who have not seen the failures, drawn from real support tickets.
- A check that every sentence of an answer carries a citation, not just the answer as a whole. Sentences of the agent's own arithmetic currently pass.
- Embeddings alongside keyword search, if later failure analysis finds more vocabulary-gap misses like T100 ("engine condition").
- A clarifying-question outcome for vague questions, instead of handing them over.
- Re-ingesting GOV.UK on a schedule, and re-running the test questions whose gold pages changed.
