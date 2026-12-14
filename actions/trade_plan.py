"""Should I buy or sell gold, silver, oil...? The plan, worked out on the chart, with every figure shown.

Asked "shall I buy or sell gold" -- or silver, oil, copper, any market in the
"markets" setting -- JARVIS does not guess where the price goes. It reads
OANDA's four-hour candles for that market and lays out the rules this trading
is done by -- a line breaks, price comes back to test it, a candle confirms --
with the exact prices for each step and where it stands on each:

    the lines     as a trader draws them: resistance through the two most recent
                  highs that are close together (within [merge_atr] ATRs), above
                  the price; support through the two most recent such lows below
                  it. A high is a candle higher than the [swing_strength] either
                  side that stands out -- price rose [peak_atr] ATRs to it and
                  fell as far from it, within [peak_candles] candles -- so the
                  wobbles in a range are not highs. Older pairs make the further
                  lines, for targets. Your own lines (your_levels, by market) are
                  drawn and used alongside.
    the plans     one to buy and one to sell. Buying: a candle closes above
                  the resistance (the break), price comes back down to it (the
                  retest), and a candle closes back above it (the confirmation)
                  with RSI above 50 -- momentum with buyers -- but under
                  rsi_high, not already overbought. Selling is the mirror image.
                  A break more than [retest_candles] candles old with no retest
                  has run away, and is not chased -- until price comes back to
                  the line still doing its new job (a ceiling turned support):
                  that return is the retest, however old the break, and the
                  plan waits for the confirmation there. Breaks and jobs both
                  need a close more than [break_buffer_atr] past the line.
    the figures   entry at the confirmation's close (the line, until then); the
                  stop beyond the retest's wick by [stop_atr] ATRs (beyond the
                  line, until a wick exists); the target [target_buffer_atr]
                  ATRs short of the next line, so price need not reach the line
                  itself -- in ATRs, so it suits gold and natural gas alike;
                  reward : risk worked out, and under [min_reward] the plan
                  says skip. With no line in the way, the target is
                  [fallback_reward] times the risk.

Every market is read the same way; only its prices differ, written to OANDA's
own decimal places for it. Rules, not a forecast: it says what has to happen
before a trade and where, never that it will. The answer opens in its own
panel (trade_plan_panel.py): the chart with the lines and each plan's path
drawn on it, RSI beneath, the plans step by step, and the working. Read-only:
it reads candles and the price, and places nothing.

Settings in trade-plan.json in the JARVIS folder:

    markets              {"gold": "XAU_USD", "silver": "XAG_USD", ...}: what you call a
                         market, and OANDA's name for it; add any instrument OANDA offers
    your_levels          {"XAU_USD": [4114, 4229]}: your own lines, by OANDA's name
    entry_granularity    "M15": a second page timing the trade on these candles against the
                         lines above (null: none); entry_candles, entry_shown_candles,
                         entry_retest_candles as for the chart's own
    granularity, utc_candles, mid_prices, candles, shown_candles, swing_strength, merge_atr, min_touches, peak_atr,
    peak_candles, lookback_candles,
    stop_atr, target_buffer_atr, min_reward, fallback_reward, retest_candles,
    touch_atr, rsi_high, rsi_low, break_buffer_atr
"""

import json
import os
import re
from datetime import timedelta, timezone

from actions import chart_lines, files, gold_strategy, oanda


SETTINGS_NAME = "trade-plan.json"

DEFAULTS = {
    # What you call each market, and OANDA's name for it. Longer names are matched first, so
    # "crude oil" is not read as "oil" alone; add any instrument your OANDA account offers.
    "markets": {
        "gold": "XAU_USD", "silver": "XAG_USD", "platinum": "XPT_USD", "palladium": "XPD_USD",
        "copper": "XCU_USD", "oil": "WTICO_USD", "crude oil": "WTICO_USD", "crude": "WTICO_USD",
        "us oil": "WTICO_USD", "wti": "WTICO_USD", "brent": "BCO_USD", "brent crude": "BCO_USD",
        "natural gas": "NATGAS_USD", "nat gas": "NATGAS_USD", "corn": "CORN_USD", "wheat": "WHEAT_USD",
        "soybeans": "SOYBN_USD", "soya beans": "SOYBN_USD", "sugar": "SUGAR_USD",
    },
    # OANDA's candle size, and how many are read and shown.
    "granularity": "H4",
    # false: OANDA's own day, starting 17:00 New York time -- the four-hour candles TradingView draws for
    # OANDA (in summer 21:00, 01:00, 05:00 ... UTC). true: on UTC's hours (00:00, 04:00 ...) instead.
    "utc_candles": False,
    # true: prices halfway between bid and ask, as OANDA's own chart (trade.oanda.com) draws them, so a
    # candle here is the same candle there, colour and all; false: the bid, as the gold trader trades.
    "mid_prices": True,
    "candles": 200,
    "shown_candles": 60,
    # The second page: the same plan timed on shorter candles, against the lines drawn on the chart above
    # -- the lines from four-hour candles, the moment from fifteen-minute ones. null: no second page.
    "entry_granularity": "M15",
    "entry_candles": 200,
    "entry_shown_candles": 96,
    "entry_retest_candles": 12,
    # A swing high is higher than this many candles either side of it.
    "swing_strength": 3,
    # Swings this many ATRs apart or closer are one line, and a line needs this many swings: price
    # turning at a price once is a swing, turning there again makes it a line.
    "merge_atr": 0.5,
    "min_touches": 2,
    # A high counts only when it stands out, as a trader sees one: price rose at least this many ATRs to
    # reach it and fell at least as far from it, each within peak_candles candles (a low: the mirror).
    # Wobbles in a range are not highs. Resistance is the two most recent highs within merge_atr of each
    # other with no close above them in between; support the mirror. In ATRs, so one rule fits every
    # market: on gold's four-hour chart of 8 October 2026 it drew 4,223.5 and 4,107.2, where a trader drew
    # 4,229 and 4,114 by eye.
    "peak_atr": 2.0,
    # How long a line lasts once price has closed through it: about two weeks of four-hour candles, time
    # enough for the break to be retested. A line price has not closed through stays, however old.
    "lookback_candles": 60,
    "peak_candles": 12,
    # Your own lines, by OANDA's name for the market: always drawn and used.
    "your_levels": {},
    # The markets watched in the background (actions/line_watch.py), by the names in "markets": when a
    # finished fifteen-minute candle reaches support or resistance, JARVIS says so and opens the plan. []: none.
    "alert_markets": ["gold", "silver"],
    # The markets in the Signal Desk (actions/signal_desk.py), by the names in "markets": while JARVIS runs,
    # each is read after every fifteen-minute close and a setup confirming is said (actions/signal_watch.py),
    # and a briefing is kept after every four-hour close. []: none, and no watching.
    "signal_markets": ["gold", "silver", "platinum", "copper", "crude oil", "brent crude", "natural gas"],
    # A line is said again only once price has been this many four-hour ATRs away from it.
    "alert_clear_atr": 1.0,
    # The stop: beyond the retest's wick by this many ATRs.
    "stop_atr": 1.0,
    # The target: this many ATRs short of the next line (on gold, about $3).
    "target_buffer_atr": 0.2,
    # Look left for targets and blockers: every level price turned at twice or more (chart_lines.zones), a
    # high or low that stands out by this many ATRs -- shelves and stalls too, not only the big swings the
    # lines need (peak_atr). Gold, 10 December 2026: the buy at 3,697 aimed at 4,131, past the 9 December
    # lows (3,718, 3,737) and the 3,778-3,801 ceiling a trader sees at once.
    "zone_peak_atr": 1.0,
    # How the target is set. "reward": [fallback_reward] times the risk, always, with every line and look-left
    # level on the way named as a warning -- price stalled there before, so watch it there (Umer's choice, 10
    # December 2026). "level": short of the first line or level in the way, as a trader takes profit there.
    "target_mode": "reward",
    # A retest that is this many returns to the line since its break, or more, is warned of: a level hit again
    # and again with no break of structure the other way tends to give way (Umer's third-touch rule).
    "warn_visit": 3,
    # Under this reward : risk, the plan says skip.
    "min_reward": 2.0,
    # With no line in the way, the target is this many times the risk.
    "fallback_reward": 3.0,
    # A break older than this many candles, never retested, has run away.
    "retest_candles": 6,
    # Within this many ATRs of the line counts as reaching it.
    "touch_atr": 0.3,
    # A line changes its job -- support to resistance, or back -- only when a candle closes more than this
    # many of the line chart's ATRs past it; a wick through, or a close nearer, is a test, not a break. On
    # gold's four-hour chart (ATR about 50) 0.06 is 3 points, the break buffer gold is traded by.
    "break_buffer_atr": 0.06,
    # RSI above this is overbought, below rsi_low oversold.
    "rsi_high": 70,
    "rsi_low": 30,
}

