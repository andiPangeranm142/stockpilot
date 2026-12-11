#!/usr/bin/env python3
"""Build docs/data/performance.json from real data only.

Sources:
- Weights: the 13 on-chain StockPilotLedger records (Base Sepolia,
  0x13612a2571C091625db489458298a31c507F54a1), decoded from
  recordRebalance calldata. Each weight set sums to exactly 10,000 bps.
  The table below was cross-checked against the decoded calldata.
- Prices: docs/data/history.json nav_prices, the first Chainlink NAV
  recorded each day by the agent (Tokenized Stocks API).

Method (simulated paper portfolio, indexed to 100 on 14 Nov 2026):
- Portfolio: buy the first rebalance's target weights at 14 Nov NAV.
  Between rebalances the units are held (weights drift with the market,
  exactly like a real portfolio with no trades). On each rebalance date
  the portfolio is re-set to the new on-chain target weights at that
  day's NAV. No fees, no slippage, no real assets bought or sold.
- Equal-weight benchmark: every day, 1/N across all tokens that have a
  NAV on both days (12 tokens before 20 Nov 2026, 13 after ANTc first
  published a NAV on 20 Nov 2026), rebalanced daily.
- SPCXc buy-and-hold: SPCXc NAV indexed to 100 on 14 Nov 2026.

NAV quirk (documented, not smoothed): feeds hold Friday's close over
the weekend, so some days are flat; the first recorded NAV each day is
used as-is.

Usage: python3 scripts/compute_performance.py   (run from repo root)
"""
import json
from datetime import datetime, timezone

REPO = __file__.rsplit("/scripts/", 1)[0]
CONTRACT = "0x13612a2571C091625db489458298a31c507F54a1"

# (rebalance date, {ticker: weight bps}), decoded from tx calldata.
REB = [
    ("2026-11-14", {"NVDAc": 1417, "GOOGLc": 1368, "SPCXc": 1320, "MSTRc": 1283,
                    "METAc": 1181, "AMZNc": 1164, "TSLAc": 1138, "AAPLc": 1129}),
    ("2026-11-19", {"SPCXc": 1641, "GOOGLc": 1309, "AMZNc": 1294, "NVDAc": 1272,
                    "AAPLc": 1181, "TSLAc": 1173, "METAc": 1127, "MSFTc": 1003}),
    ("2026-11-20", {"SPCXc": 1565, "ANTc": 1362, "AAPLc": 1260, "GOOGLc": 1252,
                    "NVDAc": 1216, "AMZNc": 1189, "TSLAc": 1111, "MSTRc": 1045}),
    ("2026-11-21", {"ANTc": 1528, "SPCXc": 1373, "NVDAc": 1266, "GOOGLc": 1253,
                    "AAPLc": 1250, "AMZNc": 1193, "MSTRc": 1102, "SNDKc": 1035}),
    ("2026-11-24", {"NVDAc": 1726, "SPCXc": 1345, "GOOGLc": 1316, "TSLAc": 1207,
                    "AAPLc": 1137, "INTCc": 1131, "AMZNc": 1107, "ANTc": 1031}),
    ("2026-11-25", {"NVDAc": 1473, "GOOGLc": 1373, "AAPLc": 1354, "TSLAc": 1305,
                    "SPCXc": 1206, "AMZNc": 1169, "MSTRc": 1071, "ANTc": 1049}),
    ("2026-11-26", {"NVDAc": 1438, "AAPLc": 1339, "SPCXc": 1321, "GOOGLc": 1281,
                    "TSLAc": 1274, "METAc": 1205, "AMZNc": 1098, "MSTRc": 1044}),
    ("2026-11-28", {"TSLAc": 1361, "SPCXc": 1305, "ANTc": 1280, "AAPLc": 1266,
                    "NVDAc": 1261, "METAc": 1221, "GOOGLc": 1195, "AMZNc": 1111}),
    ("2026-12-02", {"ANTc": 1513, "TSLAc": 1386, "GOOGLc": 1292, "NVDAc": 1241,
                    "SPCXc": 1226, "INTCc": 1159, "METAc": 1140, "AMZNc": 1043}),
    ("2026-12-04", {"ANTc": 1525, "TSLAc": 1416, "SPCXc": 1327, "INTCc": 1262,
                    "GOOGLc": 1228, "NVDAc": 1104, "SNDKc": 1078, "METAc": 1060}),
    ("2026-12-05", {"ANTc": 1728, "TSLAc": 1410, "GOOGLc": 1253, "SPCXc": 1217,
                    "METAc": 1129, "AAPLc": 1107, "NVDAc": 1099, "AMZNc": 1057}),
    ("2026-12-09", {"ANTc": 1723, "METAc": 1367, "SPCXc": 1321, "GOOGLc": 1252,
                    "AAPLc": 1161, "AMZNc": 1139, "NVDAc": 1099, "MSTRc": 938}),
    ("2026-12-10", {"ANTc": 1719, "SPCXc": 1436, "METAc": 1320, "GOOGLc": 1230,
                    "AAPLc": 1128, "AMZNc": 1103, "NVDAc": 1098, "INTCc": 966}),
    ("2026-12-11", {"ANTc": 1818, "SPCXc": 1470, "METAc": 1328, "NVDAc": 1160,
                    "GOOGLc": 1101, "AAPLc": 1084, "AMZNc": 1057, "MSTRc": 982}),
]


