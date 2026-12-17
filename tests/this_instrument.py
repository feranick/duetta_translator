"""What the template's tests need to know about this instrument: studies of its own kinds, and how its simulator is set.

labt's `copier update` never overwrites this file (copier.yml: _skip_if_exists), so the template's tests (test_guards,
test_requests, test_session, test_facility, test_bridge) take their kinds from here and come through each update with
no conflict (instront 2026-12-12: its own kinds written into test_guards.py conflicted at every update). Change it when
the kinds or the simulator change. Set a name to None where the instrument has nothing like it: the tests that need it
skip, naming it.
"""
from lab_translator import store

from duetta_translator import config


def lasting(seconds: float) -> dict:
    """A study that takes about `seconds`, needs no go-ahead, sets nothing, and ends within a second of a STOP."""
    return {"kind": "wait", "seconds": seconds}


QUICK = lasting(0.1)                    # ends at once; its kind is among studies.DEFAULT_KINDS

# A study that needs the go-ahead (a blank: the person puts the cuvette in), a part of its question, and what it sets
# that the runner puts back: none (a measurement moves the monochromator and wheels; EzSpec leaves them so too).
GO_AHEAD = {"kind": "blank", "start_nm": 300, "end_nm": 310, "label": "water"}
GO_AHEAD_ASKS = "the blank (water)"
SETS = None

# Studies of its kinds refused, each with a part of what the refusal says (an unknown kind is tested anyway).
INVALID = [({"kind": "wait", "seconds": 0}, "seconds"),
           ({"kind": "reading", "nm": 500}, "unknown keys nm"),
           ({"kind": "wait", "seconds": 1, "speed": 2}, "unknown keys speed")]

# Every number a chat can send, as (a study, its field): NaN and Infinity must be refused in each.
NUMBERS = [(QUICK, "seconds")]

# A limit set both by the profile (limits.<name>) and by the facility admin (a user's limits): a study within it, one
# beyond it (but within the profile's default), and a part of the refusal.
LIMIT = {"name": "study_minutes_max", "value": 1, "within": {"kind": "wait", "seconds": 30},
         "beyond": {"kind": "wait", "seconds": 90}, "says": "(1 min)"}

# The simulator (instrument.Simulated): a value status() and snapshot() report, as sim() sets it (ICL's words).
READING = ("lid", "Open")
# sim() settings under which a STOP changes something the runner never set (ftirt: OMNIC's stop left its Collect
# window open), and the left_changed the request then reports.
STOP_LEAVES = ({"sim_stop_leaves": {"ex_shutter": "Open"}, "ex_shutter": "Closed"},
               {"ex_shutter": ["Closed", "Open"]})
HEAVY = ("numpy", "scipy")              # modules duettat-mcp must start without (with duetta_translator.instrument)


def sim(**state) -> None:
    """Set the simulator: READING's key, STOP_LEAVES' settings, `dialogs` (below)."""
    p = config.out_dir() / "sim_instrument.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    store.write_json(p, {**(store.read_json(p) or {}), **state})


def dialogs(*titles: str) -> None:
    """The software's open modal dialogs, by their titles; none: closed."""
    sim(dialogs=list(titles))

# A study whose result names its plot page(s), run without a go-ahead by the template's test: duettat's plots come from
# its measuring kinds only, which need one (tests/test_measure.py tests their pages with the go-ahead answered).
PLOT = None
