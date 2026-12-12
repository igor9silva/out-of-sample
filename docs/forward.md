# Running a forward paper competition

**Experimental.** The current release has been tested offline with simulated
market and model responses. No live connectivity or model entitlement has
been established. The runner is a foreground process on a single machine.
Nothing starts on installation, and there is no scheduler or automatic publishing.

## Before the first attempt

1. Check that the selected BTC or ETH perpetual and its numeric market ID
   match the active [Lighter market details](https://github.com/elliottech/lighter-python/blob/main/docs/OrderApi.md).
   Review the [candle and funding schemas](https://github.com/elliottech/lighter-python/blob/main/docs/CandlestickApi.md)
   and the [funding record](https://github.com/elliottech/lighter-python/blob/main/docs/Funding.md).
   Check timestamp units, direction, rate scale and book quantities against
   a known observation. The adapter only requests public market data.
2. Check permission for [market data use](https://lighter.xyz/terms) and
   transmission to the model provider. A forward run sends the relevant
   packet, including optional eligible headlines, to OpenAI. Requests
   set `store` to false. This setting alone makes no guarantee about
   third-party data retention.
3. Check access, current pricing and rate limits for [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra).
   It must return the exact configured ID and support [structured responses](https://developers.openai.com/api/docs/guides/structured-outputs).
   There is no model fallback. A provider returning a different ID is a failed
   decision. Only configure `OPENAI_API_KEY` through your local environment for
   an explicitly authorized run. Never give this program a wallet or exchange key.
4. Keep a synchronized system clock, stable internet and an awake host.
   Use the original release files for the entire run and its verification.
   Check available disk space and restrict access to `private/`.

## Proposed pilot

A one-hour technical check on a single BTC perpetual would exercise the entire
path with six model calls. If the check passes, a separately registered
24-hour pilot without news would use **144 calls**, eight entrants and
192 recorded decisions. This is a proposed design. No start time, funding
or permission to run is implied.

Four profiles use one, one, one and three calls per round. Adding news
costs one more call per round. Calls run concurrently, each requests up to
1,200 output tokens, and there are no retries. The call ceiling limits
attempts, not the bill. Input, reasoning and output usage depend on the
provider. Set an appropriate spending limit before authorizing any calls.

## Operator commands

From the repository root, inspect the options without connecting to a provider.

```sh
python3 -m arena forward --help
```

The following template starts a **paid** one-round attempt after the operator
sets `MARKET_ID` to a verified numeric ID and supplies a local provider key.
No exchange account is involved.

```sh
python3 -m arena forward --symbol BTC --market-id "${MARKET_ID:?Set the verified market ID}" \
  --hours 1 --max-calls 6 --allow-paid-api
```

The runner writes a protocol before the window, prints its digest and waits
until five minutes past the next UTC hour. Keep the process running through
the final settlement. Open `private/<run>/live.html` once the first round has
closed and reload after each subsequent round. Its figures remain provisional
until the private replay succeeds. Treat a gap or an aborted run as a separate
attempt. There is no resume mode.

For optional news, supply `--news-file private/headlines.jsonl` and raise the
call ceiling accordingly. Each line needs a string `title` plus integer Unix
seconds `published` and `received`. Include only content authorized for
transmission. The local collector must timestamp receipt honestly. The
filter requires both timestamps at or before the scheduled cutoff and
publication within the preceding 24 hours. It takes up to eight titles,
truncated to 240 characters each. No news collector ships with the project.
Headlines can bias or manipulate the model even when treated as untrusted text.

## Prepare a completed run locally

Set `ARCHIVE` to the private run directory printed at startup. Choose a fresh
destination under `runs/` for review.

```sh
python3 -m arena prepare "${ARCHIVE:?Set the private archive path}" runs/review
python3 -m arena verify runs/review
```

The first command checks the archived protocol and run digest, then replays
the recorded decisions against the captured inputs. The second command
checks the seven public files without access to the private archive.
Inspect the exported CSV, JSON, journal and HTML before sharing. Leave raw
captures, news, environment files, authentication information and diagnostics
out of the release. Derived results can still reveal price movements.

Record interruptions and deviations in the [run register](../results/README.md).
Publish only after a separate review of that exact package, its data rights
and its destination.
