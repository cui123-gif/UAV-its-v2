"""One-to-one class-aware box voting on normalized xywh detections."""


def overlap(a, b):
    x, y, w, h = a
    xx, yy, ww, hh = b
    area = max(0, min(x + w, xx + ww) - max(x, xx)) * max(0, min(y + h, yy + hh) - max(y, yy))
    return area / (w*h + ww*hh - area) if area > 0 else 0.0


def vote(primary, secondary, unmatched=0.75):
    """Input rows are (class id, confidence, xywh). Return rows by descending score."""
    remaining = list(secondary)
    result = []
    for label, score, box in sorted(primary, key=lambda r: -r[1]):
        matches = ((overlap(box, other[2]), j) for j, other in enumerate(remaining)
                   if other[0] == label)
        value, index = max(matches, default=(0, None))
        if value < 0.4:
            result.append((label, round(score * unmatched, 4), box))
            continue
        _, other_score, other_box = remaining.pop(index)
        fused = [round((x * score + y * other_score) / (score + other_score), 4)
                 for x, y in zip(box, other_box)]
        result.append((label, round((score + other_score) / 2, 4), fused))
    result.extend((label, round(score * unmatched, 4), box) for label, score, box in remaining)
    return sorted(result, key=lambda r: -r[1])

def combine(views, rules):
    """Apply a fixed class routing table to one frame; do not pool unrelated labels."""
    result = []
    for label, keys in enumerate(rules):
        candidates = [[r for r in views[key] if r[0] == label] for key in keys]
        if len(candidates) == 1:
            result.extend(candidates[0])
        elif len(candidates) == 2:
            result.extend(vote(*candidates))
        else:
            raise ValueError("Each class needs one or two views")
    return sorted(result, key=lambda row: -row[1])
