"""Provisional public market-data adapter. No account, trading or signing endpoints."""
import http.client
import json
from urllib.parse import urlencode
from .engine import decimal, quote, utc

PUBLIC = ("candles", "orderBookOrders", "orderBookDetails", "fundings")


def get(route, **params):
    if route not in PUBLIC:
        raise ValueError("Not a public data route")
    conn = http.client.HTTPSConnection("mainnet.zklighter.elliot.ai", timeout=9)
    try:
        conn.request("GET", "/api/v1/" + route + "?" + urlencode(params))
        reply = conn.getresponse()
        if reply.status != 200:
            raise ValueError("Unavailable market data")
        data = json.loads(reply.read(4_000_000))
        if data.get("code") != 200:
            raise ValueError("Market data error")
        return data
    finally:
        conn.close()


def best(book):
    def level(rows, fn):
        prices = [(decimal(x["price"]), decimal(x["remaining_base_amount"])) for x in rows]
        p = fn(px for px, volume in prices if volume > 0)
        return p, sum(volume for px, volume in prices if px == p and volume > 0)
    bid, bs = level(book["bids"], max)
    ask, ask_size = level(book["asks"], min)
    return quote(bid, ask, bs, ask_size)


def seconds(timestamp):
    if type(timestamp) is not int:
        raise ValueError("Expected integer timestamp")
    if timestamp >= 10**12:
        if timestamp % 1000:
            raise ValueError("Imprecise timestamp")
        return timestamp // 1000
    return timestamp


def rate(rows, boundary):
    matches = [r for r in rows if seconds(r["timestamp"]) == boundary]
    if len(matches) != 1:
        raise ValueError("Missing or repeated funding event")
    row = matches[0]
    percent = decimal(row["rate"])
    if percent < 0 or percent > 10:
        raise ValueError("Unexpected funding units")
    return str(percent / 100 * {"long": 1, "short": -1}[row["direction"]])


def closes(rows, hour):
    values = {}
    for r in rows:
        t = seconds(r["t"])
        if t >= hour:
            continue
        if t % 3600 or t in values or decimal(r["c"]) <= 0:
            raise ValueError("Malformed candle")
        values[t] = str(decimal(r["c"]))
    return [values[hour - i * 3600] for i in range(24, 0, -1)]


class PublicMarket:
    def __init__(self, symbol, market_id, fetch=get):
        self.symbol, self.id, self.fetch = symbol, market_id, fetch

    def depth(self):
        return best(self.fetch("orderBookOrders", market_id=self.id, limit=50))

    def funding(self, boundary):
        data = self.fetch("fundings", market_id=self.id, resolution="1h",
                          start_timestamp=boundary-7200, end_timestamp=boundary+60, count_back=4)
        return rate(data["fundings"], boundary)

    def packet(self, hour):
        markets = self.fetch("orderBookDetails", market_id=self.id)["order_book_details"]
        [m] = [x for x in markets if x["market_id"] == self.id and x["symbol"] == self.symbol
               and x["status"] == "active" and x["market_type"] == "perp" and not x.get("is_frozen")]
        data = self.fetch("candles", market_id=self.id, resolution="1h", count_back=26,
                          start_timestamp=hour-26*3600, end_timestamp=hour-1)
        return dict(symbol=self.symbol, as_of=utc(hour+300), closes=closes(data["c"], hour),
                    last_funding=self.funding(hour), depth=self.depth(),
                    mark=str(decimal(m["mark_price"])), index=str(decimal(m["index_price"])),
                    open_interest=str(decimal(m["open_interest"])))
