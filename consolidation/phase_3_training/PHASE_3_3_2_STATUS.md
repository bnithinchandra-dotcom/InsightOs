# Training readiness

| Model | Accepted train | Validation | Held-out | Decision |
|---|---:|---:|---:|---|
| 8b | 7 | 4 | 4 | NOT READY |
| 4b | 13 | 5 | 5 | NOT READY |
| 0.6b | 3 | 2 | 3 | NOT READY |

All three packages passed current production reference validation, source integrity, split isolation, pinned tokenizer/template parity, assistant masking/EOS and actual collator checks. Engineering semantic checks replay source fixtures and current projection/validation logic. External semantic adjudication and independent model-quality measurements remain outstanding.

8B has 12 source groups and needs broader tool selection and live numerical/recovery workflows. 4B has 21 groups and needs categorical/mode coverage and more live numeric interpretation. 0.6B has eight groups and needs broader fallback/summary and live renderer evaluation. The explicit presentation sequence limit is 4,096 because exact production prompts measure 2,954–3,089 tokens. The 8B limit remains 4,096 and 4B remains 3,072. Model and tokenizer identities/revisions are unchanged.

Kaggle hardware readiness is BLOCKED. The local environment reports torch 2.14.0+cpu and CUDA unavailable, with no detected Kaggle credentials. GPU memory, optimizer-update duration and checkpoint recovery are unmeasured. Three frozen preparation notebooks and a versioned bounded probe derived from the existing v2 probe are prepared and Python-compiled. No optimizer update or training run was executed here.

Manual probe setup requires the phase_3_training directory attached as insightos-phase3, an authenticated Kaggle GPU session, and the pinned Linux Python 3.11/CUDA 12.8 environment from requirements-linux-py311.lock. Verify the assigned device and the BF16 capability required by 0.6B. Open the model preparation notebook and enable only its two-update compatibility probe when authorized. Save its working-directory probe results and checkpoint artifacts for review. Compilation does not establish accelerator compatibility.

Training authorization remains FALSE. The next dataset action is independent semantic review of the frozen references, followed by targeted additions for the listed gaps. The next environment action is the bounded Kaggle compatibility/checkpoint probe when authenticated accelerator access exists.
