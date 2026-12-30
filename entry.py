"""Passenger rail sketch for the public Beat the Slime Mould benchmark.

Start with either a ring or a tree. Cross-town links straighten trips and
protect critical segments. Gentle bends bring busy blocks inside walking
distance, then small branch lines fill remaining coverage gaps.
Only the supplied population and peak coordinates are used.
"""

import json
import sys
import os

# A city is small. Keep linear algebra single threaded and deterministic
# even when the caller usually gives these libraries a larger thread pool.
for variable in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
):
    os.environ[variable] = "1"

import numpy as np
from scipy.spatial.distance import cdist
from scipy.spatial import cKDTree
from scipy.sparse.csgraph import floyd_warshall

RADIUS = 0.999
INF = 1.0e8


def norm(x):
    return np.sqrt(np.sum(x * x, axis=-1))


def pair(i, j):
    return (i, j) if i < j else (j, i)


def corridor(q, a, b):
    """Which centers lie within walk distance along each segment?"""
    x = q[..., 0] - a[..., 0]
    y = q[..., 1] - a[..., 1]
    dx = b[..., 0] - a[..., 0]
    dy = b[..., 1] - a[..., 1]
    t = np.clip((dx * x + dy * y) / np.maximum(1e-18, dx * dx + dy * dy), 0.0, 1.0)
    return (x - dx * t) ** 2 + (y - dy * t) ** 2 <= RADIUS**2


def circuit(d, seed):
    """Cheapest insertion with alternating start points, then 2-opt."""
    n = len(d)
    unused = np.ones(n, dtype=bool)
    loop = np.array([seed % n])
    unused[loop] = False
    for k in range(n - 1):
        rem = np.flatnonzero(unused)
        nxt = np.roll(loop, -1)
        nearer = d[rem[:, None], loop]
        extra = nearer + d[rem[:, None], nxt] - d[loop, nxt]
        if seed % 3 == 0:
            i = np.argmax(nearer.min(axis=1))
            j = np.argmin(extra[i])
        elif seed % 3 == 1 and k > 0:
            regret = np.sort(extra, axis=1)
            i = np.argmax(regret[:, 1] - regret[:, 0])
            j = np.argmin(extra[i])
        else:
            i, j = divmod(int(np.argmin(extra)), len(loop))
        loop = np.insert(loop, j + 1, rem[i])
        unused[rem[i]] = False
    for _ in range(3 * n):
        nxt = np.roll(loop, -1)
        lengths = d[loop, nxt]
        change = d[loop[:, None], loop] + d[nxt[:, None], nxt] - lengths[:, None] - lengths
        i, j = divmod(int(np.argmin(np.triu(change, 2))), n)
        if j < i + 2 or change[i, j] >= -1e-7:
            break
        loop[i + 1 : j + 1] = loop[i + 1 : j + 1][::-1]
    return sorted(pair(int(a), int(b)) for a, b in zip(loop, np.roll(loop, -1)))


