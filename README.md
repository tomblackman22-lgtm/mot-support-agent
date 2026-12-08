# MOT Support Agent

A support agent that answers questions about UK MOT tests using only official GOV.UK guidance, cites the passage behind every claim, and hands the question to a person when the guidance does not cover it.

## The question this project answers

Products such as Fin charge per support query that an AI agent resolves. A team thinking of adopting one has to answer three questions first:

1. How much of the queue can the agent safely take?
2. What does it get wrong?
3. How would we know?

This project answers those questions on a real body of guidance, and builds the measurement before making any claim. It tests three hypotheses:

- **H1:** with grounding and an escalation rule, confident wrong answers can be kept under 5 in 100 questions.
- **H2:** the model cost per correctly resolved question is under 5p.
- **H3:** when the agent fails, the main cause is retrieval (the right passage was not found), not reasoning.

The results, and whether each hypothesis held, will be reported here when the evaluation is complete.

## Status

Work in progress.

## Source material

The agent uses MOT guidance for motorists and testers published on GOV.UK, fetched through the GOV.UK Content API. The pages used are listed in `sources.yaml`; the passages are in `data/passages.jsonl`, and `data/coverage.md` reports what was fetched.

Contains public sector information licensed under the Open Government Licence v3.0.

## Run the checks

```
make check
```

On Windows without make: `powershell -File scripts/check.ps1`. No API key is needed.
