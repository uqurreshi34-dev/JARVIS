"""The trade plan (actions/trade_plan.py, trade_plan_panel.py), on candles made for each case.

Checked, in a sandboxed JARVIS folder:

- swings and lines: a swing beyond the candles either side; swings close
  together are one line; a lone swing is not a line; your own lines are
  always lines, for their own market only;
- the stages, for each side: waiting for the break, broken and waiting for
  the retest, retested and waiting for confirmation, confirmed on the last
  candle, and passed; a break that did not hold is no break;
- the figures: entry, stop beyond the retest's wick by the ATR, target short
  of the next line by a share of the ATR, reward : risk, all with the
  arithmetic that gives them; a target too close says skip, as does RSI
  outside the range;
- with no line on a side, that side says so instead of inventing one;
- any market: the one named is the one read, by OANDA's name, its prices to
  OANDA's decimal places and its display name; one not known is asked about;
- reading OANDA: the live price when there is one, the last close when the
  market is shut, and a plain sentence when OANDA cannot be read;
- "shall I buy or sell gold", "should I go long on oil" and "close the gold
  plan" are recognised, and "remind me to buy gold earrings" and the gold
  trader's own questions are not; nothing here can place an order;
- the panel draws the plan and grows to hold it.

    python tools/test_trade_plan.py
"""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import sandbox  # noqa: E402  (must precede actions imports)

folder = sandbox.activate()

from actions import folder_organizer, oanda, trade_plan as tp  # noqa: E402


failures = 0


def check(condition, message):
    global failures
    print(("PASS " if condition else "FAIL ") + message)
    failures += not condition


START = datetime(2026, 9, 1, tzinfo=timezone.utc)
GOLD = {"name": "Gold", "instrument": "XAU_USD", "decimals": 2}


def made(rows):
    """Candles from (open, high, low, close) rows, four hours apart."""
    return [(START + timedelta(hours=4 * index), *row) for index, row in enumerate(rows)]


def zigzag(count=100, low=4010.0, high=4090.0, period=10, wick=2.0):
    """A range: up for [period] candles, down for [period], with small wicks."""
    rows, price, step = [], (low + high) / 2, (high - low) / period

    for index in range(count):
        rising = (index // period) % 2 == 0
        opened = price
        price = min(high, price + step) if rising else max(low, price - step)
        rows.append((opened, max(opened, price) + wick, min(opened, price) - wick, price))

    return rows


chosen = tp.settings()
check(os.path.exists(os.path.join(folder, tp.SETTINGS_NAME)) and folder_organizer.is_protected(tp.SETTINGS_NAME),
      "the settings are written the first time, and never tidied away")
check(chosen["target_mode"] == "reward", "the target is three times the risk by default, levels on the way as warnings")
defaults = chosen
# Most checks here are of the target short of the next line ("level"); the default 1:3 is checked on its own.
chosen = dict(chosen, target_mode="level")

# ---- the lines -------------------------------------------------------------------------------

base = zigzag()
range_candles = made(base + [(4050, 4052, 4046, 4050)])
atr = tp.gold_strategy.average_true_range(range_candles)[-1]
lines = tp.levels(range_candles, atr, chosen)
prices = [line["price"] for line in lines]
check(len(lines) == 2 and abs(prices[0] - 4008) < 1 and abs(prices[1] - 4092) < 1
      and all(line["touches"] >= 2 for line in lines),
      f"the range's floor and ceiling are found, each turned at more than once ({prices})")
lone = made(base + [(4050, 4052, 4046, 4050)] * 3 + [(4050, 4200, 4046, 4050)] + [(4050, 4052, 4046, 4050)] * 4)
check(all(line["price"] < 4150 for line in tp.levels(lone, atr, chosen)), "a lone spike is a swing, not a line")
# OANDA gold's real four-hour candles of 8 October 2026: a trader drew resistance at 4,229 through the highs
# of 30 Sep and 2 Oct and support at 4,114 through the lows of 28 Sep and 6 Oct, by eye. The lines must agree.
import csv  # noqa: E402

with open(ROOT / "tools" / "fixtures" / "gold-4h-2026-10-08.csv", encoding="utf-8") as handle:
    real = [(datetime.strptime("2026 " + row["start (UK)"], "%Y %d %b %H:%M").replace(tzinfo=timezone.utc),
             float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]))
            for row in csv.DictReader(handle)]

drawn = tp.plan(real, real[-1][4], chosen, GOLD)
check(abs(drawn["resistance"] - 4223.5) < 1 and abs(drawn["support"] - 4107.2) < 1,
      f"on real gold: resistance {drawn['resistance']:,.1f} and support {drawn['support']:,.1f}, where a trader drew"
      f" 4,229 and 4,114")
check(all(line["touches"] == 2 and len(line["swings"]) == 2 for line in drawn["levels"]),
      "each line runs through a pair of highs or of lows")
# Two highs on 1 and 6 Oct (4,193 and 4,184) are close together, but price closed far above them on 2 Oct, in
# between: it did not hold there, so they are no line.
check(not any(4180 < line["price"] < 4200 for line in drawn["levels"]),
      "two highs with a close above them in between are no line: price did not hold there")

# Silver the same day: its range floor of 30 Sep and 6 Oct (60.12) broken on 7 Oct, the top at 61.96.
with open(ROOT / "tools" / "fixtures" / "silver-4h-2026-10-08.csv", encoding="utf-8") as handle:
    silver = [(datetime.strptime("2026 " + row["start (UK)"], "%Y %d %b %H:%M").replace(tzinfo=timezone.utc),
               float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]))
              for row in csv.DictReader(handle)]

argent = tp.plan(silver, silver[-1][4], chosen, {"name": "Silver", "instrument": "XAG_USD", "decimals": 5})
check(abs(argent["support"] - 60.118) < 0.01 and abs(argent["resistance"] - 61.956) < 0.01
      and "resistance 60.11775 (was support) is above" in argent["headline"]
      and argent["sell"]["line"] == argent["support"] and argent["sell"]["stage"] == "retest"
      and "Sell plan: wait for price to come back to 60.11775, which it broke down through" in argent["headline"],
      f"silver: the broken range floor is still drawn as the support it was, said so, and the sell waits for its"
      f" retest ({argent['headline'][-160:]})")

# Platinum the same day: resistance through the highs of 2 and 5 Oct (a trader drew 1,737.7), support through
# the lows of 29 Sep and 2 Oct, broken on 7 Oct. Nothing far above the price, like the 1,834 once offered.
with open(ROOT / "tools" / "fixtures" / "platinum-4h-2026-10-08.csv", encoding="utf-8") as handle:
    platinum = [(datetime.strptime("2026 " + row["start (UK)"], "%Y %d %b %H:%M").replace(tzinfo=timezone.utc),
                 float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]))
                for row in csv.DictReader(handle)]

metal = tp.plan(platinum, platinum[-1][4], chosen, {"name": "Platinum", "instrument": "XPT_USD", "decimals": 3})
check(abs(metal["resistance"] - 1731.1) < 1 and abs(metal["support"] - 1667.7) < 1
      and "(was support) is above" in metal["headline"] and metal["sell"]["line"] == metal["support"]
      and metal["sell"]["stage"] == "retest"
      and metal["buy"]["line"] == metal["support"] and metal["buy"]["target"] < metal["resistance"],
      f"platinum: support and resistance where the highs and lows pair, the buy aiming short of resistance"
      f" ({metal['headline'][:90]})")