_INSTRUMENT = re.compile(r"^[A-Z0-9]+_[A-Z0-9]+$")

GRANULARITY_SECONDS = {"M15": 900, "M30": 1800, "H1": 3600, "H2": 7200, "H4": 14400, "H8": 28800, "D": 86400}
GRANULARITY_WORDS = {"M15": "15-minute", "M30": "30-minute", "H1": "1-hour", "H2": "2-hour", "H4": "4-hour",
                     "H8": "8-hour", "D": "daily"}

# RSI's middle: above it momentum is with buyers, below it with sellers.
RSI_MIDDLE = 50

# RSI and ATR are written to four places, as OANDA's own chart writes its indicators, so either can be
# checked against it to the last digit; prices keep the market's own decimals.
INDICATOR_PLACES = 4


def indicator(value):
    """RSI or ATR as OANDA's chart writes it: '52.5779'. A dash when there is none."""
    return "-" if value is None else f"{value:,.{INDICATOR_PLACES}f}"


class PlanError(Exception):
    """The chart could not be read."""


# ---- settings ------------------------------------------------------------------------------

def _path(name):
    base = files.root()
    return os.path.join(base, name) if base else None


def settings():
    """The settings, defaults filled in; written out the first time. Nonsense is replaced by the default."""
    path = _path(SETTINGS_NAME)
    saved = {}

    if path and os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as handle:
                saved = json.load(handle)
        except (OSError, ValueError) as error:
            print(f"[JARVIS] trade plan: {SETTINGS_NAME} could not be read ({error}); using the defaults")
            saved = {}

    chosen = dict(DEFAULTS)

    for name, default in DEFAULTS.items():
        value = saved.get(name, default)

        if name == "granularity":
            chosen[name] = value if value in GRANULARITY_SECONDS else default
        elif name == "entry_granularity":
            chosen[name] = value if value is None or value in GRANULARITY_SECONDS else default
        elif name == "markets":
            given = value if isinstance(value, dict) else {}
            chosen[name] = {" ".join(str(spoken).casefold().split()): instrument
                            for spoken, instrument in given.items()
                            if isinstance(instrument, str) and _INSTRUMENT.match(instrument) and str(spoken).strip()}
            chosen[name] = chosen[name] or dict(default)
        elif name == "target_mode":
            chosen[name] = value if value in ("reward", "level") else default
        elif name in ("utc_candles", "mid_prices"):
            chosen[name] = value if isinstance(value, bool) else default
        elif name in ("alert_markets", "signal_markets"):
            given = value if isinstance(value, list) else default
            chosen[name] = [" ".join(str(spoken).casefold().split()) for spoken in given
                            if " ".join(str(spoken).casefold().split()) in chosen["markets"]]
        elif name == "your_levels":
            given = value if isinstance(value, dict) else {}
            chosen[name] = {instrument: [float(level) for level in levels
                                         if isinstance(level, (int, float)) and not isinstance(level, bool)
                                         and level > 0]
                            for instrument, levels in given.items()
                            if isinstance(instrument, str) and isinstance(levels, list)}
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            chosen[name] = default
        else:
            chosen[name] = type(default)(value)

    chosen["shown_candles"] = min(chosen["shown_candles"], chosen["candles"])
    chosen["entry_shown_candles"] = min(chosen["entry_shown_candles"], chosen["entry_candles"])
    chosen["rsi_low"], chosen["rsi_high"] = sorted((chosen["rsi_low"], chosen["rsi_high"]))

    if path and not os.path.exists(path):
        temporary = f"{path}.part"

        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(chosen, handle, indent=1)

        os.replace(temporary, path)

    return chosen


# ---- the lines -------------------------------------------------------------------------------

def levels(candles, atr, chosen, yours=()):
    """The lines, lowest first, as actions/chart_lines.py finds them with these settings."""
    found = chart_lines.levels(candles, chosen["merge_atr"] * atr, chosen["swing_strength"], chosen["min_touches"],
                               yours, chosen["peak_atr"] * atr, chosen["peak_candles"], chosen["lookback_candles"])

    # Where price turned, by time rather than by place in this list, so any chart can mark them.
    return [dict(line, swings=[[_ms(candles[index][0]), price] for index, price in line["swings"]])
            for line in found]


def look_left(candles, atr, chosen, lines=(), timeframe=""):
    """Every level price turned at twice or more on [candles] (chart_lines.zones, highs standing out by
    [zone_peak_atr] ATRs), lowest first, less those within [merge_atr] of one of [lines] -- already drawn.
    Each {"price", "kind", "touches", "zone": True, "from": [timeframe], "atr": [atr], "swings": [[ms, price]]}:
    "atr" the ATR of the chart it was found on, so it is measured by its own chart wherever it is used."""
    merge = chosen["merge_atr"] * atr
    found = chart_lines.zones(candles, merge, chosen["swing_strength"], chosen["min_touches"], (),
                              chosen["zone_peak_atr"] * atr, chosen["peak_candles"])
    return [{"price": zone["price"], "kind": zone["kind"], "touches": zone["touches"], "yours": False,
             "zone": True, "from": timeframe, "atr": atr,
             "swings": [[_ms(candles[index][0]), price] for index, price in zone["swings"]]}
            for zone in found if all(abs(zone["price"] - line["price"]) > merge for line in lines)]


# ---- a plan for one side ----------------------------------------------------------------------

def _beyond(value, line, side):
    """Whether [value] is past [line] on the side a trade of [side] wants: above for a buy."""
    return value > line if side == "buy" else value < line


