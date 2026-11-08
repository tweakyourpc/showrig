"""Build keys follow content, not the folder a film sits in."""
from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from showrig.project import Film
from showrig.stages.footage import page_folder


class CacheKeyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="showrig-keys-"))
        self.root = self.tmp / "a" / "film"
        (self.root / "assets").mkdir(parents=True)
        self.clip = self.root / "assets" / "clip.mp4"
        self.clip.write_bytes(b"clip-bytes")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def film(self, root: Path | None = None) -> Film:
        return Film(root or self.root, {"title": "t"})

    def copy(self) -> Path:
        dest = self.tmp / "b" / "elsewhere" / "film"
        shutil.copytree(self.root, dest)
        return dest

    def test_a_copied_film_keeps_its_keys(self):
        key = self.film().fingerprint({"file": str(self.clip)}, self.clip, 3.0)
        other = self.copy()
        clip = other / "assets" / "clip.mp4"
        self.assertEqual(key, self.film(other).fingerprint({"file": str(clip)}, clip, 3.0))

    def test_content_changes_the_key_and_mtime_does_not(self):
        f = self.film()
        key = f.fingerprint(self.clip)
        os.utime(self.clip, (1, 1))
        self.assertEqual(key, self.film().fingerprint(self.clip))
        self.clip.write_bytes(b"other-bytes")
        self.assertNotEqual(key, self.film().fingerprint(self.clip))

    def test_absolute_path_strings_count_as_their_file(self):
        f = self.film()
        self.assertEqual(f.fingerprint(str(self.clip)), f.fingerprint(self.clip))
        self.assertEqual(f.fingerprint("/no/such/file"), f.fingerprint("/no/such/file"))
        self.assertNotEqual(f.fingerprint("/no/such/file"), f.fingerprint("/no/such/other"))

    def test_folders_hash_their_files_but_not_work_or_out(self):
        page = self.tmp / "site"
        (page / "img").mkdir(parents=True)
        (page / "index.html").write_text("<img src=img/a.png>")
        (page / "img" / "a.png").write_bytes(b"png1")
        f = self.film()
        key = f.fingerprint(page)
        (page / "work").mkdir()
        (page / "work" / "junk").write_text("x")
        self.assertEqual(key, f.fingerprint(page))
        (page / "img" / "a.png").write_bytes(b"png2")
        self.assertNotEqual(key, f.fingerprint(page))

    def test_a_stamped_output_is_fresh_in_a_copy(self):
        f = self.film()
        out = self.root / "work" / "footage" / "s-01.mp4"
        out.parent.mkdir(parents=True)
        out.write_bytes(b"rendered")
        f.stamp(out, f.fingerprint(self.clip, {"fps": 30}))
        other = self.copy()
        g = self.film(other)
        self.assertTrue(g.fresh(other / "work" / "footage" / "s-01.mp4",
                                g.fingerprint(other / "assets" / "clip.mp4", {"fps": 30})))

    def test_digests_are_remembered_until_the_file_changes(self):
        self.film().fingerprint(self.clip)
        with mock.patch("showrig.project.hashlib.file_digest", wraps=hashlib.file_digest) as hashed:
            self.film().fingerprint(self.clip)
            self.assertEqual(hashed.call_count, 0)
            self.clip.write_bytes(b"changed")
            self.film().fingerprint(self.clip)
            self.assertEqual(hashed.call_count, 1)

    def test_page_folder_counts_only_a_folder_of_its_own(self):
        site = self.tmp / "site"
        site.mkdir()
        (site / "index.html").write_text("hi")
        self.assertTrue(page_folder(self.film(), site / "index.html"))
        (self.root / "page.html").write_text("hi")
        self.assertFalse(page_folder(self.film(), self.root / "page.html"))
        with mock.patch("showrig.stages.footage.PAGE_FOLDER_LIMIT", 1):
            self.assertFalse(page_folder(self.film(), site / "index.html"))


if __name__ == "__main__":
    unittest.main()
