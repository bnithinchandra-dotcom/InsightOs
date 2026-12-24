"""Strict adapter for HF token lists, BatchEncoding and explicitly requested batches."""
from collections.abc import Mapping
from numbers import Integral

def input_ids(result, *, batched=False):
    if isinstance(result, Mapping):
        if 'input_ids' not in result:
            raise TypeError('Tokenizer mapping lacks input_ids')
        result = result['input_ids']
    if hasattr(result, 'detach') and hasattr(result, 'tolist'):
        result = result.detach().cpu().tolist()
    elif hasattr(result, 'tolist'):
        result = result.tolist()
    def sequence(value):
        if not isinstance(value, (list, tuple)) or not value:
            raise TypeError('Expected nonempty token ID sequence')
        if any(isinstance(x, bool) or not isinstance(x, Integral) or x < 0 for x in value):
            raise TypeError('Token IDs must be nonnegative integers in a flat sequence')
        return list(value)
    if batched:
        if not isinstance(result, (list, tuple)) or not result:
            raise TypeError('Expected explicit nonempty batch')
        return [sequence(row) for row in result]
    return sequence(result)

def require_exact_parity(custom, hf_result):
    left, right = input_ids(custom), input_ids(hf_result)
    if left != right:
        first = next((i for i, (a,b) in enumerate(zip(left,right)) if a != b), min(len(left),len(right)))
        raise ValueError('chat template parity: ' + str(dict(custom_length=len(left), hf_length=len(right), first_difference=first, custom_window=left[max(0,first-3):first+4], hf_window=right[max(0,first-3):first+4])))
    return True
