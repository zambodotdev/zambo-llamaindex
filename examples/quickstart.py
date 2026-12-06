"""Quickstart: run one Zambo job from LlamaIndex and print its receipt.

Set ZAMBO_KEY to your trial or pass key first (claim a free 72-hour
trial at https://zambo.dev/pricing/#free-trial). Without a key the call
still returns, carrying the claim path instead of a result.
"""

from zambo_llamaindex import get_zambo_tools


def main() -> None:
    tools = get_zambo_tools()
    print(f"{len(tools)} Zambo tools loaded")
    by_name = {t.metadata.name: t for t in tools}
    result = by_name["live_price"].call(symbol="BTC")
    print(result)


if __name__ == "__main__":
    main()
