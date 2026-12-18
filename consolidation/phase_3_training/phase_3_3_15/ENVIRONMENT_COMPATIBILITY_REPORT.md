# Environment compatibility

LOCAL_ENVIRONMENT.json records actual local package metadata, separate inference/training dependency closures and a static API inspection without Trainer instantiation. Local host is Windows, Python 3.14, Torch 2.14.0+cpu and Transformers 4.57.3. This is not the Kaggle environment. Tokenizer-only tests pass; CUDA NF4 and full inference compatibility are not established locally.

Kaggle notebooks inspect installed versions, active dependency closure conflicts, Qwen3 support, each CUDA device and frozen NF4 Linear4bit(16,16) forward probes. No package versions are silently changed. Differences from the earlier Python 3.13/Torch 2.11+cu130 image are reported. Linux CUDA, dependency/import compatibility and real kernel success are required; no global pip-check error automatically denies inference for unrelated consumers. Training API validation is independent and occurs without importing Trainer or constructing training objects. Prior wheel_api_evidence.json is inherited historical wheel-source evidence, not a new Kaggle measurement.

The prior Transformers 5.20.2 source inspection reports the preserved warmup_ratio training API blocker. No automatic translation or downgrade was introduced. Current Kaggle compatibility remains NOT TESTED.
