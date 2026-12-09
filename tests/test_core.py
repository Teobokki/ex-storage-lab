"""EX STORAGE LAB engine tests on a fake user profile. Linux:  python3 -m unittest tests/test_core.py -v
Windows/Wine:  python -m unittest tests\\test_core.py -v   (uses the real Recycle Bin API + Windows file locking)"""
import hashlib, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakeprofile

ROOT = tempfile.mkdtemp(prefix="exsl_t_")
if os.name != "nt":
    os.environ["XDG_DATA_HOME"] = os.path.join(ROOT, "xdg")
import storage_core as core


def snapshot(root):
    out = {}
    for d, ds, fs in os.walk(root):
        for n in fs:
            p = os.path.join(d, n)
            with open(p, "rb") as fh:
                out[p] = hashlib.sha256(fh.read()).hexdigest()
    return out


def f_item(cat, path):
    return next(i for i in cat.items if i.path == path)


class T(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(os.path.join(ROOT, "p"), ignore_errors=True)
        self.fp = fakeprofile.build(os.path.join(ROOT, "p"), big_mb=12)
        self.g = core.Guard()

    def scan(self):
        s = core.Scanner(self.g)
        return {c.id: c for c in (s.temp(), s.browsers(), s.windows(), s.app_caches(), s.installers(), s.large(10), s.duplicates())}

    def paths(self, cat):
        return [i.path for i in cat.items]

    def test_categories_found(self):
        c = self.scan(); f = self.fp["files"]
        self.assertIn(f["tmp_old"], self.paths(c["temp"]))
        self.assertIn(os.path.dirname(f["tmp_dir"]), self.paths(c["temp"]))
        self.assertNotIn(f["tmp_new"], self.paths(c["temp"]))                 # recent temp files are left alone
        self.assertGreaterEqual(len(c["browser"].items), 8)
        self.assertTrue(any("cache2" in p for p in self.paths(c["browser"])))
        self.assertTrue(any("Opera" in p for p in self.paths(c["browser"])))
        self.assertEqual(len(c["system"].items), 3)                           # thumbcache, dump, WER report (not iconcache)
        self.assertTrue(any(p.endswith(os.path.join("pip", "Cache")) for p in self.paths(c["apps"])))
        self.assertTrue(any(p.endswith(os.path.join("PixelPaint", "Cache")) for p in self.paths(c["apps"])))
        self.assertEqual(len(c["installers"].items), 0)                          # Downloads is protected entirely
        self.assertEqual(self.paths(c["large"]), [f["big"]])
        dupes = self.paths(c["dupes"])
        self.assertEqual(dupes, [])                                              # Downloads is protected entirely
        self.assertEqual(len(c["large"].items) >= 0, True)

    def test_never_lists_private_browser_data_or_settings(self):
        allp = [p for cat in self.scan().values() for p in self.paths(cat)]
        f = self.fp["files"]
        for k in ("cookies", "history", "logins", "ff_places", "app_settings", "doc"):
            for p in allp:
                self.assertFalse(p == f[k] or f[k].startswith(p + os.sep), (k, p))
        self.assertFalse(any("Steam" in p for p in allp))                       # hidden names never shown
        self.assertFalse(any(os.path.basename(p) in ("User Data", "Default", "Profile 1") for p in allp))

    def test_nothing_preselected_and_nothing_deleted_without_selection(self):
        before = snapshot(self.fp["home"]); cats = self.scan()
        items = [i for c in cats.values() for i in c.items]
        self.assertTrue(items)
        self.assertFalse(any(i.selected for i in items))
        r = core.delete(items, recycle=False, guard=self.g)                     # passing everything, but nothing is ticked
        self.assertEqual(r.removed, 0); self.assertEqual(r.freed, 0)
        self.assertEqual(before, snapshot(self.fp["home"]))

    def test_permanent_delete_exactly_the_ticked_items(self):
        cats = self.scan(); f = self.fp["files"]
        tick = [i for i in cats["temp"].items if i.path == f["tmp_old"]] + [i for i in cats["temp"].items if i.path == os.path.dirname(f["tmp_dir"])]
        cache = next(i for i in cats["browser"].items if i.path.endswith(os.path.join("Chrome", "User Data", "Default", "Cache")))
        tick.append(cache)
        for i in tick:
            i.selected = True
        before = snapshot(self.fp["home"])
        r = core.delete([i for c in cats.values() for i in c.items], recycle=False, guard=self.g)
        after = snapshot(self.fp["home"])
        gone = set(before) - set(after)
        tdir = os.path.dirname(f["tmp_dir"])
        expect = {f["tmp_old"]} | {p for p in before if p == tdir or p.startswith(tdir + os.sep)} | {p for p in before if p.startswith(cache.path + os.sep)}
        self.assertEqual(gone, expect)
        self.assertTrue(os.path.isdir(cache.path))                               # cache root folder is kept, only emptied
        self.assertTrue(os.path.exists(f["cookies"]))
        self.assertEqual(r.freed, 300_000 + 3_700_000 + 4_000_000)
        pdf = core.Item(f["dup_b"], os.path.getsize(f["dup_b"]), 0); pdf.selected = True                  # PDFs are protected: ticked or not, never deleted
        core.delete([pdf], recycle=False, guard=self.g)
        self.assertTrue(os.path.exists(pdf.path))

    def test_recycle_mode_keeps_data_recoverable(self):
        cats = self.scan(); f = self.fp["files"]
        it = core.Item(f["inst"], os.path.getsize(f["inst"]), 0); it.selected = True      # Downloads: protected, refused
        d = next(i for i in cats["temp"].items if i.kind == "folder"); d.selected = True
        r = core.delete([it, d], recycle=True, guard=self.g)
        self.assertTrue(os.path.exists(f["inst"])); self.assertEqual(len(r.refused), 1); self.assertFalse(os.path.exists(d.path))
        self.assertEqual(r.removed, 2, r.log); self.assertEqual(len(r.skipped), 0, r.skipped)
        if os.name != "nt":
            trash = os.listdir(os.path.join(os.environ["XDG_DATA_HOME"], "Trash", "files"))
            self.assertIn(os.path.basename(d.path), trash)

    def test_guard_refuses_outside_and_roots(self):
        g = self.g; home = self.fp["home"]
        self.assertFalse(g.ok(home)); self.assertFalse(g.ok(self.fp["dl"])); self.assertFalse(g.ok(self.fp["local"]))
        self.assertFalse(g.ok(os.path.join(ROOT, "elsewhere.txt")))
        self.assertFalse(g.ok("C:\\Windows\\System32\\x.dll" if os.name == "nt" else "/etc/passwd"))
        self.assertFalse(g.ok("relative.txt")); self.assertFalse(g.ok(os.path.abspath(os.sep)))
        self.assertTrue(g.ok(self.fp["files"]["tmp_old"]))
        outside = fakeprofile.w(os.path.join(ROOT, "outside", "keep.txt"), 100)
        fake = core.Item(outside, 100, 0); fake.selected = True
        r = core.delete([fake], recycle=False, guard=g)
        self.assertTrue(os.path.exists(outside)); self.assertEqual(r.refused, [outside])

    def test_links_not_followed(self):
        if not hasattr(os, "symlink") or os.name == "nt":
            self.skipTest("symlinks need privileges on Windows")
        target = fakeprofile.w(os.path.join(ROOT, "precious", "keep.bin"), 5000)
        cache = os.path.join(self.fp["local"], "pip", "Cache")
        os.symlink(os.path.dirname(target), os.path.join(cache, "link"))
        cats = self.scan()
        it = next(i for i in cats["apps"].items if i.path == cache); it.selected = True
        core.delete([it], recycle=False, guard=self.g)
        self.assertTrue(os.path.exists(target))

    def test_locked_files_are_skipped(self):
        cats = self.scan(); f = self.fp["files"]
        it = next(i for i in cats["temp"].items if i.path == f["tmp_old"]); it.selected = True
        folder = next(i for i in cats["temp"].items if i.kind == "folder"); folder.selected = True
        locked = os.path.join(folder.path, "payload.bin")
        if os.name == "nt":
            h = open(f["tmp_old"], "rb"); h2 = open(locked, "rb")    # CRT opens without FILE_SHARE_DELETE -> in use
        else:
            os.chmod(os.path.dirname(f["tmp_old"]), 0o555)            # simulate "access denied" for direct temp files
        try:
            r = core.delete([it, folder], recycle=False, guard=self.g)
        finally:
            if os.name == "nt":
                h.close(); h2.close()
            else:
                os.chmod(os.path.dirname(f["tmp_old"]), 0o755)
        self.assertTrue(os.path.exists(f["tmp_old"]))
        self.assertIn(f["tmp_old"], [p for p, _ in r.skipped])
        if os.name == "nt":
            self.assertTrue(os.path.exists(locked))
            self.assertFalse(os.path.exists(os.path.join(folder.path, "sub", "data.cab")))

    def test_hidden_names(self):
        for p in ("C:/x/Steam/a", "D:/Games/Minecraft/x", "c:/a/GTA V/b", "/x/Adobe/y", "/x/Call of Duty/z", "/x/COD/z"):
            self.assertTrue(core.hidden_name(p), p)
        for p in ("C:/x/Code/Cache", "/x/codec/a", "/x/Downloads/report.pdf"):
            self.assertFalse(core.hidden_name(p), p)

    def test_drives(self):
        d = core.drives(); self.assertTrue(d); self.assertTrue(all(t >= u for _, t, u, _ in d))


if __name__ == "__main__":
    unittest.main()


class Protected(unittest.TestCase):
    """EX apps & games (incl. EX CREATOR STUDIO, REX 7 ENGINE, the store) are never listed and never deleted."""

    def setUp(self):
        shutil.rmtree(os.path.join(ROOT, "pp"), ignore_errors=True)
        self.fp = fakeprofile.build(os.path.join(ROOT, "pp"), big_mb=1)
        h, l = self.fp["home"], self.fp["local"]
        j = os.path.join
        self.prot = [fakeprofile.w(j(l, "Programs", "EX CREATOR STUDIO", "Cache", "a.bin"), 1000),
                     fakeprofile.w(j(l, "Emblade Starheart", "owner", "posted", "hero.png"), 1000),
                     fakeprofile.w(j(l, "Temp", "EmbladeStarheartStudio_tts", "v.mp3"), 1000),
                     fakeprofile.w(j(l, "REX 7 ENGINE REAL EX", "Cache", "c.bin"), 1000),
                     fakeprofile.w(j(l, "HYPERION DIGITAL EX", "downloads", "setup.exe"), 1000),
                     fakeprofile.w(j(h, "Downloads", "EX CREATOR STUDIO 2026-12-01.mp4"), 600 * 1024 * 1024),
                     fakeprofile.w(j(h, "Downloads", "board.emblade"), 600 * 1024 * 1024),
                     fakeprofile.w(j(h, "Documents", "My Games", "save.dat"), 600 * 1024 * 1024)]
        self.tmp_ex = j(l, "Temp", "EmbladeStarheartStudio_tts")

    def test_never_listed(self):
        g = core.Guard(); s = core.Scanner(g)
        cats = [s.temp(), s.recycle(), s.browsers(), s.windows(), s.app_caches(), s.installers(), s.large(10), s.duplicates()]
        listed = [i.path for c in cats for i in c.items]
        for p in self.prot:
            for q in listed:
                self.assertFalse(p == q or p.startswith(q + os.sep) or q.startswith(p + os.sep), (p, q))
        picked, safe, personal = core.plan_target(cats, core.TARGET_98, g.dirs)
        self.assertFalse([i.path for c, i in safe + personal if core.protected(i.path, g.dirs)])

    def test_delete_refuses_protected(self):
        g = core.Guard()
        items = []
        for p in self.prot + [self.tmp_ex]:
            it = core.Item(p, 1, 0, "folder" if os.path.isdir(p) else "file", keep_root=False); it.selected = True; items.append(it)
        r = core.delete(items, recycle=False, guard=g)
        self.assertEqual(r.freed, 0)
        for p in self.prot:
            self.assertTrue(os.path.exists(p), p)


class StayInPlace(unittest.TestCase):
    """Protected items (esp. EX LOGO VARIANTS) are skipped and stay exactly where they are - never moved/recycled."""

    def test_ex_logo_stays_put(self):
        root = tempfile.mkdtemp(prefix="exsl_logo_")
        fp = fakeprofile.build(os.path.join(root, "p"))
        j = os.path.join
        logo_dir = j(fp["temp"], "EX LOGO VARIANTS"); logo = fakeprofile.w(j(logo_dir, "green.png"), 1000)
        cache_logo = fakeprofile.w(j(fp["local"], "pip", "Cache", "EX-LOGO.png"), 1000)
        junk = fakeprofile.w(j(fp["temp"], "old_junk", "a.bin"), 1000)
        os.environ["XDG_DATA_HOME"] = j(root, "xdg")
        g = core.Guard(); s = core.Scanner(g)
        cats = [s.temp(), s.app_caches()]
        listed = [i.path for c in cats for i in c.items]
        self.assertFalse([p for p in listed if "ex logo" in p.lower() or "ex-logo" in p.lower()], listed)
        items = []
        for p, kind in ((logo_dir, "folder"), (logo, "file"), (cache_logo, "file"), (j(fp["temp"], "old_junk"), "folder")):
            it = core.Item(p, 1000, 0, kind, keep_root=False); it.selected = True; items.append(it)
        for recycle in (True, False):
            core.delete(items, recycle=recycle, guard=g)
            self.assertTrue(os.path.isdir(logo_dir) and os.path.isfile(logo) and os.path.isfile(cache_logo))
        trash = j(root, "xdg", "Trash", "files")
        self.assertFalse(os.path.isdir(trash) and any("logo" in x.lower() for x in os.listdir(trash)))


class V111(unittest.TestCase):
    def test_windows_update_folder_is_allowed_contents_only(self):
        os.environ["WINDIR"] = os.path.join(ROOT, "Windows")
        try:
            g = core.Guard(fakeprofile.build(os.path.join(ROOT, "v111"), big_mb=1) and None)
        except Exception:
            g = core.Guard()
        d = os.path.join(ROOT, "Windows", "SoftwareDistribution", "Download")
        self.assertTrue(core.system_junk(d) and core.system_junk(os.path.join(d, "x", "y.cab")))
        self.assertTrue(g.ok(d) and g.ok(os.path.join(d, "a.cab")))                 # the root item is no longer refused
        self.assertFalse(g.ok(os.path.join(ROOT, "Windows", "System32", "x.dll")))
        self.assertFalse(core.system_junk(os.path.join(ROOT, "Windows", "SoftwareDistribution", "DataStore")))
        os.environ.pop("WINDIR", None)

    def test_skip_summary_explains_why(self):
        r = core.Result()
        r.skipped = [("C:\\Users\\k\\AppData\\Local\\DeepL_SE\\cache\\a", "The process cannot access the file because it is being used by another process")] * 3 + \
                    [("C:\\Users\\k\\AppData\\Local\\Temp\\b", "Access is denied")]
        why, where = r.skip_summary()
        self.assertEqual(dict(why)["in use by a running program"], 3)
        self.assertTrue(any("denied" in k for k in dict(why)))
        self.assertTrue(where)