def max_drawdown(series):
    peak, worst = series[0], 0.0
    for v in series:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1.0)
    return worst


def main():
    for d, w in REB:
        assert sum(w.values()) == 10000, (d, sum(w.values()))
    hist = json.load(open(f"{REPO}/docs/data/history.json"))
    dates = hist["nav_dates"]
    nav = {s: {p["t"][:10]: float(p["price"]) for p in pts}
           for s, pts in hist["nav_prices"].items()}

    start = REB[0][0]
    days = [d for d in dates if d >= start]
    assert days[0] == start, days
    reb_map = dict(REB)

    # Portfolio: units held between rebalances, re-set at each rebalance.
    units = None
    port = []
    for d in days:
        if units is None:
            units = {s: (100.0 * b / 10000) / nav[s][d]
                     for s, b in reb_map[d].items()}
        value = sum(units[s] * nav[s][d] for s in units)
        if d in reb_map and d != days[0]:
            units = {s: (value * b / 10000) / nav[s][d]
                     for s, b in reb_map[d].items()}
            value = sum(units[s] * nav[s][d] for s in units)
        port.append(value)

    # Equal-weight benchmark, rebalanced daily to equal over the tokens
    # priced on both days. SPCXc buy-and-hold, indexed to 100.
    ew, spcx = [100.0], [100.0]
    for a, b in zip(days, days[1:]):
        syms = [s for s in nav if a in nav[s] and b in nav[s]]
        r = sum(nav[s][b] / nav[s][a] - 1.0 for s in syms) / len(syms)
        ew.append(ew[-1] * (1 + r))
        spcx.append(spcx[-1] * (nav["SPCXc"][b] / nav["SPCXc"][a]))

    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "start_date": start,
        "end_date": days[-1],
        "rebalance_count": len(REB),
        "methodology": (
            "Simulated paper portfolio, indexed to 100 on 14 Nov 2026 (the date of the first on-chain rebalance). "
            "The portfolio buys each rebalance's on-chain target weights at that day's NAV and holds the units between rebalances, so weights drift with the market exactly like a real portfolio with no trades; on each rebalance date it is re-set to the new target weights at that day's NAV. "
            "Equal-weight benchmark: every day, 1/N across all tokens that have a NAV on both days (12 tokens before 20 Nov 2026, 13 after ANTc first published a NAV on 20 Nov 2026), rebalanced daily. "
            "SPCXc buy-and-hold: SPCXc NAV indexed to 100 on 14 Nov 2026. "
            "NAV values are the first Chainlink NAV recorded each day in the agent history file (docs/data/history.json); feeds hold Friday's close over the weekend, so some days are flat. "
            "No fees, no slippage, no real assets are bought or sold. Not investment advice."
        ),
        "sources": {
            "weights": (
                "on-chain StockPilotLedger records (contract "
                + CONTRACT
                + ", Base Sepolia), decoded from recordRebalance calldata; "
                "every weight set sums to exactly 10,000 bps"
            ),
            "prices": "docs/data/history.json nav_prices (Tokenized Stocks API / Chainlink NAV, first recorded NAV per day)",
            "rebalance_dates": [d for d, _ in REB],
        },
        "dates": days,
        "portfolio": [round(v, 4) for v in port],
        "equal_weight": [round(v, 4) for v in ew],
        "spcx": [round(v, 4) for v in spcx],
        "summary": {
            "portfolio_total_return_pct": round((port[-1] / 100 - 1) * 100, 2),
            "equal_weight_total_return_pct": round((ew[-1] / 100 - 1) * 100, 2),
            "spcx_total_return_pct": round((spcx[-1] / 100 - 1) * 100, 2),
            "portfolio_final_index": round(port[-1], 2),
            "equal_weight_final_index": round(ew[-1], 2),
            "spcx_final_index": round(spcx[-1], 2),
            "portfolio_max_drawdown_pct": round(max_drawdown(port) * 100, 2),
            "equal_weight_max_drawdown_pct": round(max_drawdown(ew) * 100, 2),
            "spcx_max_drawdown_pct": round(max_drawdown(spcx) * 100, 2),
        },
    }
    with open(f"{REPO}/docs/data/performance.json", "w") as f:
        json.dump(out, f, indent=2)
    print("wrote docs/data/performance.json")
    print("portfolio: %.2f (%.2f%%), max drawdown %.2f%%"
          % (port[-1], out["summary"]["portfolio_total_return_pct"],
             out["summary"]["portfolio_max_drawdown_pct"]))
    print("equal-weight: %.2f (%.2f%%)"
          % (ew[-1], out["summary"]["equal_weight_total_return_pct"]))
    print("SPCXc: %.2f (%.2f%%)"
          % (spcx[-1], out["summary"]["spcx_total_return_pct"]))


if __name__ == "__main__":
    main()
