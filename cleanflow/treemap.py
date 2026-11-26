"""Squarified treemap: rectangle area represents measured logical file size."""
from __future__ import annotations


def layout(weights: list[int], width: float, height: float):
    if width <= 0 or height <= 0:
        return []
    positive = sorted(((i, w) for i, w in enumerate(weights) if w > 0), key=lambda p: -p[1])
    total = sum(w for _, w in positive)
    if not total:
        return []
    pending = [(i, w * width * height / total) for i, w in positive]
    out = []
    x = y = 0.0
    def worst(row, side):
        if not row or side <= 0:
            return float('inf')
        a = [v for _, v in row]
        s = sum(a)
        return max(side**2 * max(a) / s**2, s**2 / (side**2 * min(a)))
    row = []
    pos = 0
    while pos < len(pending) or row:
        side = min(width, height)
        if pos < len(pending) and (not row or worst(row + [pending[pos]], side) <= worst(row, side)):
            row.append(pending[pos]); pos += 1
            continue
        area = sum(a for _, a in row)
        if width >= height:
            strip = area / height
            yy = y
            for i, a in row:
                h = a / strip
                out.append((i, x, yy, strip, h)); yy += h
            x += strip; width = max(0.0, width - strip)
        else:
            strip = area / width
            xx = x
            for i, a in row:
                w = a / strip
                out.append((i, xx, y, w, strip)); xx += w
            y += strip; height = max(0.0, height - strip)
        row = []
    return out
