"""Independently check the published scores with GEOS interpolation and SciPy shortest paths."""

import csv

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial.distance import cdist
from scipy.stats import rankdata
from shapely import LineString, get_coordinates, line_interpolate_point

from .corpus import ROOT, SAMPLES, load_corpus


def sample(points):
    line = LineString(points)
    fractions = np.linspace(0.0, 1.0, SAMPLES)
    xy = get_coordinates(line_interpolate_point(line, fractions, normalized=True))
    return (xy - xy[0]) / line.length


def edges():
    cells = np.arange(SAMPLES * SAMPLES).reshape(SAMPLES, SAMPLES)
    # Each grid edge moves down, right, or diagonally toward the final cell.
    starts = np.concatenate((cells[:-1, :].ravel(), cells[:, :-1].ravel(), cells[:-1, :-1].ravel()))
    ends = np.concatenate((cells[1:, :].ravel(), cells[:, 1:].ravel(), cells[1:, 1:].ravel()))
    return starts, ends


def grid_cost(a, b, starts, ends):
    costs = cdist(a, b, metric="euclidean").ravel()
    graph = csr_matrix((costs[ends], (starts, ends)), shape=(costs.size, costs.size))
    distance = dijkstra(graph, directed=True, indices=0)[-1]
    return (costs[0] + distance) / (len(a) + len(b))


def verify():
    rivers = load_corpus()
    names = sorted(rivers)
    with (ROOT / "results.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    saved = {(r["query"], r["candidate"]): r for r in rows}
    pairs = {(q, c) for q in names for c in names}
    if saved.keys() != pairs or len(rows) != len(pairs):
        raise ValueError("The results table must contain each ordered pair exactly once.")
    starts, ends = edges()
    variations = {name: (sample(v["10m"]), sample(v["10m"][::-1])) for name, v in rivers.items()}
    max_error = 0.0
    for query in names:
        coarse = rivers[query]["50m"]
        a = sample(coarse)
        shape_scores, distances = [], []
        for candidate in names:
            row = saved[query, candidate]
            forward, reverse = (grid_cost(a, v, starts, ends) for v in variations[candidate])
            best = min(forward, reverse)
            for key, cost in (("forward_cost", forward), ("reverse_cost", reverse), ("best_cost", best)):
                error = abs(float(row[key]) - cost)
                if not error <= 1e-10:
                    raise ValueError(f"{query} / {candidate} {key} differs by {error:g}.")
                max_error = max(max_error, error)
            if row["best_direction"] != ("reverse" if reverse < forward else "forward"):
                raise ValueError(f"Direction mismatch for {query} / {candidate}.")
            fine = rivers[candidate]["10m"]
            endpoints = cdist([coarse[0], coarse[-1]], [fine[0], fine[-1]]) / 1000
            km = min(endpoints.diagonal().mean(), np.fliplr(endpoints).diagonal().mean())
            if abs(float(row["endpoint_km"]) - km) > 1e-9:
                raise ValueError(f"Endpoint distance mismatch for {query} / {candidate}.")
            shape_scores.append(round(float(best), 12))
            distances.append(round(float(km), 12))
        for method, values in (("shape", shape_scores), ("endpoint", distances)):
            for candidate, value, rank in zip(names, values, rankdata(values, method="min"), strict=True):
                row = saved[query, candidate]
                if int(row[method + "_rank"]) != rank or int(row[method + "_ties"]) != values.count(value):
                    raise ValueError(f"{method} ranking mismatch for {query} / {candidate}.")
    print(f"Verified {2 * len(pairs)} directional costs and both full rankings.")
    print(f"Largest absolute difference from the rounded CSV: {max_error:.3g}")


if __name__ == "__main__":
    verify()