def _formed(candles, line):
    """The index of the candle at [line]'s last swing -- the moment it became a line -- or -1 when it formed
    before these candles (a four-hour line on the fifteen-minute page) or has no swings (your own lines). Read
    from the swings' own times, so it holds for every market and every page."""
    times = [when for when, _price in line.get("swings") or []]

    if not times:
        return -1

    made = max(times)
    return max((index for index, candle in enumerate(candles) if _ms(candle[0]) <= made), default=-1)


def _break_of(candles, line, side, window, settle=0.0, formed=-1):
    """The index of a close through [line] by more than [settle], in the last [window] candles, that has held
    since -- no close back through it by more than [settle] -- or None. The break buffer, as chart_lines.role()
    reads a break: a close a point past the line is a test of it, not a break, and does not restart the break's
    clock either (silver's 60.072 close, 0.046 under its broken 60.118 floor, 8 October 2026)."""
    broke = _settled_break_of(candles, line, side, settle, formed)
    return broke if broke is not None and broke >= max(1, len(candles) - window) else None


def _settled_break_of(candles, line, side, settle, formed=-1):
    """The index of the close that last broke [line] the [side] way by more than [settle] -- the first close
    past it after the last one settled on the other side -- or None if these candles do not show it, or show it
    only at or before candle [formed] (_formed()), when the line did not yet exist. Silver's 42.338 floor, made
    of the lows of 2 and 11 December 2026, was taken as broken upward on 26 November, when price merely rose
    through where it would later be -- and a bounce off it was called a retest (14 December 2026)."""
    sign = 1 if side == "buy" else -1
    closes = [candle[4] for candle in candles]
    other = next((index for index in range(len(closes) - 1, -1, -1) if sign * (closes[index] - line) < -settle), None)

    if other is None:
        return None

    broke = next((index for index in range(other + 1, len(closes)) if sign * (closes[index] - line) > settle), None)
    return broke if broke is not None and broke > formed else None


def _reaches(candle, line, side, touch):
    """Whether [candle] came to within [touch] of [line]: its range reaches the line. Lying wholly on the far
    side is not reaching it -- fifteen-minute candles all under gold's 3,697 support on 10 December 2026 were
    taken for a visit to it, a retest that confirmed and passed, and the plan sent the buy to 4,141."""
    return candle[3] <= line + touch and candle[2] >= line - touch


def _return_to(candles, line, side, price, touch, settle, formed=-1):
    """Price back at an old broken line that still does the job a [side] trade wants -- support for a buy,
    resistance for a sell -- as a retest, however long ago the break: {"from", "broke", "visit"}, or None.

    "from": the first finished candle of this visit (the unbroken run of candles reaching the line up to the
    last one), or None when only the price now is back at it. Only this visit counts: an earlier dip that
    touched the line and left is history, so the plan does not call this return "passed" because of it (gold,
    4 December 2026). "broke": the break's index if these candles show it. "visit": which return to the line
    this is since the break (None when the break is off these candles). [formed]: see _settled_break_of()."""
    start = None

    for index in range(len(candles) - 1, -1, -1):
        if not _reaches(candles[index], line, side, touch):
            break

        start = index

    # At the line now, or the last finished candle was: the confirmation candle closes clear of the line, and
    # the visit is not over until a candle stays away from it.
    if start is None and abs(price - line) > touch:
        return None

    broke = _settled_break_of(candles, line, side, settle, formed)
    visit = None

    # The break candle's own wick is not a return to the line.
    if start is not None and broke is not None and start <= broke:
        start = broke + 1 if broke + 1 < len(candles) else None

    if broke is not None:
        runs, inside = 0, False

        for index in range(broke + 1, len(candles)):
            reached = _reaches(candles[index], line, side, touch)
            runs += reached and not inside
            inside = reached

        visit = runs if start is not None else runs + 1

    return {"from": start, "broke": broke, "visit": visit}


def _retest_of(candles, line, side, broke, touch):
    """The first candle after the break to come back to [line], or None."""
    for index in range(broke + 1, len(candles)):
        reach = candles[index][3] if side == "buy" else candles[index][2]

        if (reach <= line + touch) if side == "buy" else (reach >= line - touch):
            return index

    return None


def _confirmation_of(candles, line, side, retest):
    """The first candle from the retest on to close back beyond [line] in the trade's direction, or None."""
    for index in range(retest, len(candles)):
        _start, opened, _high, _low, closed = candles[index][:5]

        if _beyond(closed, line, side) and (closed > opened if side == "buy" else closed < opened):
            return index

    return None


