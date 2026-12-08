# Decisions (from Phase 1 answers)

| # | Question | Decision |
|---|---|---|
| 1 | Judge model | API-based LLM. Transcript and policy text leave the machine, so the model provider must be approved for this data. |
| 2 | Document language | English and Tamil. Tanglish is handled in the rule markers and must be tested. |
| 3 | Vector storage | pgvector inside PostgreSQL (one database). |
| 4 | Sample documents | Available. Sample documents will be used for Phase 2 testing. |
| 5 | Companies | One company for the prototype. The `company_id` field is kept on every record so multi-company isolation can be added without a redesign. |
| 6 | Approval | The internal team approves extracted rules and new document versions. All extracted rules start as `pending_approval` with `needs_review = true`. |

## Consequences for Phase 2

- Rules are never treated as official until a person approves them.
- Every chunk and rule keeps the company, document, version and effective date.
- Tamil marker words are a first list and must be checked by a Tamil-speaking reviewer.