# Resistance as a trader draws it: the most recent two highs close together above the price -- not merely
# the nearest line. Here an older pair sits nearer; the newer pair, further up, is the resistance.
older = {"price": 4150.0, "kind": "high", "touches": 2, "yours": False, "last": 10, "swings": []}
newer = {"price": 4229.0, "kind": "high", "touches": 2, "yours": False, "last": 90, "swings": []}
floor_ = {"price": 4100.0, "kind": "low", "touches": 2, "yours": False, "last": 80, "swings": []}
above_low = {"price": 4140.0, "kind": "low", "touches": 2, "yours": False, "last": 95, "swings": []}
check(tp.chart_lines.latest([older, newer, floor_, above_low], "high") is newer
      and tp.chart_lines.latest([older, newer, floor_, above_low], "low") is above_low,
      "resistance: the most recent pair of highs; support: the most recent pair of lows -- never a pair of lows as"
      " resistance")
check(all(len(line["swings"]) == line["touches"] and all(when > 0 for when, _price in line["swings"]) for line in lines),
      "every line carries the swings that made it, by time, for the chart to ring")
# A shallow wobble mid-range: highs and lows a few dollars apart, never moving an ATR from them.
wobble = base + [(4050 + (2 if index % 4 < 2 else -2), 4053 + (2 if index % 4 < 2 else -2),
                  4047 + (2 if index % 4 < 2 else -2), 4050 + (2 if index % 4 < 2 else -2)) for index in range(40)]
shallow = tp.levels(made(wobble), atr, chosen)
check(not any(4040 < line["price"] < 4060 for line in shallow)
      and any(4040 < line["price"] < 4060 for line in tp.levels(made(wobble), atr, dict(chosen, peak_atr=0.01))),
      "a wobble price never clearly turned from makes no line; without the standing-out rule it would")
mine = dict(chosen, your_levels={"XAU_USD": [4050.0]})
check(any(line["yours"] and line["price"] == 4050.0 for line in tp.plan(range_candles, 4050.0, mine, GOLD)["levels"])
      and not any(line["yours"] for line in tp.plan(range_candles, 4050.0, mine, dict(GOLD, instrument="XAG_USD"))
                  ["levels"]),
      "your own line is a line whatever the chart says, on its own market only")

# ---- the stages, and the figures -------------------------------------------------------------------

plan = tp.plan(range_candles, 4050.0, chosen, GOLD)
check(plan["verdict"] == "wait" and plan["buy"]["stage"] == "break" and plan["sell"]["stage"] == "break"
      and "Gold is between support" in plan["headline"],
      f"inside the range: wait for a break either way ({plan['headline']})")
check(f"Buy plan: wait for a {tp.GRANULARITY_WORDS[chosen['granularity']]} close above" in plan["headline"],
      f"the plan names the candle it waits on, so the 4-hour and 15-minute pages are never confused"
      f" ({plan['headline']})")
buy = plan["buy"]
check(abs(buy["stop"] - (buy["line"] - chosen["stop_atr"] * plan["atr"])) < 0.02 and "1 ATR" in buy["stop_working"]
      and buy["entry"] == buy["line"], "before a retest: entry at the line, stop one ATR beyond it")
sell = plan["sell"]
check(sell["target"] < sell["entry"] < sell["stop"], "the sell plan: stop above, target below")

ceiling = prices[1]
broken = base + [(4050, 4062, 4048, 4060), (4060, 4082, 4058, 4080), (4080, ceiling + 10, 4078, ceiling + 8),
                 (ceiling + 8, ceiling + 20, ceiling + 6, ceiling + 18)]
plan = tp.plan(made(broken), ceiling + 18, chosen, GOLD)
check(plan["buy"]["stage"] == "retest" and plan["buy"]["line"] == ceiling and plan["buy"]["steps"][0]["done"]
      and not plan["buy"]["steps"][1]["done"] and "come back to" in plan["headline"],
      "broken above: waiting for price to come back to the line")

retested = broken + [(ceiling + 18, ceiling + 19, ceiling + 1, ceiling + 4)]
plan = tp.plan(made(retested), ceiling + 4, chosen, GOLD)
check(plan["buy"]["stage"] == "confirm" and plan["buy"]["steps"][1]["done"],
      "back at the line on a red candle: retested, waiting for confirmation")

confirmed = retested + [(ceiling + 4, ceiling + 14, ceiling + 2, ceiling + 12)]
plan = tp.plan(made(confirmed), ceiling + 12, chosen, GOLD)
buy = plan["buy"]
wick = ceiling + 1
check(buy["stage"] == "ready" and all(step["done"] for step in buy["steps"]),
      "a green candle closing back above it: confirmed, on the last candle")
check(buy["entry"] == round(ceiling + 12, 2) and abs(buy["stop"] - (wick - plan["atr"])) < 0.02
      and "wick" in buy["stop_working"],
      f"entry at the confirmation's close; stop one ATR under the retest's wick ({buy['stop_working']})")
check(abs(buy["ratio"] - round(buy["reward"] / buy["risk"], 2)) < 0.02 and buy["next_line"] is None
      and abs(buy["target"] - (buy["entry"] + chosen["fallback_reward"] * buy["risk"])) < 0.05,
      f"with no line above: the target is {chosen['fallback_reward']:g} times the risk ({buy['target_working']})")
expected = "buy" if buy["rsi_ok"] else "skip"
check(plan["verdict"] == expected and (buy["rsi_ok"] or "RSI" in plan["headline"]),
      f"the verdict follows RSI on the confirmation ({buy['rsi']:.0f}): {plan['verdict']}")

# A sell confirmed right on top of support: it must not aim through the support at a line far beyond.
crowded = tp.plan(made(confirmed), ceiling + 12, dict(chosen, your_levels={"XAU_USD": [ceiling + 13.0]}), GOLD)
check(crowded["verdict"] != "buy" and crowded["buy"]["no_room"] and "no room" in crowded["buy"]["target_working"]
      and crowded["buy"]["ratio"] <= 0, f"a line right past the entry: no room, never a target beyond it ({crowded['headline']})")
spaced = tp.chart_lines.levels([(START + timedelta(hours=4 * index), price, price + 0.5, price - 0.5, price)
                                for index, price in enumerate([100, 110, 103, 110, 107, 110, 111, 100])], 5.0, 1, 2)
check(all(max(price for _i, price in line["swings"]) - min(price for _i, price in line["swings"]) <= 5.0
          for line in spaced), "every swing in a line lies within the merge distance of every other: lines cannot creep")
near = tp.plan(made(confirmed), ceiling + 12, dict(chosen, your_levels={"XAU_USD": [ceiling + 20.0]}), GOLD)
buffer = chosen["target_buffer_atr"] * near["atr"]
check(near["verdict"] == "skip" and "under" in near["headline"] and not near["buy"]["worth"]
      and abs(near["buy"]["target"] - (ceiling + 20 - buffer)) < 0.02 and "ATR" in near["buy"]["target_working"],
      f"a line just above: target a share of the ATR short of it, too little reward, skip ({near['headline']})")
cool = tp.plan(made(confirmed), ceiling + 12, dict(chosen, rsi_high=99, rsi_low=1), GOLD)
check(cool["buy"]["rsi_ok"] and cool["verdict"] == "buy" and "Buy setup confirmed" in cool["headline"],
      "with RSI in range and room to the target: the rules say buy, with every figure")

later = confirmed + [(ceiling + 12, ceiling + 22, ceiling + 10, ceiling + 20)]
gone = tp.plan(made(later), ceiling + 20, chosen, GOLD)
check(gone["buy"]["stage"] == "retest" and gone["buy"]["line"] == ceiling and gone["buy"]["passed"]["line"] == ceiling
      and gone["buy"]["passed"]["when"] and not gone["buy"]["steps"][1]["done"],
      "a candle later, that setup has been and gone: kept as history, not chased -- the line still support, the plan"
      " waits for price to come back to it")
