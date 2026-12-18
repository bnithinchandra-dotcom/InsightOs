# Qwen3 8B corpus v2

**NOT TRAINING READY**

The versioned package contains 12 accepted train, 5 validation and 6 held-out records. It preserves the two Stage 1 accepted payloads. Twenty-one new reference targets were authored from five controlled synthetic workflow captures and five explicit state fixtures. Sixteen new records use live workflow evidence. Five use synthetic state fixtures. Zero new corrections, rejections or quarantines were required for this selected candidate set. The 1,799 historical quarantined examples retain their prior dispositions outside this package.

The deficits against the requested counts are 1,428 train, 175 validation and 174 held-out. This is an initial coverage corpus. It needs substantially more independent source groups and full analytics handoff coverage before training.

The capture scripts created isolated test accounts and synthetic CSV sources through the application APIs. Credentials are excluded. Successful completion targets require persisted EDA or report readback. The weather client timed out after 210 seconds. A narrowly scoped read-only database lookup confirmed its workflow failed and had zero task records. Its target reports that failure without claiming EDA completion.

Production evidence lives in app.models.conversation.ConversationMessage.metadata_json, app.models.workflow.WorkflowExecution and WorkflowTask, and app.models.eda_analysis. Conversation metadata carries structured_results and tool activities. Workflow tasks carry inputs, outputs, fingerprints, status, retries and errors. The relevant routes are POST /api/v1/chat/conversations/{id}/messages, GET /api/v1/chat/workflows/{id}, POST /api/v1/chat/analytics/executions, GET /api/v1/chat/workflows/{id}/tasks/{key}/analytics-result, and dataset file upload, normalize and EDA routes in backend/app/main.py. Trace capture identifies exact API paths and actual persisted IDs.

The builder uses SlimOrchestratorTurn, ToolRegistry.validate_proposal and the production system prompt builder. It checks source hashes, workflow identity and readbacks. The provenance and source group registers isolate traces by split. Cross-split source-group and workflow overlap is zero. The maximum normalized objective/response similarity is 0.6594 against a rejection threshold of 0.80. This lexical screen requires further human semantic review as the corpus expands.

Executed commands were build.py, verify_batches.py, evaluate_8b.py --controls and py_compile kaggle_probe.py in this directory. All completed successfully. Tokenizer verification checks exact template parity with Transformers, assistant content/EOS labels and length limits. Collator verification checks actual input and label tensors and masked padding within each split. Detailed measurements are in the corresponding JSON artifacts.

The evaluation extension contains 13 independent prompts. Thirteen structural controls passed and an unknown-tool control failed as expected. Fresh-model structural and semantic scores remain unmeasured.

Kaggle compatibility is blocked by unavailable authenticated Kaggle access and local CUDA. GPU memory, optimizer memory, update duration and checkpoint recovery are unmeasured. kaggle_probe.py implements two disposable optimizer updates with a checkpoint/reload boundary using the configured 8B QLoRA stack. It has passed Python compilation only.

Manual Kaggle setup requires an authenticated notebook with Internet enabled and a CUDA 12.8 GPU image with Python 3.11. Attach phase_3_training as /kaggle/input/insightos-phase3. Install requirements-linux-py311.lock in an isolated environment, verify the assigned device and free VRAM, then run python /kaggle/input/insightos-phase3/8b_corpus_v2/kaggle_probe.py. Retain probe_results.json and checkpoint files from the working directory for independent review. Accelerator assignment and sufficient VRAM must be measured in that session.

Remaining work is to expand independent workflows toward the split targets, cover actual analytics interpretation handoffs and retry transitions, complete semantic review, execute the bounded Kaggle probe and verify checkpoint recovery. Training authorization is false.