def side_plan(side, line, candles, atr, rsis, lines, chosen, broke=None, decimals=2, line_atr=None, returned=None,
              zones=(), again=False):
    """The plan for one side at [line]: where it stands, its steps, and its figures with their working.

    Prices are written to [decimals] places, the market's own. [atr] is these candles' own, for the
    retest's reach and the stop; [line_atr], the ATR of the chart the lines came from (these candles',
    unless given), for how far short of a line the target sits and how far apart lines are.
    [returned]: price back now at an old broken line (_return_to()) -- the break is done, and this visit is
    the retest, judged from its own first candle. [zones]: look-left levels (look_left()), targets and
    blockers alongside the lines. [again]: a setup at [line] has passed and the line still does this side's
    job: broken, waiting for price to come back to it once more.
    """
    d = decimals
    line_atr = line_atr or atr
    touch = chosen["touch_atr"] * atr
    buffer = chosen["target_buffer_atr"] * line_atr
    word = "above" if side == "buy" else "below"
    last = len(candles) - 1
    price = line["price"]

    if again:
        retest = None
    elif returned is not None:
        broke = returned["broke"]
        start = returned["from"]
        retest = _retest_of(candles, price, side, start - 1, touch) if start is not None else None
    else:
        retest = _retest_of(candles, price, side, broke, touch) if broke is not None else None

    confirmed = _confirmation_of(candles, price, side, retest) if retest is not None else None

    if confirmed is not None:
        stage = "ready" if confirmed == last else "passed"
    elif retest is not None or returned is not None:
        # Back at the old line, on the candle still forming if no finished one has reached it yet.
        stage = "confirm"
    elif broke is not None or again:
        stage = "retest"
    else:
        stage = "break"

    steps = [
        {"name": "Break", "done": broke is not None or returned is not None or again,
         "text": f"a {GRANULARITY_WORDS[chosen['granularity']]} candle closes {word} {price:,.{d}f}"},
        {"name": "Retest", "done": retest is not None or returned is not None,
         "text": f"price comes back to {price:,.{d}f} (within {touch:,.{d}f})"},
        {"name": "Confirmation", "done": confirmed is not None,
         "text": f"a candle closes back {word} {price:,.{d}f}, {'green' if side == 'buy' else 'red'}, with RSI"
                 + (f" between {RSI_MIDDLE} and {chosen['rsi_high']}" if side == "buy"
                    else f" between {chosen['rsi_low']} and {RSI_MIDDLE}")},
    ]

    # The figures: from the candles once they exist, from the line until then.
    sign = 1 if side == "buy" else -1
    entry = candles[confirmed][4] if confirmed is not None else price
    entry_working = (f"the confirmation candle's close, {entry:,.{d}f}" if confirmed is not None
                     else f"at the line, {price:,.{d}f}, once confirmed")

    if retest is not None:
        tested = candles[retest:(confirmed if confirmed is not None else retest) + 1]
        wick = min(candle[3] for candle in tested) if side == "buy" else max(candle[2] for candle in tested)
        stop = wick - sign * chosen["stop_atr"] * atr
        stop_working = (f"the retest's wick {wick:,.{d}f} {'-' if side == 'buy' else '+'} {chosen['stop_atr']:g} ATR"
                        f" ({chosen['stop_atr'] * atr:,.{d}f}) = {stop:,.{d}f}")
    else:
        stop = price - sign * chosen["stop_atr"] * atr
        stop_working = (f"the line {price:,.{d}f} {'-' if side == 'buy' else '+'} {chosen['stop_atr']:g} ATR"
                        f" ({chosen['stop_atr'] * atr:,.{d}f}) = {stop:,.{d}f}; beyond the retest's wick once it shows")

    risk = abs(entry - stop)
    # The first line in the trade's way: any line past the entry (other than the one traded), however
    # close -- one right under a sell's entry leaves it no room at all, and the plan must say so rather
    # than aim through it at a line further on.
    # Look left too: a level price turned at twice or more stops a trade short as surely as a line does.
    # Each measured by its own chart's ATR: a fifteen-minute shelf 19 points over gold's 3,697 is a shelf in
    # its own right, though within half a four-hour ATR of the line (10 December 2026).
    ahead = [other for other in list(lines) + list(zones) if _beyond(other["price"], entry, side)
             and abs(other["price"] - price) > chosen["merge_atr"] * (other.get("atr") or line_atr)]
    following = min(ahead, key=lambda other: abs(other["price"] - entry)) if ahead else None
    kind = "resistance" if side == "buy" else "support"
    # Where a look-left level came from, so the working shows why the target sits there.
    why = (f" (price turned there {following['touches']} times"
           + (f" on the {following['from']} chart" if following.get("from") else "") + ")"
           if following and following.get("zone") else "")

    # Every line and level between the entry and a [fallback_reward] target: where price stalled before.
    reach = entry + sign * chosen["fallback_reward"] * risk
    stalls = sorted((other for other in ahead if not _beyond(other["price"], reach, side)),
                    key=lambda other: abs(other["price"] - entry))

    if chosen["target_mode"] == "reward":
        target = reach
        on_way = _stall_words(stalls, d)
        target_working = (f"{chosen['fallback_reward']:g} times the risk, {entry:,.{d}f}"
                          f" {'+' if side == 'buy' else '-'} {chosen['fallback_reward']:g} x {risk:,.{d}f}"
                          f" = {target:,.{d}f}" + (f"; on the way, price stalled at {on_way}: watch there"
                                                  if on_way else "; nothing on the way"))
    elif following and not _beyond(following["price"] - sign * buffer, entry, side):
        target = entry
        target_working = (f"no room: the next {kind}, {following['price']:,.{d}f}{why}, is within"
                          f" {chosen['target_buffer_atr']:g} ATR ({buffer:,.{d}f}) of the entry, {entry:,.{d}f}")
    elif following:
        target = following["price"] - sign * buffer
        target_working = (f"the next {kind} {following['price']:,.{d}f}{why}"
                          f" {'-' if side == 'buy' else '+'} {chosen['target_buffer_atr']:g} ATR ({buffer:,.{d}f})"
                          f" = {target:,.{d}f}")
    else:
        target = entry + sign * chosen["fallback_reward"] * risk
        target_working = (f"no line {word} in the last {len(candles)} candles: {chosen['fallback_reward']:g} times"
                          f" the risk, {entry:,.{d}f} {'+' if side == 'buy' else '-'} {chosen['fallback_reward']:g} x"
                          f" {risk:,.{d}f} = {target:,.{d}f}")

    reward = sign * (target - entry)
    ratio = reward / risk if risk > 0 else 0.0
    rsi_now = rsis[confirmed] if confirmed is not None else None
    rsi_ok = None

    if rsi_now is not None:
        rsi_ok = (RSI_MIDDLE < rsi_now < chosen["rsi_high"]) if side == "buy" else \
            (chosen["rsi_low"] < rsi_now < RSI_MIDDLE)

    return {
        "side": side, "line": price, "touches": line["touches"], "yours": line["yours"], "stage": stage,
        "broke_at": candles[broke][0] if broke is not None else None,
        # When the confirmation candle closed -- the moment the setup became live -- so a reader can see how
        # fresh it is. A setup is live from that close until the next one.
        "confirmed_at": (candles[confirmed][0] + timedelta(seconds=GRANULARITY_SECONDS[chosen["granularity"]])
                         if confirmed is not None else None),
        "steps": steps, "entry": round(entry, d), "entry_working": entry_working,
        "stop": round(stop, d), "stop_working": stop_working,
        "target": round(target, d), "target_working": target_working, "next_line": following["price"] if following else None,
        "risk": round(risk, d), "reward": round(reward, d), "decimals": d, "ratio": round(ratio, 2),
        "ratio_working": f"({abs(target - entry):,.{d}f}) / ({risk:,.{d}f}) = {ratio:.2f} : 1",
        "worth": round(ratio, 2) >= chosen["min_reward"], "rsi": rsi_now, "rsi_ok": rsi_ok,
        "no_room": bool(following) and reward <= 0, "kind_ahead": kind,
        # Lines and look-left levels between the entry and the target: warnings, price stalled there before.
        "stalls": [{"price": round(other["price"], d), "from": other.get("from"), "zone": bool(other.get("zone"))}
                   for other in stalls if not _beyond(other["price"], target, side)],
        "confirmed": confirmed, "passed": None,
        # Price back at an old broken line: this visit is the retest. "visit": which return since the break
        # (1 the first), None when the break is off these candles.
        # "worn": the [warn_visit]th return or later -- the third-touch rule says check structure first.
        "returned": ({"visit": returned["visit"],
                      "worn": bool(returned["visit"]) and returned["visit"] >= chosen["warn_visit"]}
                     if returned is not None else None),
    }


def _stall_words(stalls, d, most=3):
    """'3,717.17 (4-hour), 3,791.62 (4-hour)': the nearest [most] places price stalled on the way."""
    said = [f"{other['price']:,.{d}f}" + (f" ({other['from']})" if other.get("from") else "") for other in stalls[:most]]
    return ", ".join(said) + (f" and {len(stalls) - most} more" if len(stalls) > most else "")


def _serves(candles, line, side, settle):
    """Whether [line] does the job a [side] trade wants on these candles -- support for a buy, resistance for a
    sell: its job ("role"), or these candles' own closes now broken through it that way since it formed. On
    the fifteen-minute page a four-hour support that fifteen-minute closes have broken down is resistance to
    sell from there, as the four-hour page will call it once a four-hour candle closes so -- silver's 42.338,
    14 December 2026, where the fifteen-minute sell said "none" once its first retest had passed."""
    if line.get("role") == ("low" if side == "buy" else "high"):
        return True

    return _settled_break_of(candles, line["price"], side, settle, _formed(candles, line)) is not None


