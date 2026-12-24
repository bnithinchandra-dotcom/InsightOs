# Full 0.6B remediation

Original and unchanged candidate records: 1800; splits: {'train': 1440, 'validation': 180, 'held_out': 180}. All answers pass the visualization output JSON schema and supplied-candidate reference checks. Direct runtime adapter validation returned {'provenance_invalid': 1800} across all 1800 records; example: `The chart candidate is not bound to a verified source result.`. The runtime requires backend-verified result provenance that the synthetic source candidates do not supply. Tokenizer length and hardware compatibility are unverified. **Training blocked.**