class Atlas:
    def __init__(self, city):
        self.xy = xy = np.asarray(city["peaks"], float)
        self.n = n = len(xy)
        data = np.asarray(city["people"], float)
        self.millions = data[:, 2].sum() / 1e6
        self.q = data[:, :2]
        self.pop = pop = data[:, 2] / data[:, 2].sum()
        self.tree = cKDTree(self.q)
        self.D = D = cdist(xy, xy)
        self.ii, self.jj = np.triu_indices(n, 1)
        self.od = D[self.ii, self.jj]
        radial = norm(xy)
        weights = 1.5 - 0.65 * radial / max(10.0, radial.max()) - 0.4 * np.arange(n) / n
        weights = weights[self.ii] * weights[self.jj]
        self.avg = (0.4 / len(weights) + 0.6 * weights / weights.sum()) / self.od
        self.hub0 = np.zeros(len(pop), bool)
        for z in xy:
            self.hub0[self.tree.query_ball_point(z, RADIUS)] = True
        self.hits = {}
        self.bonus = np.zeros_like(D)
        for i, j in zip(self.ii, self.jj):
            i, j = int(i), int(j)
            if D[i, j] > 18:
                continue
            ids = self.local(xy[i], xy[j], 1.02)
            riders = ids[corridor(self.q[ids], xy[i], xy[j]) & ~self.hub0[ids]]
            self.hits[i, j] = riders
            self.bonus[i, j] = self.bonus[j, i] = pop[riders].sum()

    def local(self, a, b, width):
        at = self.tree.query_ball_point((a + b) * 0.5, 0.5 * norm(a - b) + width)
        return np.array(sorted(at), dtype=np.int32)

    def cover(self, edges):
        added = self.hub0.copy()
        for e in edges:
            if e in self.hits:
                added[self.hits[e]] = True
            else:
                added |= corridor(self.q, self.xy[e[0]], self.xy[e[1]])
        return added

    def distances(self, edges):
        graph = np.full_like(self.D, np.inf)
        i, j = np.array(edges).T
        graph[i, j] = graph[j, i] = self.D[i, j]
        return floyd_warshall(graph, directed=False)

    def metric(self, d):
        return float(d[self.ii, self.jj] @ self.avg)

    def improve(self, edges, limit):
        d = self.distances(edges)
        D = self.D
        A, B = self.ii, self.jj
        for _ in range(35):
            if self.metric(d) <= limit:
                break
            before = d[A, B]
            improvement = before - self.od
            score = improvement / (self.od + 1) ** 1.27
            batch = np.argsort(-score, kind="stable")[:124]
            batch = batch[score[batch] > 0.04]
            if not len(batch):
                break
            a = A[batch, None]
            b = B[batch, None]
            w = self.od[batch, None]
            via = np.minimum(d[a, A] + d[b, B], d[a, B] + d[b, A]) + w
            gains = np.maximum(0, before - via) @ self.avg
            price = w[:, 0] - 0.25 * np.minimum(w[:, 0], self.bonus[a[:, 0], b[:, 0]] * 135.0)
            k = batch[int(np.argmax(gains / price))]
            i, j = int(A[k]), int(B[k])
            edges.append((i, j))
            t = d[:, i, None] + D[i, j] + d[j, None, :]
            d = np.minimum(d, np.minimum(t, t.T))
        return sorted(edges)

    def bridges(self, edges, d):
        """Use the length of vulnerable paths, with all peak districts counted."""
        import networkx as nx

        g = nx.Graph()
        g.add_nodes_from(range(self.n))
        g.add_edges_from(edges)
        raw = sorted(pair(a, b) for a, b in nx.bridges(g))
        if not raw:
            return 0.0, np.zeros(len(self.ii))
        x, y = np.array(raw).T
        side = d[:, x] < d[:, y]
        cost = self.D[x, y]
        return cost.sum(), (side[self.ii] != side[self.jj]) @ cost

    def treelines(self, price, limit, cut, importance):
        from scipy.sparse.csgraph import minimum_spanning_tree

        t = minimum_spanning_tree(price).tocoo()
        edges = sorted(pair(int(a), int(b)) for a, b in zip(t.row, t.col))
        d = self.distances(edges)
        length = sum(self.D[e] for e in edges)
        A, B = self.ii, self.jj
        baseprice = price[A, B]
        for _ in range(40):
            risk, protection = self.bridges(edges, d)
            detour = self.metric(d)
            gap = risk - cut * length
            if detour <= limit and gap <= 1.0e-8:
                break
            before = d[A, B]
            # candidate links serving both goals are especially useful
            access = np.maximum(0, before - self.od) / (self.od + 0.6)
            credit = np.minimum(protection, max(0, gap))
            likely = access + 1.3 * credit / self.od
            sample = np.argsort(-likely, kind="stable")[:145]
            sample = sample[access[sample] > 0.012]
            if not len(sample):
                break
            a = A[sample, None]
            b = B[sample, None]
            w = self.od[sample, None]
            via = np.minimum(d[a, A] + d[b, B], d[a, B] + d[b, A]) + w
            gains = np.maximum(0, before - via) @ self.avg
            utility = importance * np.minimum(gains, max(0.0015, detour - limit))
            reward = np.maximum(credit[sample], np.minimum(0.001, protection[sample]))
            if gap > 0:
                reward += np.minimum(gap * 0.12, protection[sample] * 0.06)
            k = sample[int(np.argmax((utility + reward) / baseprice[sample]))]
            i, j = int(A[k]), int(B[k])
            edges.append((i, j))
            t = d[:, i, None] + self.D[i, j] + d[j, None, :]
            d = np.minimum(d, np.minimum(t, t.T))
            length += self.D[i, j]
        return sorted(edges)

    def plans(self, limit, cut):
        offered = set()
        for bias in [0, 70.0, 145.0]:
            price = self.D - np.minimum(self.D * 0.33, self.bonus * bias)
            for emphasis in [18.0, 140.0, 600.0]:
                route = self.treelines(price, limit, cut, emphasis)
                frozen = tuple(route)
                if frozen not in offered:
                    offered.add(frozen)
                    yield route
        for seed in range(5):
            route = self.improve(circuit(self.D, seed * 7), limit)
            frozen = tuple(route)
            if frozen not in offered:
                offered.add(frozen)
                yield route

    def trim(self, edges, limit, cut):
        """Remove expansions whose service can already be provided by other links."""
        while True:
            _, protected = self.bridges(edges, self.distances(edges))
            candidates = []
            for e, h in enumerate(edges):
                if protected[self.num[h]] > 0:
                    continue
                saving = self.D[h] - self.bonus[h] * 120.0
                if saving <= 0:
                    continue
                short = edges[:e] + edges[e + 1 :]
                d = self.distances(short)
                if self.metric(d) > limit:
                    continue
                left, _ = self.bridges(short, d)
                if left > cut * sum(self.D[k] for k in short) + 1e-8:
                    continue
                candidates.append((saving, short))
            if not candidates:
                return edges
            edges = max(candidates)[1]

    def exchange(self, edges, limit, cut):
        """Try one cheaper alignment at a time. Preserve all three safeguards."""
        A, B = self.ii, self.jj
        for _ in range(8):
            changes = []
            length = sum(self.D[k] for k in edges)
            kept = self.pop[self.cover(edges)].sum()
            for u, old in enumerate(edges):
                short = edges[:u] + edges[u + 1 :]
                d = self.distances(short)
                before = d[A, B]
                finite = np.isfinite(before)
                try_edge = (self.od < self.D[old] - 0.15) & (before > self.od * 1.02)
                if not finite.all():
                    try_edge &= ~finite
                else:
                    # Prioritize local changes at one of the replaced endpoints.
                    try_edge &= (
                        (A == old[0])
                        | (B == old[0])
                        | (A == old[1])
                        | (B == old[1])
                        | (before > 2.0 * self.od)
                    )
                idx = np.flatnonzero(try_edge)
                if not len(idx):
                    continue
                if len(idx) > 46:
                    score = (
                        (before[idx] - self.od[idx]) / self.od[idx]
                        if finite.all()
                        else -self.od[idx]
                    )
                    idx = idx[np.argsort(-score, kind="stable")[:46]]
                a = A[idx, None]
                b = B[idx, None]
                w = self.od[idx, None]
                tentative = np.minimum(
                    before, np.minimum(d[a, A] + d[b, B], d[a, B] + d[b, A]) + w
                )
                good = idx[tentative @ self.avg < limit]
                if not len(good):
                    continue
                for i in good[np.argsort(self.od[good], kind="stable")[:5]]:
                    new = int(A[i]), int(B[i])
                    newlength = length - self.D[old] + self.D[new]
                    gain = length - newlength
                    no = short + [new]
                    access = self.pop[self.cover(no)].sum() - kept
                    value = gain + access * 245.0
                    if value < 0.15:
                        continue
                    changes.append((value, newlength, no))
            for value, size, plan in sorted(changes, reverse=True):
                if self.bridges(plan, self.distances(plan))[0] <= size * cut + 1e-8:
                    edges = sorted(plan)
                    break
            else:
                break
        return self.trim(edges, limit, cut)

    def backbone(self, limit, cut=0.0):
        candidates = []
        for edges in self.plans(limit, cut):
            used = self.pop[self.cover(edges)].sum()
            length = sum(self.D[t] for t in edges)
            candidates.append((length - used * 270, edges))
        self.num = {(a, b): h for h, (a, b) in enumerate(zip(self.ii, self.jj))}
        options = []
        for _, plan in sorted(candidates)[:6]:
            small = self.trim(plan, limit, cut)
            value = sum(self.D[h] for h in small) - self.pop[self.cover(small)].sum() * 284.0
            options.append((value, small))
        seen = set()
        for _, plan in sorted(options):
            if tuple(plan) in seen:
                continue
            seen.add(tuple(plan))
            yield self.exchange(plan, limit, cut)
            if len(seen) == 3:
                return

    def targets(self):
        # For denser urban areas plan more capacity near homes, tighter
        # travel times and extra redundancy.
        m = self.millions
        pop = self.pop
        core = float(pop[norm(self.q) < 10.0].sum())
        compact = max(0.0, min(1.0, (core - 0.34) / 0.24))
        dense = max(0.0, min(1.0, ((pop * pop).sum() * 1000.0 - 0.79) / 0.48))
        scale = max(0.0, min(1.0, (m - 2.75) / 3.50))
        goal = 0.575 + 0.165 * scale + 0.024 * compact + 0.158 * dense
        goal = min(0.790, max(0.59, goal))
        if dense < 0.65:
            goal = min(0.751, goal)
        limit = 1.358 + 0.071 * max(0.0, min(1.0, (5.5 - m) / 2.65))
        cut = 0.232 * max(0.0, min(1.0, (4.6 - m) / 1.75))
        # A region with several distant centers may need longer feeder trips.
        # Weight the tradeoff using the share and absolute size of the inner city.
        inner = float(pop[norm(self.q) < 17.0].sum())
        strength = np.clip(max((inner - 0.45) / 0.235, (inner * m - 4.0) / 6.0), 0.0, 1.0)
        goal = (0.579 + 0.019 * dense) * (1.0 - strength) + strength * goal
        limit = max(limit, 1.436 - 0.078 * strength)
        cut = max(cut, 0.126 * (1 - strength))
        return limit, cut, goal

    def junctions(self, edges, limit, cut):
        """Merge two exits into a shared right of way when this saves track.
        Propose a three-way junction at a geometric median, then test access,
        route lengths and single-link failures before changing the topology.
        """
        from itertools import combinations
        import networkx as nx

        xy = self.xy.copy()
        links = list(edges)
        count = np.zeros(len(self.q), int)
        hits = {}

        def hit(a, b):
            ids = self.local(a, b, 1.02)
            return ids[corridor(self.q[ids], a, b)]

        for i, j in links:
            hits[i, j] = hit(xy[i], xy[j])
            count[hits[i, j]] += 1
        tests = []
        for i, p in enumerate(xy):
            near = sorted(a if b == i else b for a, b in edges if i in (a, b))
            for j, k in combinations(near, 2):
                z = xy[[i, j, k]]
                cost = self.D[i, j] + self.D[i, k]
                if (z[1] - p) @ (z[2] - p) < -0.40 * self.D[i, j] * self.D[i, k]:
                    continue
                v = z.mean(axis=0)
                for _ in range(18):
                    w = 1.0 / np.maximum(norm(z - v), 1.0e-7)
                    v = (w @ z) / w.sum()
                d = norm(z - v)
                if d.min() < 0.14 or d.sum() > cost - 0.05:
                    continue
                tests.append((float(cost - d.sum()), i, j, k, v))
        changed = 0
        for _, i, j, k, v in sorted(tests, key=lambda e: -e[0]):
            gone = (pair(i, j), pair(i, k))
            if any(e not in links for e in gone):
                continue
            z = xy[[i, j, k]]
            direct = self.D[i, j] + self.D[i, k]
            before = self.pop[count > 0].sum()
            for e in gone:
                count[hits[e]] -= 1
            candidates = []
            for a in (1.0, 0.7, 0.4):
                move = xy[i] + a * (v - xy[i])
                d = norm(z - move)
                rows = [hit(move, y) for y in z]
                served = np.unique(np.concatenate(rows))
                change = (
                    self.pop[count > 0].sum()
                    + self.pop[served[count[served] == 0]].sum()
                    - before
                )
                value = direct - d.sum() + 430.0 * min(change, 0.0) + 175.0 * max(change, 0.0)
                if value > 0.035:
                    candidates.append((value, move, rows))
            h = len(xy)
            join = [(i, h), (j, h), (k, h)]
            fresh = [e for e in links if e not in gone] + join
            g = nx.Graph()
            g.add_edges_from(fresh)
            weak = sorted(pair(a, b) for a, b in nx.bridges(g))
            for value, new, rows in sorted(candidates, key=lambda e: -e[0]):
                nxt = np.vstack((xy, new))
                s, t = np.array(fresh).T
                lens = norm(nxt[s] - nxt[t])
                if weak:
                    a, b = np.array(weak).T
                    if norm(nxt[a] - nxt[b]).sum() > cut * lens.sum() + 1e-9:
                        continue
                distance = np.full((h + 1, h + 1), np.inf)
                distance[s, t] = distance[t, s] = lens
                if self.metric(floyd_warshall(distance, directed=False)) > limit:
                    continue
                for key, row in zip(join, rows):
                    hits[key] = row
                    count[row] += 1
                xy = nxt
                links = fresh
                changed += 1
                break
            else:
                for e in gone:
                    count[hits[e]] += 1
            if changed == 12:
                break
        return xy, links

    def shape(self, xy, edges, stretch, price):
        """Allow small two-leg or parallel offsets where extra riders justify them."""
        corridors = []
        count = np.zeros(len(self.q), np.int32)
        for i, j in edges:
            a, b = xy[i], xy[j]
            length = norm(a - b)
            around = self.local(a, b, min(3.0, 1.12 + length * 0.145))
            take = corridor(self.q[around], a, b)
            count[around[take]] += 1
            corridors.append((length, around, take))
        pts = xy.tolist()
        out = []
        for k in np.argsort([-e[0] for e in corridors], kind="stable"):
            length, around, take = corridors[k]
            i, j = edges[k]
            a, b = xy[i], xy[j]
            count[around[take]] -= 1
            free = around[count[around] == 0]
            base = self.pop[free[corridor(self.q[free], a, b)]].sum()
            side = np.array([a[1] - b[1], b[0] - a[0]]) / length
            ts = np.arange(10, 91, 5) * 0.01
            offsets = np.linspace(-1, 1, 37)
            t, h = np.meshgrid(ts, offsets, indexing="ij")
            x = t.ravel()[:, None]
            heights = h.ravel()[:, None] * np.minimum(
                1.6, length * np.sqrt(stretch * 2 * x * (1 - x))
            )
            y = np.maximum(x, 1 - x)
            st = np.minimum(x, y)
            left = np.vstack([x, st[x[:, 0] < 0.5]])
            right = np.vstack([x, y[x[:, 0] < 0.5]])
            halves = np.vstack([heights, heights[x[:, 0] < 0.5] * 0.7])
            p = np.clip(a + left * (b - a) + halves * side, -30.49, 30.49)
            q = np.clip(a + right * (b - a) + halves * side, -30.49, 30.49)
            cost = norm(p - a) + norm(q - p) + norm(b - q) - length
            valid = (cost > 1e-5) & (cost < stretch * length)
            p, q, cost = p[valid], q[valid], cost[valid]
            if len(p) and len(free):
                z = self.q[free]
                hit = (
                    corridor(z, a, p[:, None, :])
                    | corridor(z, p[:, None, :], q[:, None, :])
                    | corridor(z, q[:, None, :], b)
                )
                more = hit @ self.pop[free] - base
                num = int(np.argmax(more - cost * price))
            if len(p) and len(free) and more[num] - cost[num] * price > 1e-6:
                whole = self.q[around]
                new = (
                    corridor(whole, a, p[num])
                    | corridor(whole, p[num], q[num])
                    | corridor(whole, q[num], b)
                )
                count[around[new]] += 1
                out.append((i, len(pts)))
                pts.append(p[num].tolist())
                if norm(q[num] - p[num]) > 1e-6:
                    out.append((len(pts) - 1, len(pts)))
                    pts.append(q[num].tolist())
                out.append((len(pts) - 1, j))
            else:
                out.append((i, j))
                count[around[take]] += 1
        return pts, out

    def branches(self, pts, edges, target):
        """Score short branch termini at the intersections of walking catchments."""
        from collections import defaultdict

        aa, bb = np.array(pts)[np.asarray(edges)].transpose(1, 0, 2)
        z = self.q
        served = np.zeros(len(z), bool)
        for a, b in zip(aa, bb):
            keep = self.local(a, b, 1.02)
            served[keep[corridor(z[keep], a, b)]] = True
        rate = float(self.pop[served].sum())
        if rate >= target:
            return pts, edges
        priority = np.argsort(-self.pop * (~served), kind="stable")
        rem = priority[~served[priority]][:1720]
        waiting = z[rem]
        pop = self.pop[rem].copy()
        tree = cKDTree(waiting)
        delta = bb - aa
        lens = np.sum(delta * delta, axis=1)

        def nearest(q):
            which = []
            feet = []
            for j in range(0, len(q), 400):
                r = q[j : j + 400, None, :]
                t = np.clip(((r - aa) * delta).sum(axis=2) / np.maximum(1.0e-12, lens), 0, 1)
                foot = aa + t[..., None] * delta
                k = np.argmin(((r - foot) ** 2).sum(axis=2), axis=1)
                which.append(k)
                feet.append(foot[np.arange(len(k)), k])
            return np.concatenate(which), np.vstack(feet)

        _, close = nearest(waiting)
        ends = waiting + (close - waiting) * RADIUS / norm(close - waiting)[:, None]
        pairs = np.array(sorted(tree.query_pairs(2 * RADIUS - 1.0e-6)), dtype=int)
        if len(pairs):
            x, y = waiting[pairs[:, 0]], waiting[pairs[:, 1]]
            dif = y - x
            mid = (x + y) * 0.5
            u = (RADIUS / np.maximum(norm(dif), 1.0e-10)) ** 2 - 0.25
            rot = np.column_stack((-dif[:, 1], dif[:, 0])) * np.sqrt(np.maximum(0, u))[:, None]
            ends = np.vstack((ends, mid + rot, mid - rot))
        ends = np.clip(ends, -30.48, 30.48)
        which, feet = nearest(ends)
        length = norm(ends - feet)
        # A branch can feed a later branch. Update only the catchments whose
        # nearest connection moves, and replace a segment by its junctions once.
        reach = np.zeros((len(ends), len(rem)), bool)
        gain = np.zeros(len(ends))

        def refresh(sub):
            if not len(sub):
                return
            near = tree.query_ball_point((ends[sub] + feet[sub]) / 2, length[sub] * 0.5 + 1.001)
            r = np.repeat(sub, [len(members) for members in near])
            col = np.concatenate(near).astype(int)
            ok = corridor(waiting[col], feet[r], ends[r])
            reach[sub, :] = False
            gain[sub] = 0.0
            rr = r[ok]
            cc = col[ok]
            reach[rr, cc] = True
            np.add.at(gain, rr, pop[cc])

        refresh(np.arange(len(ends)))
        segments = list(edges)
        junctions = defaultdict(dict)
        for _ in range(400):
            k = int(np.argmax(gain / (length + 0.05)))
            if gain[k] < 1.0e-9:
                break
            a, b = segments[which[k]]
            f = feet[k].copy()
            dest = ends[k].copy()
            parent = int(which[k])
            if norm(f - pts[a]) < 1.0e-7:
                join = a
            elif norm(f - pts[b]) < 1.0e-7:
                join = b
            else:
                where = round(float(norm(f - pts[a])), 8)
                if where not in junctions[parent]:
                    junctions[parent][where] = len(pts)
                    pts.append(f.tolist())
                join = junctions[parent][where]
            new = len(segments)
            segments.append((join, len(pts)))
            pts.append(dest.tolist())
            entered = np.flatnonzero(reach[k] & (pop > 0))
            rate += float(pop[entered].sum())
            if rate >= target:
                break
            for q in entered:
                gain[reach[:, q]] -= pop[q]
            pop[entered] = 0
            v = dest - f
            a0 = np.clip(((ends - f) @ v) / max(1.0e-12, float(v @ v)), 0, 1)
            newfoot = f + a0[:, None] * v
            distance = norm(ends - newfoot)
            use = np.flatnonzero((distance < length - 1.0e-6) & (distance > 0.001))
            length[use] = distance[use]
            which[use] = new
            feet[use, :] = newfoot[use]
            refresh(use)
        out = []
        for i, (a, b) in enumerate(segments):
            chain = [a] + [u for _, u in sorted(junctions[i].items())] + [b]
            out.extend(zip(chain, chain[1:]))
        return pts, out

    def streamline(self, pts, edges, goal):
        """Shorten feeder branches and straighten bends, retaining catchments.
        For interior junctions keep all connecting peak paths at least as short.
        """
        pts = np.array(pts, dtype=float)
        link = np.array(edges, dtype=int)
        attached = [set() for _ in pts]
        counts = np.zeros(len(self.q), np.int32)
        hit = [None] * len(edges)

        def renew(k):
            a, b = pts[link[k]]
            cells = self.local(a, b, 1.01)
            hh = cells[corridor(self.q[cells], a, b)]
            hit[k] = hh
            counts[hh] += 1

        for k, (i, j) in enumerate(edges):
            attached[i].add(k)
            attached[j].add(k)
            renew(k)
        active = set(range(len(edges)))

        def prune():
            weight = self.pop[counts > 0].sum()
            while weight >= goal:
                longest = 0.0
                choice = None
                for i in range(self.n, len(pts)):
                    if len(attached[i]) != 1:
                        continue
                    k = next(iter(attached[i]))
                    cost = norm(pts[link[k, 0]] - pts[link[k, 1]])
                    if cost <= longest:
                        continue
                    loss = self.pop[hit[k][counts[hit[k]] == 1]].sum()
                    if weight - loss >= goal:
                        choice = (k, loss)
                        longest = cost
                if choice is None:
                    break
                k, loss = choice
                counts[hit[k]] -= 1
                active.remove(k)
                for i in link[k]:
                    attached[i].remove(k)
                weight -= loss

        prune()
        trees = set(active)
        degree = np.array([len(x) for x in attached])
        stack = [i for i in range(self.n, len(pts)) if degree[i] == 1]
        while stack:
            i = stack.pop()
            for k in sorted(attached[i] & trees):
                trees.remove(k)
                u, v = link[k]
                j = v if i == u else u
                degree[j] -= 1
                if j >= self.n and degree[j] == 1:
                    stack.append(j)
        ang = np.arange(16) * np.pi / 8
        unit = np.column_stack((np.cos(ang), np.sin(ang)))
        steps = np.array([0.008, 0.02, 0.05, 0.1, 0.18, 0.29, 0.45, 0.73, 1.1, 1.7])
        offsets = (steps[:, None, None] * unit[None, :, :]).reshape(-1, 2)
        for sweep in range(3):
            order = range(self.n, len(pts))
            for i in order if sweep % 2 == 1 else reversed(order):
                idx = sorted(attached[i])
                if not 1 <= len(idx) <= 5:
                    continue
                v = pts[i]
                q = pts[[a if i == b else b for a, b in link[idx]]]
                old = norm(q - v)
                keep = np.array([k in trees for k in idx])
                if keep.sum() > 2:
                    continue
                trials = [v + offsets]
                for a in q:
                    trials.append(v + np.linspace(0.04, 0.999, 22)[:, None] * (a - v))
                if len(q) > 1:
                    left, right = q[keep] if keep.sum() == 2 else q[:2]
                    trials.append(left + (right - left) * np.linspace(0.03, 0.97, 25)[:, None])
                    mid = left + (right - left) * np.clip(
                        float((v - left) @ (right - left))
                        / max(1.0e-8, float((right - left) @ (right - left))),
                        0.0,
                        1.0,
                    )
                    trials.append(v + np.linspace(0.04, 1.0, 21)[:, None] * (mid - v))
                test = np.clip(np.vstack(trials), -30.49, 30.49)
                lens = norm(test[:, None] - q)
                valid = (lens.min(axis=1) > 0.015) & (lens.sum(axis=1) < old.sum() - 1.0e-5)
                if any(keep):
                    valid &= lens[:, keep].sum(axis=1) <= old[keep].sum() + 1.0e-8
                if not valid.any():
                    continue
                test = test[valid]
                cost = lens[valid].sum(axis=1)
                for k in idx:
                    counts[hit[k]] -= 1
                cells = np.unique(np.concatenate([hit[k] for k in idx]))
                protect = self.q[cells[counts[cells] == 0]]
                if len(protect):
                    have = corridor(protect, test[:, None, :], q[0])
                    for end in q[1:]:
                        have |= corridor(protect, test[:, None, :], end)
                    cost[~np.all(have, axis=1)] = INF
                k = int(np.argmin(cost))
                if cost[k] < INF:
                    pts[i] = test[k]
                    for h in idx:
                        renew(h)
                else:
                    for h in idx:
                        counts[hit[h]] += 1
            prune()
        used = sorted({i for k in active for i in edges[k]})
        assert used[: self.n] == list(range(self.n))
        num = {u: j for j, u in enumerate(used)}
        return pts[used].tolist(), [
            (num[edges[k][0]], num[edges[k][1]]) for k in sorted(active)
        ]

    def complete(self, xy, edges, target, limit, stretch, price):
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import dijkstra

        pts, shaped = self.shape(xy, edges, stretch, price)
        pts, links = self.branches(pts, shaped, target)
        pts, links = self.streamline(pts, links, target)
        xy = np.asarray(pts)
        a, b = xy[np.array(links)].transpose(1, 0, 2)
        length = float(norm(a - b).sum())
        served = np.zeros(len(self.q), bool)
        for p, q in zip(a, b):
            where = self.local(p, q, 1.02)
            served[where[corridor(self.q[where], p, q)]] = True
        loss = max(0.0, target - self.pop[served].sum())
        # Check paths again after bending or merging track. Only keep
        # extra curvature when its coverage gain pays for the travel time.
        graph = csr_matrix((norm(a - b), np.array(links).T), shape=(len(pts), len(pts)))
        detour = self.metric(dijkstra(graph, directed=False, indices=np.arange(self.n)))
        penalty = 1800.0 * max(0.0, detour - limit - 0.031)
        return length + 6000.0 * loss + penalty, {
            "nodes": pts,
            "links": links,
            "peaks": list(range(self.n)),
        }

    def design(self):
        limit, cut, target = self.targets()
        choices = []
        ranked = []
        for edges in self.backbone(limit, cut):
            nodes, shared = self.junctions(edges, limit, cut)
            for xy, links in [(self.xy, edges)] + (
                [(nodes, shared)] if len(nodes) > self.n else []
            ):
                plan = self.complete(xy, links, target, limit, 0.037, 0.006)
                choices.append(plan)
                ranked.append((plan[0], xy, links))
        for _, xy, links in sorted(ranked, key=lambda x: x[0])[:3]:
            for stretch, price in [(0.077, 0.0028), (0.121, 0.0016)]:
                choices.append(self.complete(xy, links, target, limit, stretch, price))
        return min(choices, key=lambda trial: trial[0])[1]


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf8") as f:
        city = json.load(f)
    plan = Atlas(city).design()
    with open(sys.argv[2], "w", encoding="utf8") as f:
        json.dump(plan, f, separators=(",", ":"))
