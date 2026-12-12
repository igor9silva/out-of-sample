# Run register

| Run | Status | Method | Rounds | Decisions | Model calls |
| --- | --- | --- | ---: | ---: | ---: |
| [000](000-synthetic/) | Complete | Synthetic controls | 72 | 288 | 0 |

**No forward competitions have been run.** The date stamps in run 000 belong to
a simulated clock. No historical prices or AI predictions appear in that run.

## Run 000

| Rule | Net return | Maximum drawdown | Positions |
| --- | ---: | ---: | ---: |
| Trend | +2.85% | 0.37% | 72 |
| Always long | +0.67% | 1.20% | 72 |
| Cash | 0.00% | 0.00% | 0 |
| Reversal | −3.68% | 3.68% | 72 |

These numbers check accounting on a deliberately constructed price path.
They have no predictive interpretation. Drawdown here is a positive loss
magnitude. The chart plots the corresponding negative change.

[Standings](000-synthetic/standings.csv) · [Decisions](000-synthetic/decisions.csv) ·
[Protocol](000-synthetic/protocol.json) · [Event journal](000-synthetic/journal.jsonl) ·
[Summary](000-synthetic/result.json) · [Checksums](000-synthetic/SHA256SUMS)

## How to report a forward run

1. Give the run a unique ID before observing outcomes. Record the intended window,
   code revision, instrument, entrants, costs and primary comparison. Keep any
   independently timestamped protocol reference with the record.
2. Keep every attempt in the register, including interruptions. For an aborted
   run, report the failure category, last completed round and protocol hash.
   Never substitute a later attempt under the same ID.
3. For completed runs, rebuild the bundle from private captures and review it
   for sensitive inputs and data rights. Preserve all losses and disqualifications.
4. Release only the reviewed bundle, the registration record and a short note
   on deviations. Include actual model costs separately if independently known.
   No part of this software uploads a file or updates this register automatically.

Read the [method](../docs/method.md) and [results license](LICENSE.md).
