"""The private SDK's package records describe only the files shipped."""
import csv
from pathlib import Path
import runpy
import tempfile
import unittest


prune = runpy.run_path(str(Path(__file__).with_name("build-packages.py")))["prune_python_install"]


class InstalledRecords(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        self.meta = self.site / "sdk-1.dist-info"
        self.meta.mkdir()
        self.record = self.meta / "RECORD"
        self.kept = [["sdk/data,csv", "sha256=hash", "1"], ["sdk-1.dist-info/RECORD", "", ""]]
        (self.site / "sdk").mkdir()
        (self.site / "sdk/data,csv").write_bytes(b"x")

    def write(self, rows):
        with self.record.open("w", newline="") as stream:
            csv.writer(stream).writerows(rows)

    def test_deleted_scripts_and_build_urls_leave_no_phantom_files(self):
        (self.meta / "direct_url.json").write_text("build location")
        (self.site / "bin").mkdir()
        (self.site / "bin/httpx").write_text("entrypoint")
        self.write(self.kept + [["../../bin/httpx", "", ""], ["sdk-1.dist-info/direct_url.json", "", ""]])
        prune(self.site)
        self.assertFalse((self.site / "bin").exists())
        self.assertFalse((self.meta / "direct_url.json").exists())
        with self.record.open(newline="") as stream:
            self.assertEqual(list(csv.reader(stream)), self.kept)
        before = self.record.read_bytes()
        prune(self.site)
        self.assertEqual(before, self.record.read_bytes())

    def test_unknown_missing_files_and_escapes_are_errors(self):
        for name in ("sdk/missing.so", "../../bin/unrelated", "../sibling", "/etc/passwd"):
            with self.subTest(path=name), self.assertRaisesRegex(ValueError, "invalid installed"):
                self.write(self.kept + [[name, "", ""]])
                prune(self.site)

    def test_malformed_row_rejected(self):
        self.write(self.kept + [[]])
        with self.assertRaisesRegex(ValueError, "malformed"):
            prune(self.site)



class PythonCopyright(unittest.TestCase):
    def setUp(self):
        self.write_copyright = runpy.run_path(str(Path(__file__).with_name("build-packages.py")))["write_python_copyright"]
        self.apache = (Path(__file__).resolve().parents[1] / "LICENSE").read_text(encoding="utf-8")

    def test_collects_third_party_license_and_notice_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            doc = Path(tmp) / "doc"
            (site / "xgc2_xrpc-0.2.1.dist-info").mkdir(parents=True)
            dist = site / "demo_pkg-1.2.3.dist-info"
            (dist / "licenses").mkdir(parents=True)
            (dist / "METADATA").write_text("Name: demo-pkg\nVersion: 1.2.3\nLicense: MIT\nAuthor: Demo Author\n", encoding="utf-8")
            (dist / "licenses/LICENSE").write_text("MIT License\nCopyright (c) 2025 Demo Author\n", encoding="utf-8")
            (dist / "NOTICE").write_text("Demo Notice Text\n", encoding="utf-8")
            names = self.write_copyright(site, doc, self.apache)
            self.assertEqual(names, ["demo-pkg"])
            out = (doc / "copyright").read_text(encoding="utf-8")
            self.assertIn("Apache License", out)
            self.assertIn("demo-pkg 1.2.3", out)
            self.assertIn("Copyright (c) 2025 Demo Author", out)
            self.assertIn("Demo Notice Text", out)

    def test_missing_third_party_license_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "site"
            doc = Path(tmp) / "doc"
            dist = site / "unlicensed_pkg-0.1.0.dist-info"
            dist.mkdir(parents=True)
            (dist / "METADATA").write_text("Name: unlicensed-pkg\nVersion: 0.1.0\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lacks license/notice file"):
                self.write_copyright(site, doc, self.apache)

class PackageNotices(unittest.TestCase):
    def test_private_python_package_allows_only_its_own_notice(self):
        verify = runpy.run_path(str(Path(__file__).with_name("check-install.py")))["verify_python_tree"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            notice = root / "usr/share/doc/python3-xgc-xrpc/copyright"
            notice.parent.mkdir(parents=True)
            notice.write_text("Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
                              " Apache License Version 2.0 aiohttp httpx yarl\n")
            verify(root)
            (notice.parent / "unrelated").write_text("not package documentation")
            with self.assertRaisesRegex(ValueError, "unexpected Python"):
                verify(root)

    def test_target_header_copyright(self):
        extract = runpy.run_path(str(Path(__file__).with_name("build-packages.py")))["extract_nlohmann_json_notice"]
        with tempfile.TemporaryDirectory() as temporary:
            f = Path(temporary) / "copyright"
            preamble = "Files: *\nCopyright: 2013-2025 Niels Lohmann\nLicense: MIT\n"
            f.write_text(preamble)
            with self.assertRaises(ValueError):
                extract(f)
            f.write_text(preamble + "\nLicense: MIT\n Permission is hereby granted, free of charge\n THE SOFTWARE IS PROVIDED\n")
            self.assertIn("2013-2025 Niels Lohmann", extract(f))

    def test_notice_rejects_carriage_return_and_missing_text(self):
        verify = runpy.run_path(str(Path(__file__).with_name("check-install.py")))["verify_copyright"]
        with tempfile.TemporaryDirectory() as temporary:
            f = Path(temporary) / "copyright"
            header = "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
            f.write_text(header + " Apache License Version 2.0\r\n")
            with self.assertRaisesRegex(ValueError, "CR found"):
                verify(f)
            f.write_text(header + " Apache License Version 2.0\n")
            with self.assertRaisesRegex(ValueError, "missing required disclosure"):
                verify(f, ("Niels Lohmann",))


if __name__ == "__main__":
    unittest.main()
