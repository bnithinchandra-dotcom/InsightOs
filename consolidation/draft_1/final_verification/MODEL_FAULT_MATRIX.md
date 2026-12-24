# Model fault matrix

Date: 2026-12-19

## Focused verification

The model router and workflow suite passed 185 tests with one opt-in test skipped. Existing coverage includes bounded retry and classification for provider, timeout, malformed or empty model output, invalid structures, specialist relevance and presentation preservation.

## Live verification

Qwen3 4B Instruct completed a real local P90 relevance probe. It selected P90 `4.6` from supplied verified evidence in 30.22 seconds.

## Remaining

The complete cross-product of provider, timeout, malformed output, wrong identity, irrelevant interpretation, invalid presentation, memory pressure and process interruption is not fully live-tested. Fault testing that requires process or infrastructure interruption must use disposable infrastructure and must not terminate original application services.
