"""Screenshot / smoke run for CLEAR 98 GB under Xvfb with a fake profile. Deletes only INSIDE the fake profile."""
import os, sys, tempfile, shutil
src = "/workspace/ex-storage-lab"; sys.path.insert(0, os.path.join(src, "tests")); sys.path.insert(0, src)
import fakeprofile
out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else os.environ.get("EXSL98_SHOTS", ".")
mode = sys.argv[2] if len(sys.argv) > 2 else "less"
root = os.environ.get("EXSL98_ROOT") or os.path.join(tempfile.gettempdir(), "exsl98_profile_" + mode); shutil.rmtree(root, ignore_errors=True)
fp = fakeprofile.build(root, big_mb=1, showcase=True)
if mode == "big":           # a big but safe cache so the 98 GB target can be reached (sparse)
    fakeprofile.sparse(os.path.join(fp["temp"], "render_cache_old", "frames.bin"), 60 * 1024 ** 3)
    fakeprofile.sparse(os.path.join(fp["local"], "pip", "Cache", "http", "big"), 45 * 1024 ** 3)
# protected content that must NEVER show up in the CLEAR 98 GB list
PROT = []
for rel in [("local", "Programs", "AGE OF CHICS", "Cache"), ("local", "Programs", "EX CREATOR STUDIO", "Cache"),
            ("local", "EX CREATOR STUDIO", "Cache"), ("local", "Emblade Starheart", "owner", "posted"), ("local", "Emblade Starheart", "owner", "Cache"),
            ("local", "REX 7 ENGINE REAL EX", "Cache"), ("local", "HYPERION DIGITAL EX", "downloads"), ("local", "HYPERION DIGITAL EX", "Cache"),
            ("local", "Temp", "EmbladeStarheartStudio_tts"), ("roaming", "Steam", "Cache"), ("home", "Documents", "My Games", "Cache"),
            ("home", "Documents", "rex7_projects"), ("home", "Saved Games", "Cache")]:
    base = {"local": fp["local"], "roaming": os.path.join(fp["home"], "AppData", "Roaming"), "home": fp["home"]}[rel[0]]
    PROT.append(fakeprofile.sparse(os.path.join(base, *rel[1:], "big_protected.bin"), 3 * 1024 ** 3))
for rel in [("Downloads", "Emblade deck.pptx"), ("Documents", "notes.pdf"), ("Downloads", "EX CREATOR STUDIO 2026-12-01 10-00-00.mp4"), ("Downloads", "Emblade Starheart Studio board.emblade"),
            ("Downloads", "REX 7 ENGINE REAL EX Setup.exe")]:
    PROT.append(fakeprofile.sparse(os.path.join(fp["home"], *rel), 2 * 1024 ** 3))
