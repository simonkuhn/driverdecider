"""Checks of the offline worker that tools/build_sw.py writes, without a browser. Run from the repository root:

    python3 -m unittest discover -s tests -v
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class OfflineWorker(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        for d in ('site', 'web', 'tools'):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(self.dir, d))

    def build(self):
        """The version and the two file lists of a freshly built worker."""
        subprocess.run([sys.executable, 'tools/build_sw.py'], cwd=self.dir, check=True, stdout=subprocess.DEVNULL)
        with open(os.path.join(self.dir, 'site/sw.js'), encoding='utf-8') as fh:
            sw = fh.read()
        saved, photos = (json.loads(re.search(rf'const {name} = (.*?);', sw).group(1)) for name in ('PRECACHE', 'PHOTOS'))
        return re.search(r'const VERSION = "(\w+)"', sw).group(1), saved, photos

    def test_files_are_listed_with_their_hash(self):
        _, saved, photos = self.build()
        listed = {**saved, **photos}
        for f, start in listed.items():
            with open(os.path.join(self.dir, 'site', 'index.html' if f == './' else f), 'rb') as fh:
                self.assertEqual(start, hashlib.sha256(fh.read()).hexdigest()[:12], f)
        self.assertEqual({f for f in listed if f.startswith('img/')},
                         {'img/' + f for f in os.listdir(os.path.join(self.dir, 'site/img'))})

    def test_a_changed_photo_changes_the_version_and_its_own_hash_only(self):
        version, saved, photos = self.build()
        photo = next(f for f in saved if f.endswith('_card.jpg'))
        with open(os.path.join(self.dir, 'site', photo), 'ab') as fh:
            fh.write(b'\0')
        new_version, new_saved, new_photos = self.build()
        self.assertNotEqual(version, new_version, 'browsers would keep the old photo')
        self.assertEqual([f for f in saved if saved[f] != new_saved[f]], [photo])
        self.assertEqual(photos, new_photos)


if __name__ == '__main__':
    unittest.main()
