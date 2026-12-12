import argparse
from pathlib import Path
from .report import prepare, verify
from .runner import demo, forward


def main():
    root = argparse.ArgumentParser(description="Out of Sample · paper simulations only")
    commands = root.add_subparsers(dest="command", required=True)
    for name in ("demo", "verify"):
        cmd = commands.add_parser(name)
        cmd.add_argument("directory", type=Path)
    cmd = commands.add_parser("prepare")
    cmd.add_argument("archive", type=Path)
    cmd.add_argument("directory", type=Path)
    cmd = commands.add_parser("forward")
    cmd.add_argument("--symbol", choices=["BTC", "ETH"], required=True)
    cmd.add_argument("--market-id", type=int, required=True)
    cmd.add_argument("--hours", type=int, required=True)
    cmd.add_argument("--max-calls", type=int, required=True)
    cmd.add_argument("--allow-paid-api", action="store_true")
    cmd.add_argument("--news-file", type=Path)
    a = root.parse_args()
    if a.command == "demo":
        demo(a.directory)
    elif a.command == "prepare":
        prepare(a.archive, a.directory)
    elif a.command == "forward":
        forward(a.symbol, a.market_id, a.hours, a.max_calls, a.allow_paid_api, a.news_file)
        return
    verify(a.directory)
    print("Verified", a.directory)


if __name__ == "__main__":
    main()