def _choose_line(side, price, named, candles, chosen, atr=0.0, settle=0.0):
    """(line, broke, returned, again): the line a [side] plan trades, of the [named] ones -- the support and
    resistance drawn: one broken recently and holding; else an old broken one price is back at now, doing
    the job this side wants (support for a buy), as a retest (_return_to()); else an old broken one doing that
    job with price away from it on the trade's side, waiting for price to come back to it ([again] True);
    else the nearest one still to break (above the price for a buy, below for a sell). Only the lines drawn
    and named, so the plan never waits on a line the chart does not show.

    Every page reads it the same, so they agree: gold's 3,697, broken down at 22:00 on 10 December 2026, had
    the four-hour page waiting for its retest while the fifteen-minute page, its own break gone past
    [retest_candles] fifteen-minute candles, said there was no sell plan at all.

    Gold, 10 December 2026: back at 3,697 for the first time since breaking it upward on 3 December, six
    four-hour candles had passed, so the break was too old to count and the plan said "Buy plan: none".
    """
    window = chosen["retest_candles"]
    behind = [line for line in named if not _beyond(line["price"], price, side) or line["price"] == price]
    behind.sort(key=lambda line: abs(line["price"] - price))

    for line in behind:
        broke = _break_of(candles, line["price"], side, window, settle, _formed(candles, line))

        if broke is not None:
            return line, broke, None, False

    job = "low" if side == "buy" else "high"
    touch = chosen["touch_atr"] * atr
    away = None

    for line in sorted(named, key=lambda line: abs(line["price"] - price)):
        if not _serves(candles, line, side, settle):
            continue

        # A broken line only -- a ceiling turned support (or a floor turned resistance), or one these candles
        # show broken. A support never broken is a bounce, not a retest, and is not traded.
        broken = (line.get("kind") not in (None, job)
                  or _settled_break_of(candles, line["price"], side, settle, _formed(candles, line)) is not None)
        returned = _return_to(candles, line["price"], side, price, touch, settle, _formed(candles, line))

        if returned is not None and broken:
            return line, None, returned, False

        if broken and away is None and _beyond(price, line["price"], side):
            away = line

    if away is not None:
        return away, None, None, True

    other = "sell" if side == "buy" else "buy"

    def to_break(line):
        """Whether [line] is still for this side to break, by its job and by these candles' closes."""
        if not line.get("role"):
            return _beyond(line["price"], price, side)

        formed = _formed(candles, line)

        # Doing the other job (resistance, for a buy): to break, unless these candles' closes already have.
        if line["role"] != job:
            return _settled_break_of(candles, line["price"], side, settle, formed) is None

        # Doing this side's job (support, for a buy): to break only when these candles' closes have broken it
        # the other way and price is beyond it -- a reclaim, as fifteen-minute closes under a four-hour support.
        return (not _beyond(price, line["price"], side)
                and _settled_break_of(candles, line["price"], other, settle, formed) is not None)

    # By its job and these candles' closes, not by which side of it the price is this minute: price poking under
    # a support no close has broken leaves the sell waiting for that close and the buy for the resistance above,
    # not a buy waiting to close back over a support never lost (silver's 42.338, 14 December 2026).
    ahead = [line for line in named if to_break(line)]
    return ((min(ahead, key=lambda line: abs(line["price"] - price)), None, None, False) if ahead
            else (None, None, None, False))


# ---- the whole plan ------------------------------------------------------------------------------

def rsi_zone(value, chosen):
    if value is None:
        return "not enough candles to read"

    if value >= chosen["rsi_high"]:
        return "overbought: buyers may be spent, so a buy now is late"

    if value <= chosen["rsi_low"]:
        return "oversold: sellers may be spent, so a sell now is late -- and not a buy on its own"

    if value >= RSI_MIDDLE:
        return "above 50: momentum is with buyers"

    return "below 50: momentum is with sellers"


def _ms(moment):
    return int(moment.timestamp() * 1000)


def _uk(moment, form="%d %b %H:%M"):
    return gold_strategy.uk_time(moment.astimezone(timezone.utc)).strftime(form)