check(f"Buy plan: wait for price to come back to {ceiling:,.2f}, which it broke up through" in gone["headline"]
      and f"the last buy setup, at {ceiling:,.2f}, confirmed at" in gone["headline"] and "has passed" in gone["headline"],
      f"and says so, the setup that passed beside it ({gone['headline'][-220:]})")
ahead = tp.plan(made(later), ceiling + 20, dict(chosen, your_levels={"XAU_USD": [ceiling + 80.0]}), GOLD)
check(ahead["buy"]["line"] == ceiling and ahead["buy"]["stage"] == "retest",
      "a line further up is never the plan while the broken one still does its job: no far line to chase")
back_again = later + [(ceiling + 20, ceiling + 32, ceiling + 18, ceiling + 30), (ceiling + 30, ceiling + 31, ceiling + 1, ceiling + 4)]
again = tp.plan(made(back_again), ceiling + 4, chosen, GOLD)
check(again["buy"]["stage"] == "confirm" and again["buy"]["line"] == ceiling and again["buy"]["returned"],
      f"price back at it after the setup passed: a new visit, waiting for confirmation ({again['headline'][-160:]})")
live = tp.plan(made(confirmed), ceiling + 12, dict(chosen, rsi_high=99, rsi_low=1), GOLD)["buy"]
check(live["confirmed_at"] == made(confirmed)[-1][0] + timedelta(hours=4),
      "a live setup carries when its confirmation candle closed")

# The fifteen-minute page trades the lines the four-hour page chose, not a choice of its own: two highs with
# their indexes gone, the older and lower one first in the list, as a broken 92.996 sat before 95.138 on WTI.
older = {"price": 4040.0, "kind": "high", "touches": 2, "yours": False, "last": 5, "swings": []}
newer = {"price": 4100.0, "kind": "high", "touches": 2, "yours": False, "last": 50, "swings": []}
floor = {"price": 4000.0, "kind": "low", "touches": 2, "yours": False, "last": 40, "swings": []}
mine = tp.plan(made(base), 4060, chosen, GOLD, lines=[floor, older, newer], line_atr=10.0, named=(4000.0, 4100.0))
check(mine["resistance"] == 4100.0 and mine["support"] == 4000.0,
      f"the shorter page keeps the longer page's support and resistance ({mine['support']}, {mine['resistance']})")
none_above = tp.plan(made(base), 4060, chosen, GOLD, lines=[floor, older], line_atr=10.0, named=(4000.0, None))
check(none_above["resistance"] is None and none_above["support"] == 4000.0,
      "and where the longer page has no resistance, neither does the shorter")

# RSI and ATR to four places, as OANDA's own chart writes them, wherever they are said or shown.
check(tp.indicator(52.57794) == "52.5779" and tp.indicator(28.63241) == "28.6324" and tp.indicator(None) == "-",
      "RSI and ATR written to four places, as OANDA writes them")
said = tp.describe(dict(tp.plan(made(base), 4060, chosen, GOLD), entry=None))
shown_rsi = tp.plan(made(base), 4060, chosen, GOLD)["rsi"]
check(f"RSI is {shown_rsi:.4f}," in said, f"and JARVIS says RSI so ({said[-90:]})")

failed = base + [(4050, 4062, 4048, 4060), (4060, ceiling + 6, 4058, ceiling + 4), (ceiling + 4, ceiling + 5, 4070, 4072)]
check(tp.plan(made(failed), 4072, chosen, GOLD)["buy"]["stage"] == "break", "a break that closed back inside is no break")

top = tp.plan(made(broken), ceiling + 18, chosen, GOLD)
check(f"support {ceiling:,.2f} (was resistance) is below" in top["headline"] and top["resistance"] == ceiling,
      "above the resistance: called the support it is now, and what it was, the line still drawn")

# Gold, 10 December 2026: price slipped 2 under the 3,697 ceiling it broke on 3 December, with no close
# under it. A wick through is a test of that support, not a break: still support, and said so.
settle = chosen["break_buffer_atr"] * top["atr"]
dip = tp.plan(made(broken), ceiling - settle / 2, chosen, GOLD)
dipped = next(line for line in dip["levels"] if line["price"] == ceiling)
check(dipped["role"] == "low" and "(was resistance), but no 4-hour candle has closed more than" in dip["headline"]
      and "support being tested, not broken" in dip["headline"],
      f"price poking under a broken ceiling with no close under it: still support, being tested ({dip['headline'][:120]})")

# The fifteen-minute page names the four-hour lines as the four-hour page does: fifteen-minute closes under
# the four-hour support do not make it resistance there (gold, 10 December 2026: 3,697 was support on one
# page and resistance on the other), and its words say the four-hour closes settle it.
quarter_dip = [(START + timedelta(days=30, minutes=15 * index), ceiling + 1, ceiling + 2, ceiling - 9, ceiling - 8)
               for index in range(40)]
on15 = tp.plan(quarter_dip, ceiling - settle / 2, chosen, GOLD, lines=dip["levels"], line_atr=dip["atr"],
               lines_from="4-hour", named=(dip["support"], dip["resistance"]))
check(next(line for line in on15["levels"] if line["price"] == ceiling)["role"] == "low"
      and "(was resistance), but no 4-hour candle has closed more than" in on15["headline"],
      f"the fifteen-minute page calls the four-hour support support, as the four-hour page does ({on15['headline'][:110]})")

# Gold, 10 December 2026: the ceiling broken upward on 3 December, price far above it for days, then back at
# it for the first time, a wick 2 under and no close under. The break is older than retest_candles, but the
# first return to a broken line is its retest: wait for confirmation there, not for a close above it again.
def rally_and_back(rows, top, back_to, steps=10):
    """[rows], then [steps] candles up to [top] and [steps] down to [back_to]: one clear top, as gold's
    3,840 was, not two equal highs side by side that would make a line of their own."""
    out, price = list(rows), rows[-1][3]

    for target in (top, back_to):
        step = (target - price) / steps

        for _ in range(steps):
            opened, price = price, price + step
            rising = price > opened
            out.append((opened, max(opened, price) + (2 if rising else 0.5), min(opened, price) - (0.5 if rising else 2),
                        price))

    return out


old_break = rally_and_back(broken, ceiling + 140, ceiling + 30)
settle_now = chosen["break_buffer_atr"] * tp.plan(made(old_break), ceiling + 30, chosen, GOLD)["atr"]
back = old_break + [(ceiling + 30, ceiling + 31, ceiling - 2, ceiling + 3)]
returned = tp.plan(made(back), ceiling - 1, chosen, GOLD)
r_buy = returned["buy"]
check(r_buy is not None and r_buy["line"] == ceiling and r_buy["stage"] == "confirm" and r_buy["returned"]
      and r_buy["returned"]["visit"] == 1 and all(step["done"] for step in r_buy["steps"][:2]),
      f"back at an old broken ceiling for the first time: the retest, waiting for confirmation"
      f" ({r_buy and r_buy['stage']}, {r_buy and r_buy['returned']})")
check(f"Buy plan: wait for confirmation at {ceiling:,.2f} (retest of the " in returned["headline"]
      and "break, its first return): a 4-hour candle to close back above it" in returned["headline"]
      and "Buy plan: none" not in returned["headline"],
      f"and says so, with the break's date ({returned['headline'][-200:]})")
check(abs(r_buy["stop"] - (ceiling - 2 - chosen["stop_atr"] * returned["atr"])) < 0.02 and "wick" in r_buy["stop_working"],
      f"the stop sits one ATR under this visit's wick ({r_buy['stop_working']})")
