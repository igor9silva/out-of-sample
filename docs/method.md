# Competition rules · v0.1.0

## What we are testing

The primary comparison proposed for the first forward competition is the
autonomous entrant's net return minus the six-hour trend control's net return,
in percentage points over the same window. Require both to be eligible. If
either fails, label the comparison inconclusive. Keep all other comparisons
exploratory. A short pilot checks operations. It cannot measure a persistent
advantage across market conditions.

The synthetic run exercises the rules on an integer price generator with
fixed seed 541. Its simulated dates begin in January 2025. It does not sample
the historical market. Its [generator](../arena/runner.py) also produces the
24 warm-up observations, spreads and funding inputs needed to replay the run.

## Clock and information

All times are UTC. Each row describes one hour H of a forward run.

| Time | What happens |
| --- | --- |
| H + 05 min | Collect the public market snapshot, including the last 24 fully closed hourly candles. Start the model batch once the packet is ready. |
| Before H + 09 min 40 s | Seal all choices. Write the decision record to disk before entry. |
| H + 10 min | Observe the first scheduled entry book after the decision. |
| H + 60 min | A single hourly funding boundary passes while the position is open. |
| H + 65 min | Capture the exit book, retrieve funding and settle before the next packet. |

The five-minute mark labels the scheduled round. Market fields are collected
sequentially and can differ in age. The packet must be ready before minute
six and ten seconds. Entry and exit snapshots must finish within 30 seconds
of their targets. The runner stops on missed windows or missing market inputs.
The decision and settlement records also contain the local capture times.

The full packet contains symbol, scheduled time, closes, latest available
hourly funding at the specified boundary, best bid and ask with displayed
quantities, mark, index and open interest. Only the optional news entrant
gets headlines. Only memory gets its own past outcomes. No model sees the
entry or exit observations for its current decision. Prompts are in
[agents.py](../arena/agents.py) and the forward protocol.

## Decisions and scoring

* Cash always stays flat. Always long enters every round.
* Trend compares the most recent close with the close six hours earlier.
  It goes long on a rise, short on a fall and stays flat on equality.
  Reversal takes the opposite side.
* Each model response must contain exactly one side. A three-way split
  in the committee is a valid flat decision. A timeout, invalid reply,
  unexpected model ID or failed vote records a separate error and zero
  exposure. One error disqualifies that entrant for the full run.
* Rank eligible portfolios by final net profit, with entrant ID as a
  display tie-breaker. Starting equity is identical. Show every ineligible
  entrant separately at the bottom. Count each non-flat round as one trade.
  A valid flat choice and a failed round have different counters.

## Paper settlement

Each entrant starts with **$10,000** in fictional equity. Each non-flat
round has **$1,000** of exposure, with no compounding of position size.
Let `s` be +1 for long and −1 for short. Let `m0` and `m1` be entry and exit
midpoints, `q = 1000 / m0`, `a` the ask when buying and `b` the bid when
selling. For shorts the sale comes first. The fee and slippage assumptions
are each one basis point per side, independent of any exchange fee tier.

| Component | Calculation |
| --- | --- |
| Gross move | `s × q × (m1 − m0)` |
| Spread | `q × (half entry spread + half exit spread)` |
| Slippage | `q × (a + b) × 0.0001` |
| Fees | `q × (a × 1.0001 + b × 0.9999) × 0.0001` |
| Funding paid | `s × q × hourly fraction × m1` |
| Net profit | Gross move less spread, slippage, fees and funding paid |

A positive funding fraction costs longs and credits shorts. The model
approximates funding with the exit midpoint. See [Lighter's funding
description](https://docs.lighter.xyz/trading/funding) for the actual
hourly mechanism. The adapter assumes the reported rate is a nonnegative
percentage and the direction names the paying side. Verify the units
against known observations before accepting forward results.

For example, hold both books at a $99.90 bid and $100.10 ask and assume
a positive 0.1% funding fraction. A long buys and sells ten units. Gross
movement is zero. Spread costs $2.00, slippage $0.20, fees $0.20 and
funding $1.00. The long loses **$3.40** and the short loses **$1.40**.
The flat entrant pays zero. An [offline test](../tests/test_arena.py)
checks those amounts.

Components round to six decimal places before addition. Return equals
net profit divided by initial equity. Drawdown uses the highest prior
or current settled equity, including the initial balance. Intraround
losses are invisible. API requests and reported token counts are separate.
Usage can be incomplete when a provider call fails.

The simulator checks displayed size on the required side at each fill.
A missing level, crossed book, spread of 2% or more of the bid, insufficient
quantity or missing funding event stops the run. There is no queue simulation,
market impact model, margin engine, liquidation logic, tick rounding or
guarantee that a quoted size would have been executable.

## What readers can check

The protocol fixes the duration, entrants, settings, source hashes and
forward prompts. Each event hashes its canonical JSON body, including the
previous hash. The initial link is the protocol hash. The runner hashes
the private observations separately. Corrections need a new run ID.

* **Synthetic verification** regenerates everything byte for byte.
* **Private forward replay** recalculates controls, payouts and standings
  from stored inputs and recorded decisions. It does not call a model again.
* **Public forward verification** checks the protocol, event chain, timing
  fields, accounting consistency and regenerated reports. Readers cannot
  independently confirm the underlying prices, headline provenance or
  provider responses from hashes.

Anyone controlling the machine can replace a local history and recompute
its hashes. Independent timestamps and a complete register of attempts
would improve the evidence. A valid checksum alone proves neither.
Forward model choices are not guaranteed to repeat even with the same prompt.