def plan(candles, price, chosen, market, live=True, lines=None, line_atr=None, lines_from=None, named=None,
         zones=()):
    """The plan from [candles] (oldest first, finished ones only) and the price now.

    [market]: {"name", "instrument", "decimals"} -- what it is called, OANDA's name, and its decimal places.
    [lines], [line_atr] and [lines_from]: lines drawn on another chart, its ATR and its timeframe's words --
    the four-hour chart's lines, timed on fifteen-minute candles -- instead of lines from these candles.
    [named]: that chart's (support, resistance) prices, so this page trades the same two lines it does.
    [zones]: that chart's look-left levels, targets and blockers here beside this chart's own.
    """
    d = market["decimals"]
    if len(candles) < max(30, 2 * chosen["swing_strength"] + 2):
        raise PlanError("too few candles to read the chart")

    atrs = gold_strategy.average_true_range(candles)
    rsis = gold_strategy.rsi([candle[4] for candle in candles])
    atr = atrs[-1] or (sum(candle[2] - candle[3] for candle in candles[-14:]) / 14)
    if lines is None:
        lines = levels(candles, atr, chosen, chosen["your_levels"].get(market["instrument"], ()))
    else:
        # Their swings were on the other chart's candles: no index here.
        lines = [dict(line, last=-1) for line in lines]

    if named is None:
        resistance = chart_lines.latest(lines, "high")
        support = chart_lines.latest(lines, "low")
    else:
        # The other chart chose its support and resistance by when price last turned there; with those
        # indexes gone, choosing again here picked by list order, and the fifteen-minute page traded a broken
        # 92.996 while the four-hour one traded 95.138 (WTI, 15 October 2026). Take its choice as made.
        support, resistance = (next((line for line in lines if line.get("kind") == kind and line["price"] == at), None)
                               if at is not None else None
                               for kind, at in (("low", named[0]), ("high", named[1])))

    # Each line's job now, settled by the last close past it by more than the buffer (chart_lines.role).
    settle = chosen["break_buffer_atr"] * (line_atr or atr)
    closes = [candle[4] for candle in candles]

    # Lines from another chart keep the job that chart's closes gave them: the fifteen-minute page names
    # the four-hour lines as the four-hour page does, or the two pages disagreed -- gold's 3,697 support on
    # the four-hour page was resistance on the fifteen-minute one, from a 15-minute close (10 Dec 2026).
    def with_role(line):
        if not line:
            return None

        return dict(line, role=line.get("role") or chart_lines.role(line, price, closes, settle))

    lines = [with_role(line) for line in lines]
    support, resistance = with_role(support), with_role(resistance)
    named = [line for line in (support, resistance) if line]

    # Look left: this chart's own levels price turned at twice or more, with the longer chart's (given) --
    # targets and blockers, never lines to trade. On the fifteen-minute page, its own shelves too.
    timeframe_words = GRANULARITY_WORDS[chosen["granularity"]]
    left = [zone for zone in zones if all(abs(zone["price"] - line["price"])
                                          > chosen["merge_atr"] * (zone.get("atr") or line_atr or atr) for line in lines)]
    left += look_left(candles, atr, chosen, lines + left, timeframe_words)
    left.sort(key=lambda zone: zone["price"])

    plans = {}

    for side in ("buy", "sell"):
        line, broke, returned, again = _choose_line(side, price, named, candles, chosen, atr, settle)
        plans[side] = (side_plan(side, line, candles, atr, rsis, lines, chosen, broke, d, line_atr, returned, left,
                                 again) if line else None)

        # A setup that has been and gone is history: the plan is for the next line to break, with the
        # one that passed kept beside it.
        if plans[side] and plans[side]["stage"] == "passed":
            gone = plans[side]

            # The line still does this side's job (support for a buy): the next trade there is price coming
            # back to it -- the same plan the other page shows for it, never a far line (gold's fifteen-minute
            # page, 10 December 2026, said the sell had passed while the four-hour page waited for its retest).
            if _serves(candles, line, side, settle):
                back = _return_to(candles, line["price"], side, price, chosen["touch_atr"] * atr, settle,
                                  _formed(candles, line))

                if back is not None and back["from"] is not None and back["from"] <= gone["confirmed"]:
                    back = None

                plans[side] = side_plan(side, line, candles, atr, rsis, lines, chosen, None, d, line_atr, back,
                                        zones=left, again=back is None)
            else:
                # The line no longer does this side's job: the plan is chosen again from the other named lines by
                # the same rules -- their jobs and these candles' closes -- never the nearest line by place alone.
                others = [other for other in named if other["price"] != line["price"]]
                following, broke_next, back_next, again_next = _choose_line(side, price, others, candles, chosen,
                                                                            atr, settle)
                plans[side] = (side_plan(side, following, candles, atr, rsis, lines, chosen, broke_next, d, line_atr,
                                         back_next, left, again_next) if following else None)
            passed = {"line": gone["line"], "entry": gone["entry"], "stop": gone["stop"], "target": gone["target"],
                      "ratio": gone["ratio"], "worth": gone["worth"], "rsi": gone["rsi"], "rsi_ok": gone["rsi_ok"],
                      "when": _uk(candles[gone["confirmed"]][0] + timedelta(
                          seconds=GRANULARITY_SECONDS[chosen["granularity"]]))}

            if plans[side]:
                plans[side]["passed"] = passed
            else:
                plans[side + "_passed"] = passed

    verdict, headline = _verdict(plans, price, support, resistance, chosen, market, settle, lines_from)
    step = timedelta(seconds=GRANULARITY_SECONDS[chosen["granularity"]])
    next_close = candles[-1][0] + 2 * step
    shown = candles[-chosen["shown_candles"]:]
    first_shown = len(candles) - len(shown)

    return {
        "instrument": market["name"], "symbol": market["instrument"], "decimals": d,
        "granularity": chosen["granularity"], "timeframe": GRANULARITY_WORDS[chosen["granularity"]],
        "candle_seconds": GRANULARITY_SECONDS[chosen["granularity"]],
        "price": round(price, d), "live": live, "lines_from": lines_from,
        "line_atr": round(line_atr, max(d, INDICATOR_PLACES)) if line_atr else None,
        "read": _uk(candles[-1][0] + step), "next_close": _uk(next_close, "%H:%M"),
        "read_utc": (candles[-1][0] + step).astimezone(timezone.utc).strftime("%H:%M UTC"),
        "atr": round(atr, max(d, INDICATOR_PLACES)), "rsi": rsis[-1], "rsi_zone": rsi_zone(rsis[-1], chosen),
        "rsi_high": chosen["rsi_high"], "rsi_low": chosen["rsi_low"],
        "candles": [[_ms(start), opened, high, low, closed, _uk(start)]
                    for start, opened, high, low, closed in shown],
        # Every candle the lines were read from, not only those shown, for tools/trade_plan.py --save.
        "read_candles": [[_uk(start), opened, high, low, closed] for start, opened, high, low, closed in candles],
        "rsis": [round(value, 1) if value is not None else None for value in rsis[first_shown:]],
        "levels": [dict(line, last=max(-1, line["last"] - first_shown)) for line in lines],
        "support": support["price"] if support else None, "resistance": resistance["price"] if resistance else None,
        # Look left: every level price turned at twice or more, for targets and blockers ("look_left"), and the
        # nearest two each side of the price, drawn faint and labelled ("zones").
        "look_left": left,
        "zones": ([zone for zone in left if zone["price"] < price][-2:]
                  + [zone for zone in left if zone["price"] >= price][:2]),
        # Each one's job now, "low" (support) or "high" (resistance), settled by the last close past it: the
        # support above can be a broken one, now resistance, and the resistance below a broken ceiling, now
        # support -- what alerts and labels call them.
        "support_role": support["role"] if support else None,
        "resistance_role": resistance["role"] if resistance else None,
        "buy": plans["buy"], "sell": plans["sell"],
        "buy_passed": plans.get("buy_passed"), "sell_passed": plans.get("sell_passed"),
        "verdict": verdict, "headline": headline,
        "settings": {name: chosen[name] for name in ("swing_strength", "merge_atr", "min_touches", "peak_atr", "peak_candles", "stop_atr",
                                                     "target_buffer_atr", "min_reward", "retest_candles", "zone_peak_atr",
                                                     "touch_atr")},
    }


def _worn_words(side_plan_):
    """The third-touch warning for a retest that is the [warn_visit]th return to its line or later; "" if not."""
    returned = side_plan_.get("returned") or {}

    if not returned.get("worn"):
        return ""

    against = "down" if side_plan_["side"] == "buy" else "up"
    return (f" Warning: return {returned['visit']} to {side_plan_['line']:,.{side_plan_['decimals']}f} since its break --"
            f" a level hit again and again tends to give way: check for a break of structure {against} before"
            f" trusting it.")


def _waiting_for(side_plan_, timeframe=""):
    said = _stage_words(side_plan_, timeframe)

    if side_plan_["stage"] != "passed" and side_plan_.get("no_room"):
        said += f" -- though the next {side_plan_['kind_ahead']} leaves no room to a target, so not worth taking"
    elif side_plan_["stage"] != "passed" and not side_plan_["worth"]:
        said += f" -- though only {side_plan_['ratio']:.2f} : 1 to the next line, so not worth taking"
    elif side_plan_["stage"] != "passed" and side_plan_.get("stalls"):
        said += (f" -- target {side_plan_['target']:,.{side_plan_['decimals']}f}; on the way price stalled at"
                 f" {_stall_words(side_plan_['stalls'], side_plan_['decimals'])}: watch there")
    elif side_plan_["stage"] != "passed":
        # The target is said whether or not anything stands on the way, so every plan names where it aims.
        said += f" -- target {side_plan_['target']:,.{side_plan_['decimals']}f}; nothing on the way"

    gone = side_plan_.get("passed")

    if gone:
        d = side_plan_["decimals"]
        said += _gone_words(gone, side_plan_["side"], d)

    return said


def _gone_words(gone, side, d):
    """The setup that has passed, said beside the plan that followed it -- or beside no plan at all, so a
    setup live an hour ago does not vanish from the page without a word."""
    if not gone:
        return ""

    return (f" (the last {side} setup, at {gone['line']:,.{d}f}, confirmed at {gone['when']} UK and has passed:"
            f" entry was {gone['entry']:,.{d}f})")


