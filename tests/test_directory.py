import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import directory_check as dc  # noqa: E402
import directory_index as di  # noqa: E402


def entry(**kw):
    e = {
        "url": "https://sekolahku.example/r",
        "homepage": "https://sekolahku.example",
        "author": "Sekolahku",
        "description": "Lessons",
        "license": "CC-BY-4.0",
        "added": "2026-01-02",
        "revoked": None,
    }
    e.update(kw)
    return e


def doc(**regs):
    return {"registries": regs}


class CheckTests(unittest.TestCase):
    def test_repo_file_is_valid(self):
        p = Path(__file__).resolve().parent.parent / "directory" / "registries.json"
        self.assertEqual(dc.check(json.loads(p.read_text())), [])

    def test_valid(self):
        self.assertEqual(dc.check(doc(**{"@sekolahku": entry()})), [])

    def test_reserved(self):
        for n in ("mosio", "gfonts", "local", "official", "admin"):
            self.assertTrue(any("reserved" in p for p in dc.check(doc(**{"@" + n: entry()}))), n)

    def test_namespace_regex(self):
        for bad in ("sekolahku", "@Sekolahku", "@a_b", "@-a", "@" + "a" * 33, "@"):
            self.assertTrue(dc.check(doc(**{bad: entry()})), bad)

    def test_https_only(self):
        for u in ("http://x.example/r", "ftp://x.example", "file:///tmp/x", "https://x.example/r?a=1", "x.example/r"):
            self.assertTrue(dc.check(doc(**{"@a": entry(url=u)})), u)

    def test_duplicate_url(self):
        d = doc(**{"@a": entry(), "@b": entry(url="https://SEKOLAHKU.example/r/")})
        self.assertTrue(any("same URL" in p for p in dc.check(d)))

    def test_dates(self):
        for bad in ("2026-13-01", "2026-1-1", "yesterday", 20260101):
            self.assertTrue(dc.check(doc(**{"@a": entry(added=bad)})), bad)

    def test_revoked_shape(self):
        ok = entry(revoked={"reason": "malware", "date": "2026-02-01"})
        self.assertEqual(dc.check(doc(**{"@a": ok})), [])
        for bad in ("yes", {"reason": "x"}, {"reason": "", "date": "2026-02-01"},
                    {"reason": "x", "date": "nope"}, {"reason": "x", "date": "2026-02-01", "by": "me"}):
            self.assertTrue(dc.check(doc(**{"@a": entry(revoked=bad)})), bad)

    def test_missing_and_unknown_keys(self):
        e = entry()
        del e["author"]
        e["extra"] = 1
        self.assertEqual(len(dc.check(doc(**{"@a": e}))), 2)

    def test_nc_nd_license(self):
        for lic in ("CC-BY-NC-4.0", "CC-BY-ND-4.0", "CC-BY-NC-SA-4.0"):
            self.assertTrue(dc.check(doc(**{"@a": entry(license=lic)})), lic)
        self.assertEqual(dc.check(doc(**{"@a": entry(license="CC-BY-SA-4.0")})), [])

    def test_changed(self):
        old = doc(**{"@a": entry(), "@b": entry(url="https://b.example/r")})
        new = copy.deepcopy(old)
        new["registries"]["@b"]["description"] = "changed"
        new["registries"]["@c"] = entry(url="https://c.example/r")
        new["registries"]["@d"] = entry(url="https://d.example/r", revoked={"reason": "x", "date": "2026-02-01"})
        self.assertEqual([n for n, _ in dc.changed(new, old)], ["@b", "@c"])
        self.assertEqual(len(dc.changed(new, None)), 3)


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        reg = self.root / "reg" / "r"
        reg.mkdir(parents=True)
        (reg / "registry.json").write_text(json.dumps({
            "name": "sekolahku", "homepage": "https://sekolahku.example/home",
            "items": [
                {"name": "gear", "type": "mosio:recipe", "title": "Gear", "description": "How a gear works",
                 "tags": ["edu"], "version": "1.0.0"},
                {"name": "Bad Name", "type": "mosio:guide", "title": "x", "version": "1"},
            ]}))
        self.url = (reg).as_uri()

    def tearDown(self):
        self.tmp.cleanup()

    def write_dir(self, regs):
        p = self.root / "registries.json"
        p.write_text(json.dumps({"registries": regs}))
        return str(p)

    def run_build(self, regs, **kw):
        # file:// is not https, so the checker would refuse it: test registries are injected
        # by patching the checker's url rule for the duration of the build.
        orig = dc.https_url
        dc.https_url = lambda u, allow_query=False: u.startswith("file://") or orig(u, allow_query)
        try:
            return di.build(self.write_dir(regs), str(self.root / "out"), allow_file=True, **kw)
        finally:
            dc.https_url = orig

    def test_merges_items(self):
        n, fails = self.run_build({"@sekolahku": entry(url=self.url)})
        self.assertEqual((n, fails), (1, []))
        idx = json.loads((self.root / "out/r/index.json").read_text())
        self.assertEqual(idx["count"], 1)
        row = idx["items"][0]
        self.assertEqual(row["namespace"], "@sekolahku")
        self.assertEqual(row["url"], self.url + "/gear.json")
        self.assertEqual(row["author"], "Sekolahku")
        self.assertEqual(row["license"], "CC-BY-4.0")
        self.assertEqual(row["homepage"], "https://sekolahku.example/home")
        self.assertTrue((self.root / "out/r/registries.json").exists())

    def test_revoked_skipped(self):
        n, fails = self.run_build({"@sekolahku": entry(url=self.url, revoked={"reason": "x", "date": "2026-02-01"})})
        self.assertEqual((n, fails), (0, []))

    def test_unreadable_and_wrong_name_reported(self):
        other = self.root / "other" / "r"
        other.mkdir(parents=True)
        (other / "registry.json").write_text(json.dumps({"name": "someone-else", "items": []}))
        n, fails = self.run_build({
            "@sekolahku": entry(url=self.url),
            "@gone": entry(url=(self.root / "nope").as_uri()),
            "@liar": entry(url=other.as_uri()),
        })
        self.assertEqual(n, 1)
        self.assertEqual(sorted(f[0] for f in fails), ["@gone", "@liar"])

    def test_file_urls_refused_by_default(self):
        with self.assertRaises(di.FetchError):
            di.fetch(self.url + "/registry.json")

    def test_http_refused(self):
        with self.assertRaises(di.FetchError):
            di.fetch("http://example.com/registry.json")

    def test_private_address_refused(self):
        with self.assertRaises(di.FetchError):
            di.check_address("https://127.0.0.1/r/registry.json")

    def test_size_limit(self):
        big = self.root / "big.json"
        big.write_bytes(b" " * (di.MAX_BYTES + 1))
        with self.assertRaises(di.FetchError):
            di.fetch(big.as_uri(), allow_file=True)

    def test_https_redirect_to_http_refused(self):
        h = di._HttpsOnly()
        req = urllib_request("https://x.example/a")
        with self.assertRaises(di.FetchError):
            h.redirect_request(req, None, 302, "Found", {}, "http://x.example/b")

    def test_invalid_directory_aborts(self):
        p = self.root / "bad.json"
        p.write_text(json.dumps({"registries": {"@mosio": entry()}}))
        with self.assertRaises(SystemExit):
            di.build(str(p), str(self.root / "out"))


def urllib_request(u):
    import urllib.request
    return urllib.request.Request(u)


if __name__ == "__main__":
    unittest.main()
