"""Tiny interval algebra on lists of (start, end) seconds."""
from typing import List, Tuple
import numpy as np

Region = Tuple[float, float]


def merge_regions(regs, gap: float = 0.0) -> List[Region]:
    regs = sorted((float(a), float(b)) for a, b in regs if float(b) > float(a))
    out: List[list] = []
    for a, b in regs:
        if out and a - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def intersect(A, B) -> List[Region]:
    A, B = merge_regions(A), merge_regions(B)
    i = j = 0
    out = []
    while i < len(A) and j < len(B):
        lo, hi = max(A[i][0], B[j][0]), min(A[i][1], B[j][1])
        if hi > lo:
            out.append((lo, hi))
        if A[i][1] < B[j][1]:
            i += 1
        else:
            j += 1
    return out


def subtract(A, B) -> List[Region]:
    A, B = merge_regions(A), merge_regions(B)
    out = []
    for a, b in A:
        cur = a
        for x, y in B:
            if y <= cur or x >= b:
                continue
            if x > cur:
                out.append((cur, x))
            cur = max(cur, y)
            if cur >= b:
                break
        if cur < b:
            out.append((cur, b))
    return out


def total(regs) -> float:
    return float(sum(b - a for a, b in regs))


def complement(regs, start: float, end: float) -> List[Region]:
    return subtract([(start, end)], regs)


def in_regions(times: np.ndarray, regs) -> np.ndarray:
    """Boolean mask: which times fall inside any (merged, sorted) region."""
    regs = merge_regions(regs)
    if not regs:
        return np.zeros(len(times), dtype=bool)
    starts = np.array([a for a, _ in regs])
    ends = np.array([b for _, b in regs])
    idx = np.searchsorted(starts, times, side="right") - 1
    ok = idx >= 0
    out = np.zeros(len(times), dtype=bool)
    out[ok] = times[ok] < ends[idx[ok]]
    return out