on_it = tp.plan(made(old_break + [(ceiling + 30, ceiling + 31, ceiling + 8, ceiling + 10)]), ceiling + 1, chosen, GOLD)
check(on_it["buy"]["stage"] == "confirm" and on_it["buy"]["returned"]
      and "confirmation at" in on_it["headline"],
      "price at the line now on the candle still forming, no finished candle there yet: the retest has begun")
green = tp.plan(made(back + [(ceiling + 3, ceiling + 14, ceiling + 1, ceiling + 12)]), ceiling + 12,
                dict(chosen, rsi_high=99, rsi_low=1), GOLD)
check(green["buy"]["stage"] == "ready" and green["buy"]["entry"] == round(ceiling + 12, 2)
      and abs(green["buy"]["stop"] - (ceiling - 2 - chosen["stop_atr"] * green["atr"])) < 0.02,
      f"a green close back above after the return: confirmed, entry at its close ({green['headline'][:100]})")
away = tp.plan(made(old_break), ceiling + 30, chosen, GOLD)
check(not (away["buy"] and away["buy"].get("returned")),
      "price still well above the old ceiling: no retest yet, nothing to confirm")
# The 4 December trap: the break was retested and confirmed the day after, then price ran away. That setup
# passed; the return days later is a new visit, judged from its own first candle -- never "passed" because
# of the old one.
trapped = rally_and_back(confirmed + [(ceiling + 12, ceiling + 22, ceiling + 10, ceiling + 20)], ceiling + 140,
                         ceiling + 30) + [(ceiling + 30, ceiling + 31, ceiling - 2, ceiling + 3)]
again = tp.plan(made(trapped), ceiling - 1, chosen, GOLD)
check(again["buy"] and again["buy"]["stage"] == "confirm" and again["buy"]["line"] == ceiling
      and again["buy"]["returned"]["visit"] == 2 and "its second return" in again["headline"],
      f"an earlier retest that confirmed and passed does not make this return passed: second return, waiting"
      f" ({again['headline'][-160:]})")
check(not again["buy"]["returned"]["worn"] and "Warning: return" not in again["headline"],
      "a second return carries no third-touch warning")
# The third return since the break: Umer's third-touch rule -- a level hit again and again tends to give way.
third = rally_and_back(trapped + [(ceiling + 3, ceiling + 14, ceiling + 1, ceiling + 12)], ceiling + 90, ceiling + 30) \
    + [(ceiling + 30, ceiling + 31, ceiling - 2, ceiling + 3)]
worn = tp.plan(made(third), ceiling - 1, chosen, GOLD)
check(worn["buy"]["returned"]["visit"] == 3 and worn["buy"]["returned"]["worn"]
      and f"Warning: return 3 to {ceiling:,.2f} since its break" in worn["headline"]
      and "check for a break of structure down" in worn["headline"],
      f"the third return is warned of: check structure before trusting it ({worn['headline'][-200:]})")
check(tp.plan(made(trapped), ceiling - 1, dict(chosen, warn_visit=2), GOLD)["buy"]["returned"]["worn"],
      "the warning starts at the return set in warn_visit, not a number written in")
worn_sell = tp.plan(made([(2 * 4050 - o, 2 * 4050 - l, 2 * 4050 - h, 2 * 4050 - c) for o, h, l, c in third]),
                    2 * 4050 - (ceiling - 1), chosen, GOLD)
check(worn_sell["sell"]["returned"]["worn"] and "check for a break of structure up" in worn_sell["headline"],
      "selling, the mirror: the third return to a broken floor is warned of too")
# A four-hour close more than the buffer under it: the line is resistance again, and no buy retest.
closed_under = back + [(ceiling + 3, ceiling + 4, ceiling - 12, ceiling - 10)]
under = tp.plan(made(closed_under), ceiling - 10, chosen, GOLD)
check(next(line for line in under["levels"] if line["price"] == ceiling)["role"] == "high"
      and not (under["buy"] and under["buy"].get("returned")),
      f"a close under it by more than the buffer ({settle_now:.2f}): resistance again, no buy retest")
# A close a point under it, inside the buffer: still support, still the retest.
inside = tp.plan(made(back + [(ceiling + 3, ceiling + 4, ceiling - 3, ceiling - settle_now / 2)]), ceiling - 1,
                 chosen, GOLD)
check(inside["buy"] and inside["buy"]["returned"] and inside["buy"]["stage"] == "confirm",
      "a close under it by less than the buffer: support being tested, the retest goes on")
# A floor price never broke is a bounce, not a retest: no plan made of it.
floor_line = prices[0]
bounce = tp.plan(made(base + [(4020, 4022, floor_line - 1, floor_line + 2)]), floor_line + 1, chosen, GOLD)
check(not (bounce["buy"] and bounce["buy"].get("returned")),
      "price at a support it never broke: a bounce, not a retest, so not traded as one")
# The sell side, the mirror: a floor broken down long ago, price back up under it.
flip = [(2 * 4050 - o, 2 * 4050 - l, 2 * 4050 - h, 2 * 4050 - c) for o, h, l, c in back]
mirror = tp.plan(made(flip), 2 * 4050 - (ceiling - 1), chosen, GOLD)
check(mirror["sell"] and mirror["sell"]["stage"] == "confirm" and mirror["sell"]["returned"]
      and "Sell plan: wait for confirmation at" in mirror["headline"] and "close back below it" in mirror["headline"],
      f"selling, the mirror image: a broken floor's first return is its retest ({mirror['headline'][-160:]})")
# The fifteen-minute page: the four-hour line's job and the return, on fifteen-minute candles; the break
# itself is off these candles, so its date is not given.
on15_rows = [(START + timedelta(days=40, minutes=15 * index), ceiling + 9 - index * 0.2, ceiling + 10 - index * 0.2,
              ceiling + 7 - index * 0.2, ceiling + 8 - index * 0.2) for index in range(40)]
on15_rows.append((on15_rows[-1][0] + timedelta(minutes=15), ceiling + 0.5, ceiling + 1, ceiling - 1, ceiling + 0.4))
four = tp.plan(made(back), ceiling - 1, chosen, GOLD)
fifteen = tp.plan(on15_rows, ceiling, chosen, GOLD, lines=four["levels"], line_atr=four["atr"], lines_from="4-hour",
                  named=(four["support"], four["resistance"]))
check(fifteen["buy"] and fifteen["buy"]["stage"] == "confirm" and "(retest of its break)" in fifteen["headline"],
      f"the fifteen-minute page sees the same retest of the four-hour line ({fifteen['headline'][-160:]})")

# Look left for the target. OANDA gold's real four-hour candles of 10 December 2026: the buy at the 3,697 retest
# aimed at 4,131, past the 9 December lows (3,718 and 3,737) and the 3,778-3,801 ceiling a trader sees at once.
# Every level price turned at twice or more stops a trade short as surely as a line does.
with open(ROOT / "tools" / "fixtures" / "gold-4h-2026-12-10.csv", encoding="utf-8") as handle:
    december = [(datetime.strptime("2026 " + row["start (UK)"], "%Y %d %b %H:%M").replace(tzinfo=timezone.utc),
                 float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]))
                for row in csv.DictReader(handle)]

dec = tp.plan(december, 3686.5, chosen, GOLD)
dec_buy = dec["buy"]
zone_prices = [zone["price"] for zone in dec["look_left"]]
check(dec_buy["line"] in (dec["support"], dec["resistance"]) and abs(dec_buy["line"] - 3697.18) < 0.1 and dec_buy["stage"] == "confirm"
      and dec_buy["returned"], f"real gold, 10 Dec: the buy plan is the retest at 3,697 ({dec['headline'][-220:]})")
