"""Checks (python3 tests/test_fingerprint_undo.py) for fingerprint duplicate grouping by AcoustID recording ID,
lookup-failure caching, and the crash-safe undo journal. No network."""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MLO_UNDO_DIR"] = tempfile.mkdtemp(prefix="mlo-undo-test-")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pathlib import Path
from organizer import metadata_lookup as ml, planner, settings, undo_log
from organizer.metadata_lookup import LookupStatus as S, LookupResult, MatchCandidate
from organizer.models import PlanItem, TrackInfo

fails = 0
def check(name, ok, extra=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + (("  " + str(extra)) if (extra and not ok) else "")); fails += (not ok)

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    names = ["a.mp3", "b.mp3", "c.mp3", "bad.mp3"]
    for n in names: (root / n).write_bytes(n.encode())
    def items(): return [PlanItem(track=TrackInfo(path=root / n, ext=".mp3"), dest_path=root / "x" / n) for n in names]
    # a and b: different tag text, same recording ID; c: same text as a but different recording; bad: failed lookup
    table = {
        "a.mp3": LookupResult([MatchCandidate(95, "Artist", "Song", None, "fingerprint", "rec-1")], S.OK),
        "b.mp3": LookupResult([MatchCandidate(95, "Other Name", "Song (Remaster)", None, "fingerprint", "rec-1")], S.OK),
        "c.mp3": LookupResult([MatchCandidate(95, "Artist", "Song", None, "fingerprint", "rec-2")], S.OK),
        "bad.mp3": LookupResult([], S.NETWORK_ERROR, "down"),
    }
    ml.fingerprint_lookup = lambda path, key, timeout=30.0, limit=5: table[path.name]
    settings.get_acoustid_api_key = lambda: "key"
    ml.fpcalc_path = lambda: __file__
    cache = {}
    its = items()
    planner._group_by_fingerprint(its, 0, fp_cache=cache)
    groups = {i.track.path.name: i.group_id for i in its}
    check("same recording ID groups despite different tag text", groups["a.mp3"] and groups["a.mp3"] == groups["b.mp3"], groups)
    check("same tag text but different recording ID does not group", groups["c.mp3"] is None, groups)
    check("failed lookup is not cached", not any(k[0].endswith("bad.mp3") for k in cache if k), cache)
    check("successful lookups are cached", sum(1 for k in cache if k) == 3)
    table["bad.mp3"] = LookupResult([], S.NO_MATCH)
    planner._group_by_fingerprint(items(), 0, fp_cache=cache)
    check("NO_MATCH is cached as None", any(k[0].endswith("bad.mp3") and v is None for k, v in cache.items() if k))

# undo journal: a run that "crashes" (no finish()) still has every move
with tempfile.TemporaryDirectory() as d:
    log = undo_log.UndoLog(Path(d), undo_dir=Path(d) / "undo")
    for i in range(3): log.record_move(Path(d) / f"s{i}", Path(d) / f"d{i}")
    loaded = undo_log.load_log(log.path)
    check("crash mid-run: all moves recoverable (fewer than the old flush interval)", len(loaded["moves"]) == 3, loaded)
    log.finish([])
    check("finish removes the journal", not log.journal_path.exists())
    check("finished log holds every move", len(undo_log.load_log(log.path)["moves"]) == 3)

print("FAILED" if fails else "ALL PASSED"); sys.exit(1 if fails else 0)
