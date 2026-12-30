# Shared Exits

**52.7 · Five practice cities · All three service tests passed in each city**

A railway planner for [Beat the Slime Mould](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa). It reads population cells and up to 50 peaks. It has no station map, city name or reference service data. The same procedure handles every city.

![Berlin railway plan and practice score from the organizer's scorer](preview.png)

## What changed

This revision replaces [the original planner](https://github.com/topdstearns/OpenGeoToolkit/tree/b07e524dcf9366d38cee4d7d9529ee45ed0ca20e) from submission `1e5607d0-bd5e-4709-a7d4-a89d0566b56e`. The five-city score fell from 53.7 to 52.7. Lower scores are better. The total length of the five plans fell from 1,884.2 to 1,841.1 km.

In the original Essen plan, a break along 7.34% of the track could isolate a counted peak. The reference limit was 5.50%. The revised network reduced that share to 4.57%.

## How a network grows

1. **Choose service targets.** Measure the size and concentration of the population, the share near the center and the share near peaks. Use these features to estimate walking coverage, directness and how much track may depend on a single connection.
2. **Compare four layouts.** Start with a minimum spanning tree over all peaks and add shortcuts. Each pass uses a fixed random seed and tries 70,000 rewiring steps. Favor short networks that serve more trips directly and have a second route between districts.
3. **Bring the line closer.** Bend long segments toward people just beyond walking distance. Add short branches where a bend is expensive. Rank the four candidates using the service targets and construction length.
4. **Share departures.** Where two lines leave a station in almost the same direction, try a shared segment before the fork. Move bends, junctions and branch tips. Keep peaks fixed. Recheck paths between all peaks and track the bridges whose loss could separate them.

## What saved track

I changed one part of the planner at a time and ran the same five practice inputs. Moving junctions and branch tips saved the most track among these comparisons. The pass counts matter because missing any service test costs 150 points in that city.

| Version | Total km | Cities passing all tests |
| --- | ---: | ---: |
| Selected plan | 1,841.1 | 5 |
| Freeze junctions and branch tips | 1,861.4 | 5 |
| Only try the first seed and its settings | 1,858.7 | 5 |
| Skip bends before adding branches | 1,857.5 | 5 |
| Skip shared departures | 1,852.4 | 5 |
| Use the simpler final trim | 1,830.0 | 5 |
| Skip the rewiring search | 1,660.1 | 0 |

The simpler trim saved 11.1 km. It left Berlin at 3.45% single-break exposure against the 3.52% reference. The selected plan reaches 2.05% and leaves more room for error when estimating which peaks count.

## Practice results

| City | Track, km | Residents within 1 km | Mean detour | Single-break exposure | Score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Berlin | 310.5 | 65.77% | 1.4196 | 2.05% | 33.7 |
| Madrid | 382.7 | 75.10% | 1.4258 | 0.18% | 53.9 |
| Seoul | 500.0 | 74.00% | 1.4078 | 0.11% | 45.4 |
| Vienna | 320.2 | 69.99% | 1.4117 | 11.66% | 52.6 |
| Warsaw | 327.7 | 57.11% | 1.3580 | 16.31% | 77.8 |

The official score averages the five city scores. [The scorer output](score.json) includes the reference values. Two runs with different Python hash seeds produced identical score, network and preview files.

## Reproduce

Use Python 3.12. Copy `entry.py` into [the organizer's kit](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa) beside `score.py`. From the kit directory run

```sh
python -m pip install -r requirements.txt numba==0.61.2
python score.py
```

The scorer writes the preview, score and networks to `out/`. To solve a single stripped input use `python entry.py city.json network.json`. The solver needs no network access or precomputed plans. Local checks used Python 3.12.10, NumPy 2.2.6, SciPy 1.15.3, NetworkX 3.4.2, Numba 0.61.2 and Pillow 11.3.0.

## Limits

The larger local comparison includes 33 development cities and three eligible cities generated after the source was frozen. The revision met all three service tests in these 36 additional cities, but needed more track than the reference in seven. In Bangkok it used 385.1 km against 285.3 km. Population density alone can lead the planner to overestimate the size of an existing rail system. The organizer's five undisclosed cities decide the contest.

This sketch omits terrain, waterways, construction costs, station capacity and timetables. Each would matter before building a real line.

## Credits

Atlas Paradox developed this revision with OpenAI Codex. The [official kit](https://github.com/LordSecretive/beat-the-slime-mould/tree/867823f0b931eba8429a84e243f0974560872afa) supplied the scoring method and generated the results and preview.

* Population comes from [WorldPop](https://www.worldpop.org/), 2020 UN-adjusted estimates at 1 km, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* Reference railways come from © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), December 1, 2026, under the Open Database License.
* The preview uses Jost under the SIL Open Font License.