check(3700 < dec_buy["target"] < 3730 and "price turned there" in dec_buy["target_working"]
      and dec_buy["next_line"] < 3740,
      f"the target sits short of the 9 December lows, not at 4,131 ({dec_buy['target_working']})")
check(any(3778 <= price <= 3802 for price in zone_prices) and any(3715 <= price <= 3740 for price in zone_prices),
      f"looking left, the 9 Dec lows and the 3,778-3,801 ceiling are both seen ({[round(p) for p in zone_prices]})")
check(not dec_buy["worth"] and "not worth taking" in dec["headline"] and dec["verdict"] == "wait",
      f"too little room to them for the rules: said plainly ({dec_buy['ratio']} : 1)")
check(len(dec["zones"]) <= 4 and sum(zone["price"] > 3686.5 for zone in dec["zones"]) <= 2
      and all(zone.get("zone") and zone["touches"] >= 2 for zone in dec["zones"]),
      "the panel gets the nearest two look-left levels each side of the price, no more")
check(tp.plan(december, 3686.5, dict(chosen, zone_peak_atr=50), GOLD)["buy"]["target"] > 4000,
      "with look-left switched off (a high bar), the target is the far line again: the zones made the difference")
# The default, Umer's choice: three times the risk, with every line and level on the way named as a warning --
# price stalled there before, so watch it there.
three = tp.plan(december, 3686.5, defaults, GOLD)["buy"]
check(three["ratio"] == 3.0 and three["worth"] and abs(three["target"] - (three["entry"] + 3 * three["risk"])) < 0.02
      and "on the way, price stalled at 3,727.17 (4-hour), 3,791.62 (4-hour)" in three["target_working"],
      f"target three times the risk, the 9 Dec lows and the ceiling above named on the way ({three['target_working']})")
check([round(stall["price"]) for stall in three["stalls"]] == [3727, 3792, 3843],
      f"the warnings are the levels between entry and target, nearest first ({three['stalls']})")
three_said = tp.plan(december, 3686.5, defaults, GOLD)["headline"]
check("target 3,848.04; on the way price stalled at 3,727.17 (4-hour)" in three_said and "watch there" in three_said
      and "not worth" not in three_said, f"and the words say so ({three_said[-200:]})")
ready3 = tp.plan(made(confirmed), ceiling + 12, dict(defaults, rsi_high=99, rsi_low=1, your_levels={"XAU_USD": [ceiling + 20.0]}),
                 GOLD)
check(ready3["verdict"] == "buy" and "On the way price stalled at" in ready3["headline"]
      and abs(ready3["buy"]["target"] - (ready3["buy"]["entry"] + 3 * ready3["buy"]["risk"])) < 0.02,
      f"a confirmed setup with a line just above: still 1:3, the line a warning, not a skip ({ready3['headline']})")
sold3 = tp.plan(made(flip), 2 * 4050 - (ceiling - 1), defaults, GOLD)["sell"]
check(abs(sold3["target"] - (sold3["entry"] - 3 * sold3["risk"])) < 0.02 and sold3["target"] < sold3["entry"],
      "selling: three times the risk below the entry, the mirror image")
# Fifteen-minute candles lying wholly under the four-hour support are not visits to it: no retest invented,
# confirmed and passed, and no buy sent to 4,141 (gold, 10 December 2026, 21:30).
slide = [(START + timedelta(days=100, minutes=15 * index), 3740 - 3.5 * index, 3741 - 3.5 * index,
          3736 - 3.5 * index, 3737 - 3.5 * index) for index in range(12)]
slide += [(slide[-1][0] + timedelta(minutes=15), 3700, 3701, 3695, 3700.5),
          (slide[-1][0] + timedelta(minutes=30), 3700.5, 3702, 3696, 3698)]
slide += [(slide[-1][0] + timedelta(minutes=15 * (step + 1)), 3690 - 2 * step, 3690.5 - 2 * step, 3687.5 - 2 * step,
           3688 - 2 * step) for step in range(10)]
under = [(START + timedelta(days=99, minutes=15 * index), 3745, 3747, 3743, 3745) for index in range(30)] + slide
slid = tp.plan(under, 3670.0, dict(defaults, granularity="M15"), GOLD, lines=dec["levels"], line_atr=dec["atr"],
               lines_from="4-hour", named=(dec["support"], dec["resistance"]), zones=dec["look_left"])
check(slid["buy"] and slid["buy"]["stage"] == "break" and abs(slid["buy"]["line"] - 3697.18) < 0.1
      and "4,141" not in slid["headline"] and not slid.get("buy_passed"),
      f"candles all under the line are no visit to it: wait for a close back above 3,697 ({slid['headline'][-140:]})")

# On the fifteen-minute page the four-hour levels come along, and its own shelves count too.
dec15 = [(START + timedelta(days=100, minutes=15 * index), 3690 + 4 * (index % 8 < 4), 3698 + 4 * (index % 8 < 4),
          3686 + 4 * (index % 8 < 4), 3692 + 4 * (index % 8 < 4)) for index in range(60)]
dec15 += [(dec15[-1][0] + timedelta(minutes=15 * (step + 1)), 3692 + 3 * step, 3696 + 3 * step + (6 if step == 6 else 0),
           3690 + 3 * step, 3695 + 3 * step) for step in range(12)]
dec15 += [(dec15[-1][0] + timedelta(minutes=15 * (step + 1)), 3727 - 3 * step, 3728 - 3 * step, 3722 - 3 * step,
           3724 - 3 * step) for step in range(10)]
page = tp.plan(dec15, 3697.0, chosen, GOLD, lines=dec["levels"], line_atr=dec["atr"], lines_from="4-hour",
               named=(dec["support"], dec["resistance"]), zones=dec["look_left"])
check(page["buy"] and page["buy"]["target"] < 3740 and "price turned there" in page["buy"]["target_working"],
      f"the fifteen-minute page looks left too ({page['buy'] and page['buy']['target_working']})")
check(any(zone.get("from") == "4-hour" for zone in page["look_left"]),
      "and carries the four-hour levels, said as the four-hour chart's")

# Gold at 22:00 on 10 December 2026: the four-hour candle closed at 3,683, under 3,697 by more than the buffer, so
# it is resistance. Both pages must read it the same way: the four-hour page waits for the sell's retest, so the
# fifteen-minute page does too, though its own break is more than entry_retest_candles fifteen-minute candles old.
closed_under_dec = december + [(december[-1][0] + timedelta(hours=4), 3722.61, 3729.13, 3680.0, 3683.2)]
four_dec = tp.plan(closed_under_dec, 3683.2, defaults, GOLD)
evening, previous = [3705 + (1 if index % 2 else -1) for index in range(30)], None
for start_at, end_at in ((3705, 3716), (3716, 3703), (3703, 3716), (3716, 3700), (3700, 3689), (3689, 3697),
                         (3697, 3692), (3692, 3683)):
    count = max(3, round(abs(end_at - start_at) / 2))
    evening += [start_at + (end_at - start_at) * (step + 1) / count for step in range(count)]
quarters, previous = [], evening[0]
for index, closed_at in enumerate(evening):
    quarters.append((START + timedelta(days=100, minutes=15 * index), previous, max(previous, closed_at) + 0.6,
                     min(previous, closed_at) - 0.6, closed_at))
    previous = closed_at
evening_page = tp.plan(quarters, 3683.2, tp.entry_chosen(defaults), GOLD, lines=four_dec["levels"],
                       line_atr=four_dec["atr"], lines_from="4-hour", named=(four_dec["support"], four_dec["resistance"]),
                       zones=four_dec["look_left"])
