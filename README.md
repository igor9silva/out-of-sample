# Out of Sample

**Can an AI agent beat a six-hour trend rule when both have to decide before the next price arrives?**

Out of Sample runs an hourly paper competition on perpetual futures. Each agent
chooses long, short or flat. The runner records the choices before collecting
entry quotes. Everyone gets the same clock, size, execution costs and funding
rules. Each portfolio starts over with no open position every hour.

**v0.1.0 · Synthetic demo available · No forward results yet.** The first release
includes a working offline simulator and experimental connections for public
Lighter quotes and the OpenAI Responses API. Both connections have been
tested with local fixtures only. There is no wallet, account access or order
submission code.

[Results](results/README.md) · [Competition rules](docs/method.md) · [Forward runs](docs/forward.md) · [Decision log](results/000-synthetic/decisions.csv)

![The offline control run with artificial prices, 72 rounds and no model calls](docs/scoreboard.png)

## Inspect the results

Download the repository and open [the scoreboard](results/000-synthetic/index.html)
locally in a browser. Select a round to see each decision, its costs and the
resulting balance. Switch between net return, equity and drawdown. The final
standings stay fixed while you inspect a round.

To check the published example or build a fresh copy, run these commands from
the repository root with Python 3.11 or newer. Only the standard library is
used. No network, installation or API key is needed for these commands.

```sh
python3 -m arena verify results/000-synthetic
python3 -m unittest discover -v
python3 -m arena demo runs/my-first-demo
```

The last command needs a new directory. It generates 72 artificial hours with
four fixed rules and checks all seven output files against a second run.
The price path is constructed to exercise the accounting. The winner of this
example tells us nothing about performance on real markets.

## Who competes in a forward run?

| Entrant | What changes |
| --- | --- |
| Autonomous | Chooses its own approach from the full market snapshot. |
| Prices only | Gets the symbol, observation time and 24 completed hourly closes. |
| Memory | Gets the snapshot and up to 12 of its own past decisions and outcomes. |
| Committee | Three separate calls consider continuation, reversal and execution risk. A majority decides. |
| News, optional | Gets the snapshot and up to eight time-filtered headlines from a local feed. |
| Four controls | Cash, always long, six-hour trend and the inverse of that trend. |

The AI entrants use the same [Astra model](https://developers.openai.com/api/docs/models/gpt-6.3-astra)
with different information and prompts. This compares decision processes.
It cannot establish which underlying model is best. A committee also uses
three times the calls of a single entrant.

## Follow the competition

A forward run writes a private, provisional scoreboard after every completed
round. Once a run ends, a separate local command verifies the private archive
and prepares a shareable report. Publication is a manual step. The [run
register](results/README.md) is the place to record completed and aborted runs.

Every report includes the rules, a linked series of decisions and settlements,
per-round accounting, final standings and file checksums. Anyone can recompute
the artificial example. For a forward run, public files let readers check the
arithmetic. Checking the actual prices requires the private observations.
The logs alone cannot establish when a decision was made.

## Scope and reuse

This is an independent, AI-assisted research project. It has no affiliation
with Lighter or OpenAI. All portfolios are fictional. Model access can cost
real money. Paper results exclude inference costs and cannot establish
future returns. Nothing here is an investment recommendation.

Code and documentation use the [MIT license](LICENSE). Original released
results use [CC BY 4.0](results/LICENSE.md). External data and models have
their own terms. Write contributions, issues, documentation and results in
English. Include an offline test for rule changes and preserve earlier runs
with the code revision that produced them.
