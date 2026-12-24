# Readiness by dimension

| Dimension | 8B | 4B | 0.6B |
|---|---|---|---|
| Structural | 2,175 targets parse as runtime turns | 900 JSONL records parse | 1,800 targets pass plan JSON schema |
| Semantic | Unresolved tool/action behavior | 150 IQR claims corrected; other claims unresolved | Prompt-relative chart selection passes; appropriateness unresolved |
| Numerical | Tool arguments not provided | 300 lifts and 150 Pearson corrections verified | No numeric source-result verification |
| Provenance | Backend execution evidence unavailable | 45 original CSV fixtures missing | 1,800 trusted backend results unverified |
| Runtime | Pydantic structure passes; runtime state not verified | Specialist integration unverified | Verified-result validation not satisfied |
| Split integrity | Candidate mapping preflight passes | Candidate mapping preflight passes | Candidate mapping preflight passes |
| Training | Blocked | Blocked | Blocked |
| Kaggle | Notebook preflight cell passed locally; GPU untested | Notebook preflight cell passed locally; GPU untested | Notebook preflight cell passed locally; GPU untested |