check(four_dec["sell"]["stage"] == "retest" and evening_page["sell"] and evening_page["sell"]["stage"] == "retest"
      and evening_page["sell"]["line"] == four_dec["sell"]["line"]
      and "Sell plan: wait for price to come back to 3,697.18, which it broke down through" in evening_page["headline"],
      f"both pages wait for the sell's retest at 3,697 ({evening_page['headline'][-220:]})")
check(any(stall["from"] == "15-minute" and 3700 < stall["price"] < 3720 for stall in evening_page["buy"]["stalls"])
      and any(stall["from"] == "15-minute" and stall["price"] < 3697 for stall in evening_page["sell"]["stalls"]),
      f"fifteen-minute shelves near the line are warned of, each measured by its own chart's ATR, buying and selling"
      f" ({evening_page['buy']['stalls']}, {evening_page['sell']['stalls']})")
check(all(zone.get("atr") for zone in evening_page["look_left"])
      and all(abs(zone["atr"] - four_dec["atr"]) < 0.001 for zone in evening_page["look_left"] if zone["from"] == "4-hour")
      and all(abs(zone["atr"] - evening_page["atr"]) < 0.001 for zone in evening_page["look_left"]
              if zone["from"] == "15-minute"),
      "every look-left level carries the ATR of the chart it was found on")