def _stage_words(side_plan_, timeframe=""):
    """What the plan waits for, naming the candle it is judged on ("a 4-hour close above 4,223.472"), so the
    four-hour page and the fifteen-minute page cannot be mistaken for one another."""
    d = side_plan_["decimals"]
    line = f"{side_plan_['line']:,.{d}f}"
    candle = f"{timeframe} " if timeframe else ""

    if side_plan_["stage"] == "break":
        return f"a {candle}{'close above' if side_plan_['side'] == 'buy' else 'close below'} {line}"

    if side_plan_["stage"] == "retest":
        return f"price to come back to {line}, which it broke {'up' if side_plan_['side'] == 'buy' else 'down'} through"

    returned = side_plan_.get("returned")

    if side_plan_["stage"] == "confirm" and returned is not None:
        broke = side_plan_.get("broke_at")
        visit = returned.get("visit")
        which = {1: "first", 2: "second", 3: "third"}.get(visit, f"number {visit}") if visit else None
        of = f"the {_uk(broke, '%d %b').lstrip('0')} break" if broke else "its break"
        return (f"confirmation at {line} (retest of {of}{f', its {which} return' if which else ''}): a {candle}candle"
                f" to close back {'above' if side_plan_['side'] == 'buy' else 'below'} it")

    if side_plan_["stage"] == "confirm":
        return (f"a {candle}candle to close back {'above' if side_plan_['side'] == 'buy' else 'below'} {line}"
                " after its retest")

    return f"the next break: the last setup at {line} has passed"


def _where(name, price, named, timeframe, settle, d):
    """Where the price stands against the [named] lines, each called by its job now (chart_lines.role):
    a ceiling a close broke is support, and price poking under it with no close [settle] past it is a test
    of that support, not a break -- as gold under its 3,697 support on 10 December 2026."""
    if not named:
        return f"{name} is at {price:,.{d}f}; no two recent highs or lows line up, so there are no lines to trade."

    jobs = {line.get("role") for line in named}
    low = next((line for line in named if line.get("role") == "low" and line["price"] < price), None)
    high = next((line for line in named if line.get("role") == "high" and line["price"] > price), None)

    def called(line, job):
        was = "" if line.get("kind") in (None, line.get("role")) else (
            " (was resistance)" if job == "support" else " (was support)")
        return f"{job} {line['price']:,.{d}f}{was}"

    if low and high and len(named) == 2:
        return f"{name} is between {called(low, 'support')} and {called(high, 'resistance')}."

    said = []

    for line in sorted(named, key=lambda line: -line["price"]):
        job = "resistance" if line.get("role", line.get("kind")) == "high" else "support"
        above = price > line["price"]

        if job == "support" and not above:
            said.append(f"{name} is just under its {called(line, job)}, but no {timeframe} candle has closed more"
                        f" than {settle:,.{d}f} below it: support being tested, not broken")
        elif job == "resistance" and above:
            said.append(f"{name} is just over its {called(line, job)}, but no {timeframe} candle has closed more"
                        f" than {settle:,.{d}f} above it: resistance being tested, not broken")
        else:
            said.append(f"{called(line, job)} is {'below' if above else 'above'}")

    missing = ("; no resistance: no two recent highs line up" if "high" not in jobs else
               "; no support: no two recent lows line up" if "low" not in jobs else "")
    first, rest = said[0], said[1:]

    if not first.startswith(name):
        first = f"{name} is at {price:,.{d}f}: {first}"

    return "; ".join([first] + rest) + missing + "."


def _verdict(plans, price, support, resistance, chosen, market, settle=0.0, lines_from=None):
    d = market["decimals"]

    for side in ("buy", "sell"):
        found = plans[side]

        if not found or found["stage"] != "ready":
            continue

        if found["no_room"]:
            return "skip", (f"A {side} setup confirmed at {found['line']:,.{d}f}, but {found['kind_ahead']} at"
                            f" {found['next_line']:,.{d}f} sits right {'above' if side == 'buy' else 'under'} the"
                            f" entry: no room to a target, so the rules say skip it.")

        if not found["worth"]:
            return "skip", (f"A {side} setup confirmed at {found['line']:,.{d}f}, but only {found['ratio']:.2f} : 1 to"
                            f" the next line, under {chosen['min_reward']:g} : 1: the rules say skip it.")

        if not found["rsi_ok"]:
            return "skip", (f"A {side} setup confirmed at {found['line']:,.{d}f}, but RSI is {indicator(found['rsi'])}, outside"
                            f" the range the rules want: skip it.")

        return side, (f"{side.title()} setup confirmed at {found['line']:,.{d}f}: in near {found['entry']:,.{d}f}, stop"
                      f" {found['stop']:,.{d}f}, target {found['target']:,.{d}f}, {found['ratio']:.2f} : 1."
                      + (f" On the way price stalled at {_stall_words(found['stalls'], d)}: watch there."
                         if found.get("stalls") else "") + _worn_words(found))

    name = market["name"]
    timeframe = GRANULARITY_WORDS.get(chosen["granularity"], "")
    # A line's job is settled by closes on the chart it was drawn on: four-hour lines by four-hour closes.
    where = _where(name, price, [line for line in (support, resistance) if line], lines_from or timeframe, settle, d)

    waits = [f"{side.title()} plan: wait for {_waiting_for(plans[side], timeframe)}." + _worn_words(plans[side])
             if plans[side] else
             f"{side.title()} plan: none -- no line {'above' if side == 'buy' else 'below'} the price to break"
             + _gone_words(plans.get(side + "_passed"), side, d) + "."
             for side in ("buy", "sell") if plans[side] or plans.get(side + "_passed") or support or resistance]
    return "wait", " ".join([f"Nothing to do yet: {where}"] + waits)


# ---- reading and showing --------------------------------------------------------------------------

_listener = None
_hide_listener = None


def set_listeners(on_plan=None, on_hide=None):
    """Who is shown the plan (a dict), and who puts it away."""
    global _listener, _hide_listener

    if on_plan is not None:
        _listener = on_plan

    if on_hide is not None:
        _hide_listener = on_hide


def _said(command):
    return " ".join(re.findall(r"[a-z0-9]+", (command or "").casefold()))


def _names_pattern(chosen):
    """Every market's name, longest first, as one pattern."""
    names = sorted(chosen["markets"], key=len, reverse=True)
    return "(?:" + "|".join(r"\s+".join(map(re.escape, name.split())) for name in names) + ")"


def which(command, chosen=None):
    """The market named in [command]: (what was said, OANDA's name), or None. The longest name wins."""
    chosen = chosen or settings()
    found = re.search(rf"\b{_names_pattern(chosen)}\b", _said(command))

    if not found:
        return None

    spoken = " ".join(found.group(0).split())
    return spoken, chosen["markets"][spoken]


def known(chosen=None):
    """One name for each market that can be read, in the settings' order."""
    chosen = chosen or settings()
    names, seen = [], set()

    for spoken, instrument in chosen["markets"].items():
        if instrument not in seen:
            seen.add(instrument)
            names.append(spoken)

    return names


