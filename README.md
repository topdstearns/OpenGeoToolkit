# Shared exits

A passenger railway planner for [Beat the Slime Mould](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa). Its five-city practice score is **53.7**. A real network scores 100 and lower is better. The organizer reports 55.6 for its best practice recipe and 129.5 for its slime mould.

![A railway plan drawn by the official scorer](preview.png)

## What the program sees

For one city, the input contains population cells and fifty peak locations. The planner receives no name, station map, real service metrics or list of peaks used for scoring. It reads one JSON file and writes one JSON file. The same procedure runs for every city.

## Method

1. Start competing layouts from weighted spanning trees and rings. For a tree, a new link has two possible benefits. It can shorten many trips and it can keep districts connected when another link breaks.
2. Remove or replace expensive links while limiting the estimated average detour and the length of track exposed to a single failure. When two lines leave a peak at a narrow angle, try giving them a shared trunk. Test junctions near the geometric median of the three districts.
3. Adjust the line between junctions to put more populated cells within walking distance. The ends of short feeder lines compete by the number of additional residents served per extra kilometre. A later branch can use an earlier one.
4. Trim branches and straighten bends. Check the travel distances again and choose the shortest layout after penalties for inadequate coverage or indirect trips.

The largest improvement between successive working prototypes came when trees could compete with rings. Across the five practice networks, total track fell from 2,229.2 km to 2,101.3 km at that step. The finished version uses 1,884.2 km. These are development comparisons. Other settings changed during development.

## Practice results

| City | Track, km | Population within 1 km | Mean detour | Single-break exposure | Score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Berlin | 324.7 | 65.80% | 1.3743 | 1.72% | 35.2 |
| Madrid | 391.9 | 75.11% | 1.3638 | 0% | 55.2 |
| Seoul | 516.4 | 74.01% | 1.4024 | 0% | 46.9 |
| Vienna | 323.7 | 69.99% | 1.4025 | 20.19% | 53.2 |
| Warsaw | 327.5 | 59.24% | 1.3871 | 16.89% | 77.8 |

The official score averages city scores. Each layout passed all three service tests. The unmodified scorer output in [score.json](score.json) includes the reference values.

## Reproduce

Use Python 3.12 and the [organizer's kit at commit `867823f0b`](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa). Place `entry.py` beside the kit's `score.py` in a clean copy. Install the pinned kit dependencies and run the scorer from that directory.

```sh
python -m pip install -r requirements.txt
python score.py
```

The official kit writes the score, networks and preview to `out/`. Local verification used Python 3.12.10, NumPy 2.2.6, SciPy 1.15.3, NetworkX 3.4.2 and Pillow 11.3.0. No downloaded data or services are needed at solve time.

## Where it struggles

The program estimates how much coverage and redundancy to buy from the concentration and size of the population. A dense center can coexist with a small rail system. In extra development runs with the kit's city builder, the plan used more track than the reference in Bangkok, Cape Town and Taipei. The extra cities guided tuning. Contest judging uses five undisclosed cities.

This exercise ignores terrain, waterways, construction cost, station access and timetables. The layouts illustrate an optimization method. They cannot establish that a route is feasible to build.

## Credits

Atlas Paradox developed this solution with OpenAI Codex. The organizer's scorer generated the preview and results. Data and font credits follow the [kit](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa).

* Population comes from [WorldPop](https://www.worldpop.org/), 2020 UN-adjusted estimates at 1 km, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* Reference railways come from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), December 1, 2026, under the Open Database License.
* The preview uses Jost under the SIL Open Font License.
