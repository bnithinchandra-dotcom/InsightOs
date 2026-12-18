# Root causes observed in actual data

- **8B:** 2,175 assistant turns are structurally valid, but 1,590 `continue` turns have no executable tool proposal or handoff. The old conceptual planning targets do not establish registered tool arguments or backend execution state.
- **4B:** 150 responses contain an IQR number and P90 recommendation unsupported by the displayed prompt. Earlier 300 lift and 150 Pearson corrections are arithmetically reproducible, while 45 original source fixtures remain unavailable.
- **0.6B:** 1,800 outputs satisfy the JSON plan schema and copy prompt-supplied chart candidates correctly. The prompt itself is synthetic model input and cannot prove that the referenced backend result exists.
- **Notebooks:** Phase 2 preflight assumed a native top-level `id` for 4B and 0.6B. Neither source format supplies one. It also mixed acceptance and authorization checks after several setup stages.
- **Integration:** The current source bundles lack trusted end-to-end backend result evidence. A schema-only integration test would overstate compatibility.
