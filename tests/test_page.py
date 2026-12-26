"""Checks of the files web/page.html asks for, without a browser. Run from the repository root:

    python3 -m unittest discover -s tests -v
"""
import os, re, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
PAGE = open('web/page.html', encoding='utf-8').read()
HEAD = PAGE[:PAGE.index('</style>')]


class PageFiles(unittest.TestCase):
    def test_head_files_exist(self):
        files = re.findall(r'<link [^>]*href="([^"]+)"', HEAD) + re.findall(r'url\((fonts/[^)]+)\)', HEAD)
        self.assertGreater(len(files), 5)
        for f in files:
            self.assertNotRegex(f, r'^(https?:)?//', 'the first view would wait for another server')
            self.assertTrue(os.path.exists(os.path.join('site', f)), f'{f} is missing from site/')

    def test_early_downloads_are_used(self):
        """A file asked for early (preload) that nothing then uses under the same address is downloaded for nothing."""
        early = re.findall(r'<link rel="preload" href="([^"]+)" as="(\w+)"([^>]*)>', HEAD)
        self.assertEqual({kind for _, kind, _ in early}, {'font', 'script'})
        for f, kind, rest in early:
            if kind == 'font':
                self.assertIn(f'src: url({f})', HEAD)
                self.assertIn('crossorigin', rest, 'without it a browser downloads the font a second time')
            else:
                self.assertIn(f'<script src="{f}"></script>', PAGE)

    def test_fonts_keep_their_license(self):
        """The Open Font License asks that its text goes with the files."""
        families = set(re.findall(r'font-family: "([^"]+)"', HEAD[HEAD.index('@font-face'):HEAD.index(':root {')]))
        self.assertEqual(families, {'League Gothic', 'Instrument Sans'})
        for name in families:
            text = open(f'site/fonts/OFL-{name.lower().replace(" ", "-")}.txt', encoding='utf-8').read()
            self.assertIn(f'The {name} Project Authors', text)
            self.assertIn('SIL OPEN FONT LICENSE Version 1.1', text)


if __name__ == '__main__':
    unittest.main()