WA = os.path.join(fp["local"], "Packages", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm", "LocalState")
fakeprofile.sparse(os.path.join(WA, "shared", "transfers", "video.mp4"), 1_500_000_000)
fakeprofile.sparse(os.path.join(WA, "Cache", "c.bin"), 200_000_000)
WA_DB = fakeprofile.w(os.path.join(WA, "shared", "db", "messages.db"), 50_000_000)
for rel in [("Downloads", "photo.jpg"), ("Pictures", "Camera Roll", "IMG_1.jpg"), ("Videos", "shot.png")]:
    PROT.append(fakeprofile.sparse(os.path.join(fp["home"], *rel), 1024 ** 3))
PROT.append(fakeprofile.sparse(os.path.join(fp["temp"], "EX LOGO VARIANTS", "logo.png"), 1024 ** 2))
PROT.append(fakeprofile.sparse(os.path.join(fp["local"], "pip", "Cache", "EX-LOGO old.png"), 1024 ** 2))
# real junk (real bytes) + a file that a running program is using (kept open, no share-delete on Windows)
JUNK = [fakeprofile.w(os.path.join(fp["temp"], "old_real_junk", "blob.bin"), 150 * 1024 ** 2),
        fakeprofile.w(os.path.join(fp["local"], "NVIDIA", "DXCache", "real.bin"), 100 * 1024 ** 2),
        fakeprofile.w(os.path.join(fp["local"], "Microsoft", "Windows", "INetCache", "x.dat"), 5 * 1024 ** 2)]
LOCKED = fakeprofile.w(os.path.join(fp["temp"], "in_use_by_app.tmp"), 5 * 1024 ** 2)
_HOLD = open(LOCKED, "rb") if os.name == "nt" else None
os.environ["EXSL98_SHOTS"] = out
import ex_storage_lab as ui
from PySide6.QtWidgets import QLabel as _QL
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication

def run(app, w):
    def grab(widget, name):
        app.processEvents(); widget.grab().save(os.path.join(out, name)); print("SHOT", name, flush=True)
    def start():
        grab(w, "98_main_button_%s.png" % mode)
        w.clear_target()
        QTimer.singleShot(1500, show)
    def show():
        d = getattr(w, "_tdlg", None)
        if d is None:
            QTimer.singleShot(500, show); return
        grab(d, "98_target_dialog_%s.png" % mode)
        for k in range(d.t.topLevelItemCount()):
            g = d.t.topLevelItem(k)
            if g.text(0).startswith("WHATSAPP"):
                d.t.scrollToItem(g.child(g.childCount() - 1)); grab(d, "98_target_dialog_whatsapp_%s.png" % mode)
        ch = d.chosen(); print("TICKED", [(c.id, os.path.basename(i.path), i.size) for c, i in ch], "TOTAL", sum(i.size for c, i in ch), flush=True)
        listed = [r.data(0, Qt.UserRole)[1].path for r in d.rows]
        import storage_core as core
        bad = [p for p in listed if core.protected(p)]
        print("WHATSAPP_ROWS", [(r.text(0), r.text(1), r.checkState(0) == Qt.Checked) for r in d.rows if r.data(0, Qt.UserRole)[0].id == "whatsapp"],
              "DB_LISTED", any(WA_DB.startswith(p) for p in listed), flush=True)
        print("PROTECTED_PLACED", len(PROT), "LISTED_ROWS", len(listed), "PROTECTED_IN_LIST", bad, flush=True)
        try:
            print("PROTECTION_NOTE", [l.text() for l in d.findChildren(_QL) if "protected" in l.text()], flush=True)
        except UnicodeEncodeError:
            print("PROTECTION_NOTE present", any("protected" in l.text() for l in d.findChildren(_QL)), flush=True)
        pers = [r for r in d.rows if r.data(0, Qt.UserRole)[2]]
        print("PERSONAL_ROWS", len(pers), "ticked", sum(1 for r in pers if r.checkState(0) == Qt.Checked), flush=True)
        if os.environ.get("DO_CLEAR") == "1":
            print("DIALOG_DEFAULT_PERMANENT", d.rb_perm.isChecked(), "GO_TEXT", d.go.text(), flush=True)
            for c, i in ch:
                i.selected = True
            grab(d, "98_confirm_before_clear_%s.png" % mode)
            rec = d.recycle; d.accept(); w.run_delete(ch, rec)
        else:
            QTimer.singleShot(300, app.quit)
    def after_result(dlg):
        def fin():
            grab(dlg, "98_result_%s.png" % mode)
            print("JUNK_LEFT", [p for p in JUNK if os.path.exists(p)], flush=True)
            print("LOCKED_STILL_THERE", os.path.exists(LOCKED), flush=True)
            print("PROTECTED_SURVIVED", sum(1 for p in PROT if os.path.exists(p)), "OF", len(PROT), flush=True)
            print("WA_DB_SURVIVED", os.path.exists(WA_DB), flush=True)
            print("RESULT_TEXT", [l.text() for l in dlg.findChildren(_QL)][:6], flush=True)
            print("TREE_ROWS_AFTER", w.tree.topLevelItemCount(), "SCANNING", w.busy, flush=True)
            QTimer.singleShot(5000, lambda: print("NO_AUTO_RESCAN rows=%d busy=%s" % (w.tree.topLevelItemCount(), w.busy), flush=True))
            QTimer.singleShot(5500, app.quit)
        QTimer.singleShot(800, fin)
    w.after_result = after_result
    QTimer.singleShot(1500, start)
    QTimer.singleShot(60000, app.quit)

if __name__ == "__main__":
    ui.main()
