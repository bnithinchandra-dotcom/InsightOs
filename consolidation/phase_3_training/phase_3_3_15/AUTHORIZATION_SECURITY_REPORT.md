# Authorization security

All dataset, policy, synthetic alternative, owner training, GPU and production approvals remain false. Success in tokenization or technical contract validation never changes approvals. The 4B/0.6B synthetic-data flags remain false.

Retained Phase 3.3.12/3.3.14 defenses validate independent exact-boolean approvals, pinned model/config/package identity, dataset hashes, reviewed GPU/environment evidence and resource cleanup before trainable construction. Every public trainable model/Trainer/training/export entry point revalidates authorization. Unknown models, stale/missing/changed evidence, changed data/config, unbound/frozen models and invalid recovery identity are denied. The legacy load_model() entry point still explicitly denies.

Tests cover runtime, embedded notebook support and ZIP module surfaces. Real pre-authorization cells run with instrumented frozen forward checks while PEFT/datasets/Trainer constructors are denied. Normal and optimized Python verification ensures security checks do not disappear with assertions. New notebooks remove the old post-training cells and retain explicit denial at C/D, with E training/export flags false. Test approval fixtures exercise gate validation only; they do not authorize this repository or construct training objects.
