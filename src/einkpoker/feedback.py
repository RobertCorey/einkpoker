"""Read player feedback: `python -m einkpoker.feedback [--since HOURS] [--json] [--limit N]`.

Prints the newest feedback first from `$EINKPOKER_DATA`, each with the table it was sent from: the hand number, seq
and the hero's public view (board, your cards, stacks, the hand's actions so far). Saved by web/feedback.py.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from einkpoker.poker.cards import fmt
from einkpoker.store import Store
from einkpoker.web.feedback import REASONS

LABELS = dict(REASONS)


def _cards(cs) -> str:
    return " ".join(fmt(c) for c in cs) if cs else "-"


def _event(e: dict, names) -> str | None:
    def who(s):
        if s == 0 or not names or s >= len(names) or not names[s]:
            return "you" if s == 0 else f"seat {s}"
        return names[s]
    t = e.get("type")
    if t == "action":
        amt = f" {e['to']}" if e.get("to") is not None else ""
        return f"{who(e['seat'])} {e['action']}{amt}{' (all in)' if e.get('all_in') else ''}"
    if t == "board":
        return f"[{e['street']}: {' '.join(e['cards'])}]"
    if t == "show":
        return f"{who(e['seat'])} shows {' '.join(e['cards'])} ({e['hand']})"
    if t == "award":
        return f"{', '.join(who(s) for s in e['seats'])} win {e['amount']}"
    return None


def table_text(snap: dict) -> list[str]:
    v = snap["view"]
    names = snap.get("names")
    hero = snap.get("hero", 0)
    hole = v["hole"][hero] if hero < len(v["hole"]) else None
    lines = [f"  table {snap['kind']}: hand {snap.get('hand_no')} seq {snap['seq']} {v['street']}"
             f"{' (finished)' if v['finished'] else ''}, phase {snap.get('phase')}, blinds {v['sb']}/{v['bb']}",
             f"    you {_cards(hole)}  board {_cards(v['board'])}  pot {v['pot_total']}"
             f"  to act {'-' if v['to_act'] is None else v['to_act']}",
             "    stacks " + ", ".join(f"{s}:{x}" + ("f" if v["folded"][s] else "") for s, x in enumerate(v["stacks"]))]
    acts = [x for x in (_event(e, names) for e in v["log"]) if x]
    if acts:
        lines.append("    " + "; ".join(acts))
    return lines


def text_report(rows: list[dict]) -> str:
    out = []
    for r in rows:
        at = datetime.fromtimestamp(r["at"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        out.append(f"#{r['id']} {at}  account {r['account_id']}  from {r['from_path']}")
        out.append("  " + (", ".join(LABELS.get(k, k) for k in r["reasons"]) or "(no reason chosen)"))
        if r["text"]:
            out.extend("  > " + line for line in r["text"].splitlines())
        vp = r["viewport"]
        if vp:
            out.append(f"  screen {vp.get('w')}x{vp.get('h')} dpr {vp.get('dpr')} page height {vp.get('dh')}"
                       f" (last load: {vp.get('path')})")
        if r["user_agent"]:
            out.append(f"  ua {r['user_agent']}")
        for snap in r["context"] or []:
            out.extend(table_text(snap))
        out.append("")
    return "\n".join(out) if out else "No feedback."


def main(argv=None, store: Store | None = None, out=None) -> int:
    p = argparse.ArgumentParser(prog="python -m einkpoker.feedback", description=__doc__.split("\n")[0])
    p.add_argument("--since", type=float, default=None, metavar="HOURS", help="only the last HOURS hours")
    p.add_argument("--json", action="store_true", help="print JSON (one array, newest first)")
    p.add_argument("--limit", type=int, default=100, help="at most this many (default 100)")
    a = p.parse_args(argv)
    out = out or sys.stdout
    s = store or Store()
    try:
        since = int(s.now() - a.since * 3600) if a.since is not None else 0
        rows = s.feedback(since=since, limit=a.limit)
    finally:
        if store is None:
            s.close()
    if a.json:
        json.dump(rows, out, indent=1)
        out.write("\n")
    else:
        out.write(text_report(rows) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
