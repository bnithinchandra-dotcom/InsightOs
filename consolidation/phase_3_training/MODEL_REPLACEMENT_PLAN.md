# Export, registration and role replacement

1. Freeze the accepted package, split manifests, dependency lock, tokenizer and configuration. Record the Kaggle image, GPU evidence, random seed and independent evaluation release. Obtain separate training authorization.
2. Train one role per run. Store intermediate checkpoints, adapter weights/config, exact base and tokenizer revisions, template and preprocessing source. Export the selected adapter and tokenizer. Record file hashes, dataset digests, validation metrics, checkpoint step and run ID in the artifact register.
3. Reload the adapter on the exact original base. Compare outputs for the frozen contract cases. Merge the accepted adapter in a new export directory at adequate precision. Record conversion tool version, command, output dtype, GGUF quantization and SHA-256. Test EOS, template rendering and contract predictions before and after conversion.
4. Register a versioned candidate Ollama tag for that role. Record its digest and the currently active role-to-tag mapping. Smoke-test it through an isolated backend instance using the same tool registry, specialist contracts and deterministic engines as production. Compare blinded evaluation outputs with the approved checkpoint and existing baseline.
5. After independent sign-off, change only the matching role assignment in a separately authorized deployment. Verify selection and backend execution traces. Roll back by restoring the captured role mapping and re-running the same cases. Keep original tags, historical weights, adapters and reports available throughout.

Stage 1 generates neither trained weights nor a deployable Ollama tag. The next artifact register entry belongs to an authorized checkpoint with measured evaluation results.
