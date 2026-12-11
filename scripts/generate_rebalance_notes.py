#!/usr/bin/env python3
"""Regenerate docs/data/rebalance-notes.json from real data only.

Sources:
- Weights: the REB table in scripts/compute_performance.py (the 11+ on-chain
  StockPilotLedger records, decoded from recordRebalance calldata; every
  weight set sums to exactly 10,000 bps). When a new rebalance lands, append
  its decoded weight set to REB first, then run this script.
- Top scorer: docs/data/history.json scores (per-token time series of total
  scores); the top scorer of a run is the highest total at that run's
  timestamp (runs at 01:24 UTC, except the first run at 00:34 UTC).
- Drift: the agent's own definition in agent/stockpilot/portfolio.py
  detect_drift — the max absolute per-token weight difference vs the
  previous on-chain target (for the first run, vs an empty target, so the
  drift is the largest single weight).
- universe_changed: the agent's own definition in agent/stockpilot/run.py —
  the top-8 holding set differs from the previous on-chain target (True for
  the first run). Every rebalance changes the holding set, so this is True
  for every rebalance.

Usage: python3 scripts/generate_rebalance_notes.py   (run from repo root)
"""
import json

from compute_performance import REB


def main():
    repo = __file__.rsplit("/scripts/", 1)[0]
    hist = json.load(open(f"{repo}/docs/data/history.json"))
    scores = hist["scores"]

    notes = []
    prev_weights = {}
    for idx, (date, weights) in enumerate(REB):
        first_run = idx == 0
        syms = set(prev_weights) | set(weights)
        drift = max(abs(prev_weights.get(s, 0) - weights.get(s, 0)) for s in syms)
        universe_changed = True if first_run else set(weights) != set(prev_weights)
        ts = "2026-11-14T00:34:15" if first_run else f"{date}T01:24"
        totals = {}
        for sym, pts in scores.items():
            for p in pts:
                if p["t"].startswith(ts):
                    totals[sym] = p["total"]
        top_scorer, top_score = max(totals.items(), key=lambda kv: kv[1])
        notes.append({
            "id": idx,
            "date": date,
            "tx_hash": None,  # filled below from the on-chain record list
            "drift_bps": drift,
            "universe_changed": universe_changed,
            "first_run": first_run,
            "top_scorer": top_scorer,
            "top_score": top_score,
            "holdings_in": sorted(set(weights) - set(prev_weights)),
            "holdings_out": sorted(set(prev_weights) - set(weights)),
        })
        prev_weights = weights

    # Tx hashes come from the dashboard's on-chain record list. They are
    # kept in this table so the file stays reproducible without an RPC call;
    # each hash was verified against its receipt on Base Sepolia.
    TX = [
        "0x5d682a98df168b8d348084c836195ec01f589ffb4a8ac79917627174d321b63a",
        "0x0f96e5bde40ef83ee81db6e113eaa01037b648d53c4f16122c05805a6971ae82",
        "0x21fe67b4874bb6a81ae1c00592f8fe3f058c624514da3dd4eebc7ecb603806a7",
        "0x9b3ff83f0a583a81d743a468ca337746c0f1d163a4a2fdb651285dd7a9fe2b0f",
        "0x9864290fc38cbe1bef0953ee6f808c554f70665f2134bc9959898eb278170add",
        "0x5aa27f9590a3facd794c65a7322cd29c9105c0908c96754af94e3c49476502ea",
        "0x43b3f197d2dc04c7ea5ba049e3793a0ee6428164a267f13f4d6a3ecfc4b96b47",
        "0x0ec00c8b2ef0c1e02ab8c8379a2b5d08bd4ffacfc3ce0320406c9c1232f0a679",
        "0x1b5eb73f75ac4bb52d81972d67257404f7c9259a1599eddec134f6cac7f7b789",
        "0xb3a3f60dc23ac8fc6cd569015ca698665c07f8aeead019ca8a0d21d5b1b0b0f8",
        "0x277931dafbb96c4506d25c7148c8d1a6635764a47f5612e81c8c23b2ae574dbd",
        "0x4da1f0803b4d92af4909b24616733088b44ecb1a951aba7b776d60f008f0960b",
        "0x4a9ea0bf5627b2f8ffb154c08fb7ea047ecf3094d8612dd4d3a4acf1e39fc67a",
        "0x55d9d0cad0c7469ac9088dabbe7cbf167bf81ad6677826b025059a901f4d7f5a",
    ]
    assert len(TX) == len(notes), "TX table must cover every rebalance"
    for note, tx in zip(notes, TX):
        note["tx_hash"] = tx
        # keep the same key order as the original file
        note_ordered = {
            "id": note["id"],
            "date": note["date"],
            "tx_hash": note["tx_hash"],
            "drift_bps": note["drift_bps"],
            "universe_changed": note["universe_changed"],
            "first_run": note["first_run"],
            "top_scorer": note["top_scorer"],
            "top_score": note["top_score"],
            "holdings_in": note["holdings_in"],
            "holdings_out": note["holdings_out"],
        }
        notes[notes.index(note)] = note_ordered

    out = {
        "generated_from": (
            "agent run decision files (drift, top score, trigger reasons) "
            "and on-chain weight sets decoded from recordRebalance calldata "
            "(holdings in/out)."
        ),
        "notes": notes,
    }
    with open(f"{repo}/docs/data/rebalance-notes.json", "w") as f:
        json.dump(out, f, indent=2)
    print(f"wrote docs/data/rebalance-notes.json ({len(notes)} notes)")


if __name__ == "__main__":
    main()