def read(command, client=None):
    """The plan now for the market named in [command], read from OANDA."""
    chosen = settings()
    named = which(command, chosen)

    if not named:
        raise PlanError("no market I know was named")

    spoken, instrument = named

    if client is None:
        if not oanda.configured():
            raise PlanError("OANDA isn't set up, so no chart can be read")

        client = oanda.Client()

    try:
        details = client.instrument(instrument)
        candles, _asks = client.candles(instrument, chosen["granularity"], chosen["candles"],
                                        align_utc=chosen["utc_candles"], mid=chosen["mid_prices"])
    except oanda.OandaError as error:
        raise PlanError(str(error)) from None

    if not candles:
        raise PlanError("OANDA sent no candles")

    try:
        bid, ask, when = client.price(instrument)
        price, live = (bid + ask) / 2, True
    except oanda.OandaError:
        price, live, when = candles[-1][4], False, None

    market = {"name": details.get("display_name") or spoken.title(), "instrument": instrument,
              "decimals": int(details.get("price_decimals", 2)), "spoken": spoken}
    found = plan(candles, price, chosen, market, live)
    # When OANDA quoted that price: a reading, not a live ticker -- a chart ticking on beside it moves on.
    found["price_at"] = _uk(when, "%H:%M:%S") if live and when else None
    found["forming"] = _forming(client, instrument, chosen["granularity"], chosen["utc_candles"],
                                chosen["mid_prices"])
    found["entry"], found["entry_error"] = None, None
    found["entry_timeframe"] = GRANULARITY_WORDS.get(chosen["entry_granularity"])

    if chosen["entry_granularity"]:
        try:
            found["entry"] = entry_plan(client, found, chosen, market, price, live)
        except (oanda.OandaError, PlanError) as error:
            found["entry_error"] = str(error)

    return found


def entry_chosen(chosen):
    """The settings for the second page: the entry candles in place of the chart's own."""
    return dict(chosen, granularity=chosen["entry_granularity"], candles=chosen["entry_candles"],
                shown_candles=chosen["entry_shown_candles"], retest_candles=chosen["entry_retest_candles"])


def entry_plan(client, found, chosen, market, price, live):
    """The same plan on the entry candles (fifteen-minute, unless set otherwise), against [found]'s lines.

    The longer chart draws the lines; the shorter one says when price breaks, retests and confirms --
    sooner, with a stop sized by its own, smaller ATR, at the cost of more false starts.
    """
    shorter = entry_chosen(chosen)
    candles, _asks = client.candles(market["instrument"], shorter["granularity"], shorter["candles"],
                                    align_utc=chosen["utc_candles"], mid=chosen["mid_prices"])

    if not candles:
        raise PlanError(f"OANDA sent no {GRANULARITY_WORDS[shorter['granularity']]} candles")

    shown = plan(candles, price, shorter, market, live, lines=found["levels"], line_atr=found["atr"],
                 lines_from=found["timeframe"], named=(found["support"], found["resistance"]),
                 zones=found.get("look_left", ()))
    shown["price_at"] = found.get("price_at")
    shown["forming"] = _forming(client, market["instrument"], shorter["granularity"], chosen["utc_candles"],
                                chosen["mid_prices"])
    return shown


def _forming(client, instrument, granularity, align_utc, mid):
    """The candle still forming, drawn after the finished ones so the chart reaches now; never judged on.

    None when OANDA has none open (the market shut) or cannot say.
    """
    try:
        candle = client.forming(instrument, granularity, align_utc=align_utc, mid=mid)
    except oanda.OandaError:
        return None

    if not candle:
        return None

    start, opened, high, low, closed = candle
    return [_ms(start), opened, high, low, closed, _uk(start)]


def show(command, client=None):
    """Open the plan for the market asked about and say it briefly. Returns the sentence."""
    chosen = settings()
    named = which(command, chosen)

    if not named:
        return (f"Which market, sir? I can read {', '.join(known(chosen))}; more can be added in"
                f" {SETTINGS_NAME}.")

    try:
        found = read(command, client)
    except PlanError as error:
        return f"I couldn't read the {named[0]} chart, sir: {error}."

    global _last
    _last = (command, client)

    if _listener:
        _listener(found)

    return describe(found)


_last = None


def present(found, command):
    """Show a plan already read -- one the line watch found at a line -- and keep it current like any other."""
    global _last
    _last = (command, None)

    if _listener:
        _listener(found)


def refresh():
    """Read the plan last shown again and show it, saying nothing: the panel keeps itself current while open.

    Returns True when a fresh plan was shown.
    """
    if not _last or not _listener:
        return False

    try:
        found = read(*_last)
    except PlanError as error:
        print(f"[JARVIS] trade plan: refresh failed ({error})")
        return False

    found["refreshed"] = True
    _listener(found)
    return True


def hide():
    if _hide_listener:
        _hide_listener()
        return True

    return False


def describe(found):
    """A few sentences for the voice; the panel carries the chart and the figures."""
    places = 0 if found["price"] >= 1000 else found["decimals"]
    price = f"{found['price']:,.{places}f}" + ("" if found["live"] else ", the market closed")
    rsi = f" RSI is {indicator(found['rsi'])}, {found['rsi_zone'].split(':')[0]}." if found["rsi"] is not None else ""
    shorter = found.get("entry")
    timed = ""

    if shorter:
        if shorter["verdict"] in ("buy", "sell", "skip"):
            timed = f" On the {shorter['timeframe']} chart: {shorter['headline']}"
        else:
            timed = f" On the {shorter['timeframe']} chart, nothing to do yet either."

    return (f"{found['instrument']} is {price} on the {found['timeframe']} chart. {found['headline']}{rsi}{timed}"
            f" The plan is on the panel, sir.")


# ---- what is asked --------------------------------------------------------------------------------

# A question about trading a market, not any sentence with "buy" in it: "remind me to buy gold
# earrings" is not one.
_DECIDING = re.compile(
    r"\b(?:should|shall|do|would|could|can|must)\s+(?:i|we)\b.*\b(?:buy|sell|long|short|enter|trade)\b"
    r"|\bis\s+(?:it|now)\s+(?:a\s+good\s+time|time)\s+to\s+(?:buy|sell|go\s+long|go\s+short|trade)\b"
    r"|\bbuy\s+or\s+sell\b|\bsell\s+or\s+buy\b|\blong\s+or\s+short\b"
    r"|\b(?:trade\s+)?(?:plan|setup|set\s+up)\s+(?:for|on)\b")
_NOT_THIS = re.compile(r"\b(?:trader|trades|traded|record|journal|bot|alert|alerts)\b")


def wanted(command):
    """ "Shall I buy or sell gold", "silver plan", "should I go long on oil" -- not a trader or its record."""
    text = _said(command)
    chosen = settings()

    if not which(text, chosen) or _NOT_THIS.search(text) or dismissed(text):
        return False

    named_plan = re.search(rf"\b{_names_pattern(chosen)}\s+(?:trade\s+)?(?:plan|setup|set\s+up)\b", text)
    return bool(_DECIDING.search(text) or named_plan)


def dismissed(command):
    text = _said(command)
    names = _names_pattern(settings())
    return bool(re.search(rf"\b(?:close|hide|dismiss|shut|put away)\b.*\b(?:{names}|trade)\s+"
                          rf"(?:plan|chart|panel|setup)\b", text))