# Silver, 14 December 2026: its 42.338 floor is the lows of 2 and 11 December. Price rising through that price on
# 26 November, before either low, is no break of a line that did not yet exist -- so price at the floor today is
# a bounce, not a retest, and is not traded as one; the sell waits for a four-hour close below it, and the buy
# for the resistance above, not for a close back over a support never lost.
SILVER = {"name": "Silver", "instrument": "XAG_USD", "decimals": 5}
with open(ROOT / "tools" / "fixtures" / "silver-4h-2026-12-14.csv", encoding="utf-8") as handle:
    silver_dec = [(datetime.strptime("2026 " + row["start (UK)"], "%Y %d %b %H:%M").replace(tzinfo=timezone.utc),
                   float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"]))
                  for row in csv.DictReader(handle)]

floor_dec = tp.plan(silver_dec, 42.167, defaults, SILVER)
silver_floor = next(line for line in floor_dec["levels"] if abs(line["price"] - 42.33775) < 0.001)
check(abs(floor_dec["support"] - 42.33775) < 0.001 and silver_floor["role"] == "low"
      and silver_dec[tp._formed(silver_dec, silver_floor)][0].strftime("%d %b %H:%M") == "11 Dec 02:00",
      "silver's floor is a line from its second low, 11 December, read from its own swings")
check(floor_dec["verdict"] == "wait" and "setup confirmed" not in floor_dec["headline"]
      and not (floor_dec["buy"] and floor_dec["buy"].get("returned")),
      f"price at a floor never broken since it formed: a bounce, no buy setup ({floor_dec['headline'][:120]})")
check(floor_dec["sell"]["stage"] == "break" and abs(floor_dec["sell"]["line"] - 42.33775) < 0.001
      and "Sell plan: wait for a 4-hour close below 42.33775" in floor_dec["headline"],
      "the sell waits for a four-hour close below the floor, though price pokes under it now")
check(floor_dec["buy"]["stage"] == "break" and abs(floor_dec["buy"]["line"] - floor_dec["resistance"]) < 0.001
      and "Buy plan: wait for a 4-hour close above 47.28425" in floor_dec["headline"],
      f"and the buy waits for the resistance above, not a close back over a support never lost")
# A close under the floor by more than the buffer, after it formed, then one back over it: a real break and
# reclaim, so the buy waits on the retest there.
reclaimed = silver_dec + [(silver_dec[-1][0] + timedelta(hours=4 * (step + 1)), *row) for step, row in
                          enumerate([(42.8, 42.85, 41.85, 41.9), (41.9, 42.75, 41.85, 42.7), (42.7, 42.75, 42.3, 42.42)])]
again_silver = tp.plan(reclaimed, 42.40, defaults, SILVER)
check(again_silver["buy"]["stage"] == "confirm" and abs(again_silver["buy"]["line"] - 42.33775) < 0.001,
      f"a break and reclaim after the floor formed still counts: the retest, waiting for confirmation"
      f" ({again_silver['headline'][:140]})")

# Silver's fifteen-minute page, 14 December 2026: fifteen-minute closes broke the four-hour 42.338 floor down, a
# sell was retested, confirmed and passed, and price slid on. The four-hour floor is still support on four-hour
# closes, but on these candles it is broken down -- so the next sell there is price coming back up to it, not
# "none"; and the buy waits for a fifteen-minute close back over it.
afternoon = [42.7 + (0.03 if index % 2 else -0.03) for index in range(30)]
for start_at, end_at, count in ((42.7, 42.45, 5), (42.45, 42.2, 4), (42.2, 42.34, 4), (42.34, 42.17, 3), (42.17, 41.94, 8)):
    afternoon += [start_at + (end_at - start_at) * (step + 1) / count for step in range(count)]
silver_quarters, previous = [], afternoon[0]
for index, closed_at in enumerate(afternoon):
    silver_quarters.append((START + timedelta(days=104, minutes=15 * index), previous, max(previous, closed_at) + 0.02,
                            min(previous, closed_at) - 0.02, closed_at))
    previous = closed_at
silver_four = tp.plan(silver_dec, 41.943, defaults, SILVER)
silver_page = tp.plan(silver_quarters, 41.943, tp.entry_chosen(defaults), SILVER, lines=silver_four["levels"],
                      line_atr=silver_four["atr"], lines_from="4-hour",
                      named=(silver_four["support"], silver_four["resistance"]), zones=silver_four["look_left"])
check(silver_page["sell"] and silver_page["sell"]["stage"] == "retest" and abs(silver_page["sell"]["line"] - 42.33775) < 0.001
      and "Sell plan: wait for price to come back to 42.33775, which it broke down through" in silver_page["headline"],
      f"fifteen-minute closes under the four-hour floor: the sell waits for price to come back to it"
      f" ({silver_page['headline'][-200:]})")
check(silver_page["buy"]["stage"] == "break" and "Buy plan: wait for a 15-minute close above 42.33775" in silver_page["headline"]
      and silver_four["sell"]["stage"] == "break" and "Sell plan: wait for a 4-hour close below 42.33775" in silver_four["headline"],
      "the buy waits to reclaim it on fifteen-minute closes, and the four-hour page still waits for its own close below")
check(f"Sell plan: wait for a 4-hour close below 42.33775 -- target {silver_four['sell']['target']:,.5f}; nothing on the way"
      in silver_four["headline"] and "-- target" in silver_page["headline"].split("Sell plan:")[1],
      f"every plan names its target, even with nothing on the way ({silver_four['headline'][-90:]})")
flipped_quarters = [(when, 2 * 42.33775 - o, 2 * 42.33775 - l, 2 * 42.33775 - h, 2 * 42.33775 - c)
                    for when, o, h, l, c in silver_quarters]
ceiling_line = dict(silver_floor, kind="high", role="high", swings=[])
mirror_page = tp.plan(flipped_quarters, 2 * 42.33775 - 41.943, tp.entry_chosen(defaults), SILVER, lines=[ceiling_line],
                      line_atr=silver_four["atr"], lines_from="4-hour", named=(None, ceiling_line["price"]))
check(mirror_page["buy"] and mirror_page["buy"]["stage"] == "retest"
      and "Buy plan: wait for price to come back to 42.33775, which it broke up through" in mirror_page["headline"],
      f"the mirror: fifteen-minute closes over a four-hour ceiling, the buy waits for price to come back to it"
      f" ({mirror_page['headline'][-160:]})")

# The same rules on a market priced in single figures: lines, figures and words to its own decimals.
gas_rows = [(o / 1000, h / 1000, l / 1000, c / 1000) for o, h, l, c in zigzag(low=3010, high=3090, wick=2)]
gas = tp.plan(made(gas_rows + [(3.05, 3.052, 3.046, 3.05)]), 3.05, chosen,
              {"name": "Natural Gas", "instrument": "NATGAS_USD", "decimals": 3})
check(gas["verdict"] == "wait" and "Natural Gas is between support 3.008 and resistance 3.092" in gas["headline"]
      and gas["buy"]["stop_working"].count(".") >= 2 and gas["atr"] < 1,
      f"a market priced in single figures reads the same way, to its own decimals ({gas['headline']})")

# Words and chart agree, on every market: each price the plan names is a line on the chart, and a line a plan
# has broken and waits to retest is called the support (or resistance) it now is.
def named_lines_drawn(found):
    drawn = {line["price"] for line in found["levels"]}
    named = [found.get("support"), found.get("resistance")] + [found[side]["line"] for side in ("buy", "sell")
                                                               if found.get(side)]
    in_words = found["verdict"] != "wait" or all(f"{value:,.{found['decimals']}f}" in found["headline"]
                                                 for value in named[:2] if value)
    return all(value in drawn for value in named if value is not None) and in_words


plans = [tp.plan(made(rows), rows_price, chosen, GOLD) for rows, rows_price in
         ((broken, ceiling + 18), (retested, ceiling + 4), (confirmed, ceiling + 12))]
plans.append(tp.plan(real, real[-1][4], chosen, GOLD))
check(all(named_lines_drawn(found) for found in plans),
      "every line the words name is drawn, and the support and resistance named are the ones drawn")
check(plans[0]["resistance"] == plans[0]["buy"]["line"] and plans[0]["buy"]["stage"] == "retest"
      and "(was resistance) is below" in plans[0]["headline"],
      "a resistance broken upward and awaiting its retest is said to be broken, and the plan waits on that line")

# ---- reading OANDA ------------------------------------------------------------------------------


class Oanda:
    MARKETS = {"XAU_USD": ("Gold", 2), "WTICO_USD": ("West Texas Oil", 3)}

    def __init__(self, rows, open_market=True, broken=False, entry_rows=None, entry_broken=False):
        self.rows, self.open_market, self.broken, self.asked = rows, open_market, broken, []
        self.entry_rows, self.entry_broken = entry_rows or rows, entry_broken
        self.now = (entry_rows or rows)[-1][4]

    def instrument(self, name):
        if name not in self.MARKETS:
            raise oanda.OandaError(f"this account cannot trade {name}")

        shown, places = self.MARKETS[name]
        return {"name": name, "display_name": shown, "price_decimals": places}

    def candles(self, name, granularity, count, align_utc=False, mid=False):
        self.asked.append((name, granularity, count, align_utc, mid))

        if self.broken or (granularity == "M15" and self.entry_broken):
            raise oanda.OandaError("OANDA answered 503")

        rows = self.entry_rows if granularity == "M15" else self.rows
        return rows[-count:], [row[4] for row in rows[-count:]]

    def forming(self, name, granularity, align_utc=False, mid=False):
        rows = self.entry_rows if granularity == "M15" else self.rows
        start = rows[-1][0] + (timedelta(minutes=15) if granularity == "M15" else timedelta(hours=4))
        return (start, rows[-1][4], rows[-1][4] + 1, rows[-1][4] - 1, self.now)

    def price(self, name):
        if not self.open_market:
            raise oanda.OandaError(f"no price for {name} just now (the market may be closed)")

        return self.now - 0.5, self.now + 0.5, START


def made15(rows, start=START + timedelta(days=30)):
    """Fifteen-minute candles from (open, high, low, close) rows."""
    return [(start + timedelta(minutes=15 * index), *row) for index, row in enumerate(rows)]


# Fifteen-minute candles under the four-hour floor's line: broken above it, retested, confirmed on the last.
floor = prices[0]
quarter = ([(4050.0 - 0.3 * index, 4051.0 - 0.3 * index, 4049.0 - 0.3 * index, 4050.0 - 0.3 * index)
            for index in range(180)]
           + [(3997.0, 3999.0, 3995.0, 3998.0), (3998.0, floor + 9, 3997.0, floor + 8),
              (floor + 8, floor + 12, floor + 6, floor + 11), (floor + 11, floor + 12, floor + 1, floor + 3),
              (floor + 3, floor + 10, floor + 2, floor + 9)])
shown = []
tp.set_listeners(on_plan=shown.append, on_hide=lambda: shown.append("hidden"))
client = Oanda(range_candles, entry_rows=made15(quarter))
said = tp.show("jarvis shall i buy or sell gold", client)
check(client.asked == [("XAU_USD", "H4", chosen["candles"], False, True),
                      ("XAU_USD", "M15", chosen["entry_candles"], False, True)]
      and shown and shown[-1]["price"] == floor + 9 and shown[-1]["live"] and shown[-1]["symbol"] == "XAU_USD",
      "gold: OANDA's four-hour candles from its own day, then the fifteen-minute ones, at mid prices as OANDA's"
      " chart draws them")
entry = shown[-1]["entry"]
check(entry and entry["timeframe"] == "15-minute" and entry["lines_from"] == "4-hour"
      and [line["price"] for line in entry["levels"]] == [line["price"] for line in shown[-1]["levels"]],
      "the fifteen-minute page works against the four-hour chart's lines")
check(shown[-1]["forming"] and entry["forming"] and shown[-1]["forming"][0] > shown[-1]["candles"][-1][0]
      and entry["forming"][4] == shown[-1]["price"],
      "each page carries the candle still forming, after the last finished one, so the chart reaches now")
check(entry["atr"] < shown[-1]["atr"] and entry["line_atr"] == shown[-1]["atr"],
      f"its stop sized by its own, smaller ATR ({entry['atr']} against {shown[-1]['atr']})")
check(entry["buy"]["stage"] == "ready" and entry["buy"]["line"] == floor and "15-minute" in entry["buy"]["steps"][0]["text"],
      "a break, retest and confirmation on fifteen-minute candles at the four-hour line")
check(f"Gold is {floor + 9:,.0f} on the 4-hour chart" in said and "On the 15-minute chart" in said and "panel" in said
      and len(said) < 600, f"said briefly, both charts; the panel holds the rest ({said})")
check(tp.refresh() and shown[-1]["refreshed"] and len(client.asked) == 4,
      "refreshed while open: read again, and shown without a word")
tp.show("shall i buy or sell gold", Oanda(range_candles, entry_broken=True))
check(shown[-1]["entry"] is None and "503" in shown[-1]["entry_error"] and shown[-1]["verdict"],
      "the fifteen-minute candles unreadable: the four-hour page still stands, the reason kept")
client = Oanda(made([(o / 50, h / 50, l / 50, c / 50) for o, h, l, c in base] + [(81.0, 81.04, 80.92, 81.0)]))
said = tp.show("should i go long on crude oil", client)
check(client.asked[0][0] == "WTICO_USD" and shown[-1]["instrument"] == "West Texas Oil" and shown[-1]["decimals"] == 3
      and said.startswith("West Texas Oil is 81.000"),
      f"any market: oil is read by OANDA's name and shown by its own ({said[:60]})")
tp.show("shall i buy or sell gold", Oanda(range_candles, open_market=False))
check(not shown[-1]["live"] and shown[-1]["price"] == 4050.0, "with the market shut, the last close")
said = tp.show("shall i buy or sell gold", Oanda(range_candles, broken=True))
check("couldn't read the gold chart" in said and "503" in said, f"OANDA unreadable: said plainly ({said})")
said = tp.show("should i sell silver", Oanda(range_candles))
check("cannot trade XAG_USD" in said, f"a market the account does not offer: said ({said})")
said = tp.show("shall i buy or sell", Oanda(range_candles))
check(said.startswith("Which market") and "gold" in said and "natural gas" in said,
      f"no market named: asked which, with what can be read ({said[:80]})")
check(tp.hide() and shown[-1] == "hidden", "and put away")

# ---- what is asked ----------------------------------------------------------------------------------

asked = ("jarvis shall i buy or sell gold", "should i sell gold", "should i go long on gold", "gold plan",
         "what's the plan for gold", "is it a good time to buy gold", "should i buy silver",
         "shall i short natural gas", "copper trade setup", "should i go long on crude oil")
not_asked = ("remind me to buy gold earrings", "how has the gold trader done", "turn on the gold trader",
             "set a price alert for gold", "what is gold at", "close the gold plan", "should i buy or sell")
check(all(tp.wanted(text) for text in asked), "a question about trading a market is recognised")
check(not any(tp.wanted(text) for text in not_asked), "other sentences about it are left to their own routes")
check(tp.which("should i go long on crude oil") == ("crude oil", "WTICO_USD")
      and tp.which("shall i buy brent crude")[1] == "BCO_USD", "the longest name wins: crude oil, brent crude")
check(tp.dismissed("close the gold plan") and tp.dismissed("hide the trade plan")
      and tp.dismissed("close the oil chart") and not tp.dismissed("close my gold trade"),
      "closing the plan, and not a trade")

try:
    import commands  # noqa: E402  (Windows only: it drives the desktop)
except ImportError as error:
    print(f"SKIP routing: the command router needs Windows ({error})")
else:
    trader = commands._fast_path("how has the gold trader done")
    check(commands._fast_path("shall i buy or sell gold")["intent"] == "trade_plan"
          and commands._fast_path("should i go long on oil")["intent"] == "trade_plan"
          and commands._fast_path("close the gold plan")["intent"] == "trade_plan_hide"
          and (trader is None or trader["intent"] != "trade_plan"),
          "routed without a model call; the gold trader's own questions are not")

source = (ROOT / "actions" / "trade_plan.py").read_text(encoding="utf-8")
check("market_order" not in source and "close_trade" not in source and "move_stop" not in source,
      "nothing here can place, move or close a trade")

with open(os.path.join(folder, tp.SETTINGS_NAME), "w", encoding="utf-8") as handle:
    handle.write('{"granularity": "H3", "stop_atr": -1, "your_levels": {"XAU_USD": [4100, "x", true]},'
                 ' "min_reward": "lots", "markets": {"Gold": "XAU_USD", "tin": "not an instrument"}}')

fixed = tp.settings()
check(fixed["granularity"] == "H4" and fixed["stop_atr"] == 1.0 and fixed["your_levels"] == {"XAU_USD": [4100.0]}
      and fixed["min_reward"] == 2.0 and fixed["markets"] == {"gold": "XAU_USD"},
      "nonsense in the settings falls back to the defaults; a market needs a real OANDA name")
os.remove(os.path.join(folder, tp.SETTINGS_NAME))

# ---- the panel ------------------------------------------------------------------------------------

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from trade_plan_panel import TradePlanPanel  # noqa: E402

panel = TradePlanPanel()

for name, found in (("wait", tp.plan(range_candles, 4050.0, chosen, GOLD)),
                    ("ready", tp.plan(made(confirmed), ceiling + 12, chosen, GOLD)), ("december", dec),
                    ("gas", gas)):
    panel._on_plan(found)
    image = panel.grab()
    check(not image.isNull() and panel._pages[0].height() > panel.height() and not panel._tabs[1].isVisible(),
          f"the {name} plan draws, scrollable; no second page without entry candles")

    if os.environ.get("TRADE_PLAN_SHOTS"):
        image.save(os.path.join(os.environ["TRADE_PLAN_SHOTS"], f"plan-{name}.png"))

check("NATURAL GAS" in panel._title.text() and "4-HOUR" in panel._title.text() and "3.050" in panel._subtitle.text()
      and "last candle closed" in panel._subtitle.text() and "the one forming closes" in panel._subtitle.text(),
      "titled with the market, the timeframe, its price, when the last candle closed and when the forming one will")
quoted = tp.read("shall i buy or sell gold", Oanda(range_candles, entry_rows=made15(quarter)))
panel._on_plan(quoted)
check(quoted["price_at"] == tp._uk(START, "%H:%M:%S") and quoted["entry"]["price_at"] == quoted["price_at"]
      and f"at {quoted['price_at']} UK" in panel._subtitle.text(),
      f"the price is said with the moment OANDA quoted it, on both pages: a reading, not a ticker"
      f" ({panel._subtitle.text()[:80]})")
shut = tp.read("shall i buy or sell gold", Oanda(range_candles, open_market=False))
check(shut["price_at"] is None, "with the market shut, the last close is said as such, with no quote time")

both = tp.read("shall i buy or sell gold", Oanda(range_candles, entry_rows=made15(quarter)))
panel._on_plan(both)
check(panel._showing == 0 and panel._tabs[1].isVisible() and panel._tabs[1].text() == "15-MINUTE"
      and panel._refresh.isActive(), "with entry candles: two pages, the four-hour first, and a fresh reading booked")
panel._turn_to(1)
check(panel._scroll.widget() is panel._pages[1] and "15-MINUTE" in panel._title.text() and panel._tabs[1].isChecked(),
      "the second page: the fifteen-minute plan")
panel._scroll.verticalScrollBar().setValue(120)
panel._on_plan(dict(both, refreshed=True))
check(panel._showing == 1 and panel._scroll.verticalScrollBar().value() == 120,
      "a fresh reading keeps the page and the place scrolled to")
image = panel.grab()
check(not image.isNull(), "the fifteen-minute page draws")

if os.environ.get("TRADE_PLAN_SHOTS"):
    image.save(os.path.join(os.environ["TRADE_PLAN_SHOTS"], "plan-15m.png"))

import contextlib  # noqa: E402
import io  # noqa: E402

from tools import trade_plan as cli  # noqa: E402

printed = io.StringIO()

with contextlib.redirect_stdout(printed):
    cli.report(both)

cli_source = (ROOT / "tools" / "trade_plan.py").read_text(encoding="utf-8")
check('load_dotenv(ROOT / ".env")' in cli_source, "tools/trade_plan.py reads the OANDA token from .env, as JARVIS does")
check("peaks" in printed.getvalue() and "(support)" in printed.getvalue() and "15-minute:" in printed.getvalue(),
      "tools/trade_plan.py prints every line with the peaks that made it, and both pages' verdicts")
saved = tp.files.root()
cli.save(both)
kept = os.path.join(saved, f"trade-plan-candles-{both['symbol']}.csv")
check(os.path.exists(kept) and folder_organizer.is_protected(os.path.basename(kept))
      and len(open(kept, encoding="utf-8").read().splitlines())
      == len(both["read_candles"]) + 1, "--save keeps every candle the lines came from, to check them against")

panel._on_plan(tp.read("shall i buy or sell gold", Oanda(range_candles, entry_broken=True)))
panel._turn_to(1)
check(panel._pages[1].error and "503" in panel._pages[1].error, "entry candles unreadable: that page says why")
panel._on_hide()
check(not panel._refresh.isActive(), "and put away, it stops reading")

sys.exit(1 if failures else 0)
