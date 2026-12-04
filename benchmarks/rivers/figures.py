"""Render the two scientific figures from the published table and projected lines."""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
import numpy as np

from opengeotoolkit.routes import normalize
from .corpus import ROOT, SAMPLES, load_corpus


def river_figure(rivers, rows):
    missed = [r for r in rows if r["query"] == r["candidate"] and int(r["shape_rank"]) > 1]
    query = min(missed, key=lambda r: (-int(r["shape_rank"]), r["query"]))["query"]
    winner = next(r for r in rows if r["query"] == query and r["shape_rank"] == "1")
    other = winner["candidate"]
    fine_directions = {r["candidate"]: r["best_direction"] for r in rows if r["query"] == query}
    plots = [
        (query, "50m", "#263e58", "-", 3.0),
        (query, "10m", "#00856d", (0, (3, 2)), 2.6),
        (other, "10m", "#b95021", (0, (6, 2)), 2.0),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 5.2))
    fig.subplots_adjust(left=.09, right=.97, bottom=.23, top=.86, wspace=.30)
    origin = np.asarray(rivers[query]["50m"][0])
    for name, scale, color, style, width in plots:
        line = rivers[name][scale]
        km = (np.asarray(line) - origin) / 1000
        oriented = line[::-1] if scale == "10m" and fine_directions[name] == "reverse" else line
        shape = np.asarray(normalize(oriented, SAMPLES))
        label = f"{name} · 1:{scale[:-1]} million"
        for ax, points in zip(axes, (km, shape), strict=True):
            ax.plot(*points.T, color=color, linestyle=style, linewidth=width, label=label)
            ax.set_aspect("equal", adjustable="datalim")
    for ax, title, xlabel, ylabel in (
        (axes[0], "In their mapped locations", "Easting from query start (km)", "Northing from query start (km)"),
        (axes[1], "After shape normalization", "Easting / route length", "Northing / route length"),
    ):
        ax.set_title(title, weight="bold", loc="left", pad=10)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.grid(color="#d9e4e8", linewidth=.6)
        ax.set_axisbelow(True)
        ax.spines[["right", "top"]].set_visible(False)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(.5, .05), ncols=3, frameon=False)
    fig.savefig(ROOT / "allegheny-wabash.png", dpi=165, facecolor="white")
    plt.close(fig)


def matrix_figure(rivers, rows):
    names = sorted(rivers)
    lookup = {(r["query"], r["candidate"]): int(r["shape_rank"]) for r in rows}
    matrix = [[lookup[q, c] for c in names] for q in names]
    # Dark cells are good candidates. Outlines locate the same-name reference.
    colors = ["#075b60", "#7bc3b2", "#c1e2d8"] + ["#e8f1ef"] * (len(names) - 3)
    fig, ax = plt.subplots(figsize=(9.3, 8.6), layout="constrained")
    ax.imshow(matrix, cmap=ListedColormap(colors), vmin=.5, vmax=len(names) + .5, interpolation="nearest")
    ax.set_xticks(range(len(names)), names, rotation=54, ha="right", rotation_mode="anchor", fontsize=9)
    ax.set_yticks(range(len(names)), names, fontsize=9)
    ax.set_xlabel("Detailed candidate · 1:10 million")
    ax.set_ylabel("Coarse query · 1:50 million")
    ax.set_title("Shape rank among 16 candidate rivers", loc="left", weight="bold", pad=12)
    for i, entries in enumerate(matrix):
        for j, rank in enumerate(entries):
            ax.text(j, i, str(rank), ha="center", va="center", fontsize=8.5,
                    color="white" if rank == 1 else "#274047", weight="bold" if rank <= 2 else "normal")
        ax.add_patch(plt.Rectangle((i - .48, i - .48), .96, .96, fill=False, linewidth=1.3, edgecolor="#283c48"))
    ax.tick_params(length=0)
    fig.savefig(ROOT / "shape-ranks.png", dpi=155, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    with (ROOT / "results.csv").open(encoding="utf-8", newline="") as stream:
        results = list(csv.DictReader(stream))
    corpus = load_corpus()
    river_figure(corpus, results)
    matrix_figure(corpus, results)
