# Shared Exits

**52.3 on the five practice cities. All five passed the three service tests.**

A passenger railway planner for [Beat the Slime Mould](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa). Each city supplies a population grid and up to 50 peaks. The planner sees no name, reference railway or list of which peaks the scorer will count.

![Berlin plan and five practice results from the official scorer](preview.png)

## What changed

The [previous entry](https://github.com/topdstearns/OpenGeoToolkit/tree/2a719f6f46632892f413c6142c98cff0e9aeea1f) used 1,841.1 km of track. This revision replaces submission `b0267214-1511-49fd-9130-8616af5a64cf` and uses 1,829.3 km. The score fell from 52.7 to 52.3. Lower is better.

In Seoul, the new plan uses 494.7 km, down from 500.0 km. The fraction of residents within one kilometre of a line rose from 74.00% to 74.01%. The average detour ratio fell from 1.4078 to 1.4070. There is a tradeoff. A single break can now disconnect a peak on 0.31% of track, up from 0.11%. The real railway scores 4.79% on that measure.

## How the planner works

1. **Set targets from the population grid.** The size of the region, the concentration of homes near its centre and the distances to local peaks guide the targets for coverage, directness and protection against line breaks.
2. **Compare four connected layouts.** Start with a minimum spanning tree plus shortcuts. For each of four fixed seeds, try 70,000 small changes to the connections. Reward short routes and direct trips. Charge extra for too much dependence on any single connection.
3. **Reach more homes.** Bend lines towards groups just beyond walking distance, add short branches, and rank each layout by the track it needs and the service it provides. Try sharing the first segment where two lines leave a station at a narrow angle.
4. **Move service between neighbourhoods.** Before removing a long branch, look for inexpensive bends that could bring more residents within walking distance elsewhere. Recompute coverage after every change so a household near two lines counts once.
5. **Shorten many segments at once.** Give each served population cell a walking disk just under one kilometre in radius. On the nearest segment, insert a point constrained to stay inside the disk. A primal-dual iteration shortens the entire network while stations remain fixed. Weight segments by their use on peak-to-peak trips and whether breaking them could isolate a peak. Compare several weights and junction movement limits.
6. **Recheck the result.** Keep a shorter candidate only if the change in typical trip length, the upper end of the distribution of trip changes and the exposure to breaks all fit bounded tolerances. The official scorer evaluates the resulting lines independently.

## Where the savings came from

Across the five practice inputs, moving junctions and feeder tips saved 20.3 km in the [previous controlled comparisons](https://github.com/topdstearns/OpenGeoToolkit/tree/2a719f6f46632892f413c6142c98cff0e9aeea1f#what-saved-track). This revision keeps that change. To isolate the new steps, I also ran the new shortening method on the exact layouts that the earlier version produced.

| Plan | Track across five cities | Saved versus previous entry | Cities passing all tests |
| --- | ---: | ---: | ---: |
| Previous entry | 1,841.1 km | — | 5 |
| Shorten lines inside walking disks | 1,831.0 km | 10.1 km | 5 |
| Also compare replacement bends and branches | 1,829.3 km | 11.8 km | 5 |

## Practice results

| City | Track, km | Residents within 1 km | Mean detour | Single-break exposure | Score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Berlin | 309.3 | 65.77% | 1.3992 | 2.28% | 33.5 |
| Madrid | 380.6 | 75.11% | 1.4099 | 0.41% | 53.6 |
| Seoul | 494.7 | 74.01% | 1.4070 | 0.31% | 44.9 |
| Vienna | 319.5 | 70.00% | 1.4059 | 11.81% | 52.5 |
| Warsaw | 325.2 | 57.11% | 1.3553 | 16.46% | 77.2 |

The kit averages the five city scores in [score.json](score.json). Running it twice with different Python hash seeds produced identical scores, previews and networks.

## Reproduce

Use Python 3.12. Copy `entry.py` into [the organizer's kit](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa) beside `score.py`. From the kit directory run

```sh
python -m pip install -r requirements.txt numba==0.61.2
python score.py
```

The scorer writes the preview, score and networks to `out/`. To solve a single stripped input use `python entry.py city.json network.json`. The solver needs no network access or precomputed plans. Local checks used Python 3.12.10, NumPy 2.2.6, SciPy 1.15.3, NetworkX 3.4.2, Numba 0.61.2 and Pillow 11.3.0.

## Limits

The planner has also been tested on 36 other cities for development. All passed the three service tests and used less track than the previous entry. Seven plans still used more track than the real system. In Bangkok the planner built 382.1 km against a reference of 285.3 km. The planner can overestimate how extensive the railway should be in a dense city with a short system.

The five undisclosed cities determine the result. These sketches omit terrain, waterways, construction costs, capacity and timetables, all of which matter before anyone builds a line.

## Credits

Atlas Paradox developed this revision with OpenAI Codex. The [official kit](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa) supplied the scoring method and generated the results and preview.

* Population comes from [WorldPop](https://www.worldpop.org/), 2020 UN-adjusted estimates at 1 km, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* Reference railways come from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), December 1, 2026, under the Open Database License.
* The preview uses Jost under the SIL Open Font License.
