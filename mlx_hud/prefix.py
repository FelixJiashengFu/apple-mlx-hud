"""One explicit, bounded, in-process prompt prefix. It never stores reply text."""

from __future__ import annotations

from itertools import takewhile
from operator import eq
from typing import NamedTuple

BUDGET = 256 << 20
MIN_SHARED = 16


def common_prefix(previous, current):
    """Reserve the final input token to produce the next logits, even on an exact hit."""
    return min(sum(takewhile(bool, map(eq, previous, current))), max(0, len(current) - 1))


class Entry(NamedTuple):
    scope: tuple
    ids: tuple
    layers: list
    nbytes: int


def trim_to(layers, count):
    offsets = {layer.offset for layer in layers}
    if len(offsets) != 1:
        return False
    offset = offsets.pop()
    if count > offset:
        return False
    amount = offset - count
    if amount:
        for layer in layers:
            if layer.trim(amount) != amount or layer.offset != count:
                return False
    return True


class PrefixSlot:
    """A cache is checked out once and returned only after a successful generation."""

    def __init__(self, cache_type, budget=BUDGET):
        self.cache_type = cache_type
        self.budget = budget
        self.entry = None

    def clear(self):
        self.entry = None

    def take(self, scope, ids):
        item, self.entry = self.entry, None
        if not item or item.scope != scope:
            return None, 0
        shared = common_prefix(item.ids, ids)
        if shared < MIN_SHARED or not trim_to(item.layers, shared):
            return None, 0
        return item.layers, shared

    def store(self, scope, ids, layers, size):
        self.clear()
        if len(ids) <= MIN_SHARED:
            return "short"
        if not layers or not all(type(c) is self.cache_type for c in layers):
            return "unsupported"
        if not size or size > self.budget:
            return "budget"
        if not trim_to(layers, len(ids)):
            return "offset"
        self.entry = Entry(scope, tuple(ids), layers, size)
        return "ready"

    def info(self):
        item = self.entry
        return {"prefix_tokens": len(item.ids), "prefix_bytes": item.nbytes} if item else {}
