"""Compare planar polylines; inputs must use the same projected coordinate system."""
import math
from bisect import bisect_right


def resample(points, count=32):
    """Return equally spaced samples along a nonzero-length planar route."""
    if not isinstance(count, int) or not 2 <= count <= 256:
        raise ValueError("sample count must be between 2 and 256")
    clean = []
    for p in points:
        if len(p) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in p):
            raise ValueError("each point must contain two finite numeric coordinates")
        p = tuple(map(float, p))
        if not clean or p != clean[-1]:
            clean.append(p)
    if len(clean) < 2:
        raise ValueError("route must have nonzero length")
    lengths = [0.0]
    for a, b in zip(clean, clean[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    total = lengths[-1]
    if not math.isfinite(total) or total <= 0:
        raise ValueError("invalid route length")
    out = [clean[0]]
    for k in range(1, count-1):
        d = total * (k/(count-1))
        i = min(bisect_right(lengths, d)-1, len(clean)-2)
        a, b = clean[i:i+2]
        t = (d-lengths[i])/(lengths[i+1]-lengths[i])
        out.append(tuple(x+(y-x)*t for x,y in zip(a,b)))
    out.append(clean[-1])
    return out, total


def normalize(points, count=32):
    sampled, length = resample(points, count)
    x, y = sampled[0]
    return [((a-x)/length, (b-y)/length) for a,b in sampled]


def dtw(a, b):
    """Minimum accumulated Euclidean alignment cost divided by total sample count."""
    if not a or not b:
        raise ValueError("empty alignment sequence")
    prev = [0.0] + [math.inf]*len(b)
    for p in a:
        curr = [math.inf]
        for j, q in enumerate(b, 1):
            curr.append(math.dist(p,q)+min(prev[j],curr[j-1],prev[j-1]))
        prev = curr
    return prev[-1]/(len(a)+len(b))


def compare(a,b,count=32,allow_reverse=False):
    """Translation/scale-invariant comparison; orientation is preserved."""
    first, second = normalize(a,count), normalize(b,count)
    forward = dtw(first,second)
    reverse = dtw(first,normalize(list(reversed(b)),count)) if allow_reverse else None
    return {"samples":count,"forward_cost":forward,"reverse_cost":reverse,
            "best_cost":min(forward,reverse) if reverse is not None else forward,
            "best_direction":"reverse" if reverse is not None and reverse < forward else "forward"}
