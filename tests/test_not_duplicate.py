"""Headless checks for the duplicate review window's "Not a Duplicate" button.  Run: python3 tests/test_not_duplicate.py"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pathlib import Path
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QStyle, QStyleOptionViewItem
from organizer import planner, settings
from organizer.models import MetadataSource, Status, TrackInfo
from organizer.ui import duplicate_review_dialog as d

app = QApplication.instance() or QApplication([])
class Memory:                                   # stands in for the saved preferences: never touches the real ones
    data = {}
    def value(self, k, default=None): return self.data.get(k, default)
    def setValue(self, k, v): self.data[k] = v
settings._settings = lambda: Memory()
popups = []
QMessageBox.information = staticmethod(lambda p, title, *a: popups.append(title))
fails = 0
def t(name, got, want):
    global fails
    ok = got == want; fails += (not ok)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n   got  {got!r}\n   want {want!r}"))

def track(name, title):
    return TrackInfo(path=Path(f"/m/{name}.mp3"), ext=".mp3", artist="X", album_artist="X", album="A", title=title, metadata_source=MetadataSource.TAG)
TRACKS = [track("a1", "Alpha"), track("a2", "Alpha"), track("b1", "Beta"), track("b2", "Beta"), track("c1", "Gamma"), track("c2", "Gamma"), track("c3", "Gamma")]
def plan():
    return planner.build_plan(TRACKS, Path("/m"), Path("/out"), fingerprint=False, not_dupes=settings.get_not_duplicate_pairs())
def dups(): return sorted(i.source_path.stem for i in plan() if i.status == Status.DUPLICATE)
def open_dialog():
    dlg = d.DuplicateReviewDialog([i for i in plan() if i.status == Status.DUPLICATE]); dlg.show(); app.processEvents(); dlg.accept = lambda: None
    return dlg
def node(dlg, stem): return next(n for n in dlg._nodes if dlg._item_for_node[id(n)].source_path.stem == stem)
def head(dlg, stem): return node(dlg, stem).parent()
def click_box(dlg, n):                          # a real mouse click on the checkbox
    tree = dlg._tree; tree.scrollToItem(n); app.processEvents()
    opt = QStyleOptionViewItem(); opt.rect = tree.visualItemRect(n); opt.features = QStyleOptionViewItem.HasCheckIndicator; opt.widget = tree
    QTest.mouseClick(tree.viewport(), Qt.LeftButton, Qt.NoModifier, tree.style().subElementRect(QStyle.SE_ItemViewItemCheckIndicator, opt, tree).center()); app.processEvents()
def reset(): Memory.data.clear(); popups.clear()

reset(); t("start: three groups", dups(), ["a1", "a2", "b1", "b2", "c1", "c2", "c3"])
dlg = open_dialog(); click_box(dlg, node(dlg, "a1")); click_box(dlg, node(dlg, "a2")); dlg._mark_not_duplicate()
t("your case 1 - tick both copies of one group: no error", popups, [])
t("...that group is gone after the recheck, others stay", dups(), ["b1", "b2", "c1", "c2", "c3"])
reset(); dlg = open_dialog()
for s in ("a1", "a2", "b1", "b2"): click_box(dlg, node(dlg, s))
dlg._mark_not_duplicate()
t("your case 2 - tick all copies of two groups: both gone", (popups, dups()), ([], ["c1", "c2", "c3"]))
t("songs from different groups were not linked", any({Path(p).stem[0] for p in pair} == {"a", "b"} for pair in settings.get_not_duplicate_pairs()), False)
reset(); dlg = open_dialog(); h = head(dlg, "c1"); click_box(dlg, h)
t("group heading checkbox ticks every copy", [node(dlg, s).checkState(0) == Qt.Checked for s in ("c1", "c2", "c3")], [True, True, True])
dlg._mark_not_duplicate(); t("...and the whole 3-copy group is cleared", dups(), ["a1", "a2", "b1", "b2"])
reset(); dlg = open_dialog(); head(dlg, "a1").setSelected(True); head(dlg, "b1").setSelected(True); dlg._mark_not_duplicate()
t("highlighting two group headings clears both", dups(), ["c1", "c2", "c3"])
reset(); dlg = open_dialog(); click_box(dlg, node(dlg, "c2")); dlg._mark_not_duplicate()
t("one copy of three: only it leaves the group", dups(), ["a1", "a2", "b1", "b2", "c1", "c3"])
reset(); dlg = open_dialog(); dlg._mark_not_duplicate()
t("nothing ticked or highlighted: asks, saves nothing", (popups, settings.get_not_duplicate_pairs()), (["Select Copies"], set()))
reset(); dlg = open_dialog(); click_box(dlg, head(dlg, "a1"))
dlg._delete_checked_blocked = None
warned = []; QMessageBox.warning = staticmethod(lambda p, title, *a: warned.append(title)); dlg._delete_checked()
t("safety kept: a whole group can still not be deleted", warned, ["Keep At Least One Copy"])
print("\n" + ("all passed" if not fails else f"{fails} failed")); sys.exit(1 if fails else 0)
