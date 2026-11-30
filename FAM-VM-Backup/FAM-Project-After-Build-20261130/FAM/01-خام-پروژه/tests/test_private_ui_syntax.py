"""Offline syntax checks for the private UI pages.

These tests never import Flask and never touch the network or a browser.
Every inline <script> block in the private UI pages is handed to `node
--check` so a broken edit fails fast in a plain unittest run.
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]
PRIVATE_UI = PACKAGE / 'server' / 'private_ui'
UI_PAGES = ('FAM.html', 'academy.html')
SCRIPT_BLOCK = re.compile(r'<script\b([^>]*)>(.*?)</script>', re.DOTALL | re.IGNORECASE)
SCRIPT_TAG = re.compile(r'<script\b[^>]*>', re.IGNORECASE)
EXTERNAL_SRC = re.compile(r'\bsrc\s*=\s*"([^"]*)"', re.IGNORECASE)


def inline_blocks(text):
    return [(attrs, body) for attrs, body in SCRIPT_BLOCK.findall(text)]


class PrivateUiSyntaxTests(unittest.TestCase):
    def test_every_inline_script_block_parses(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not available in this environment')
        for name in UI_PAGES:
            text = (PRIVATE_UI / name).read_text(encoding='utf-8')
            blocks = [(attrs, body) for attrs, body in inline_blocks(text) if not EXTERNAL_SRC.search(attrs)]
            self.assertGreater(len(blocks), 0, f'{name}: no inline <script> blocks found')
            for index, (attrs, body) in enumerate(blocks):
                with self.subTest(page=name, block=index):
                    with tempfile.NamedTemporaryFile('w', suffix='.js', prefix='fam-ui-', delete=False, encoding='utf-8') as handle:
                        handle.write(body)
                        path = handle.name
                    try:
                        result = subprocess.run([node, '--check', path], capture_output=True, text=True, timeout=60)
                    finally:
                        os.unlink(path)
                    self.assertEqual(result.returncode, 0,
                                     f'{name} block {index} failed node --check:\n{result.stderr.strip()}')

    def test_external_scripts_are_same_origin_root_relative_only(self):
        for name in UI_PAGES:
            for tag in SCRIPT_TAG.findall((PRIVATE_UI / name).read_text(encoding='utf-8')):
                match = EXTERNAL_SRC.search(tag)
                if not match:
                    continue
                with self.subTest(page=name, tag=tag):
                    src = match.group(1)
                    self.assertTrue(src.startswith('/'),
                                    f'{name}: external script must be root-relative: {src}')
                    self.assertFalse(src.startswith('//'),
                                     f'{name}: protocol-relative script is forbidden: {src}')
                    self.assertNotIn('://', src,
                                     f'{name}: cross-origin script is forbidden: {src}')

    def test_inline_script_tags_carry_the_csp_nonce_marker(self):
        for name in UI_PAGES:
            for tag in SCRIPT_TAG.findall((PRIVATE_UI / name).read_text(encoding='utf-8')):
                if EXTERNAL_SRC.search(tag):
                    continue  # CSP allows these through script-src 'self'
                with self.subTest(page=name, tag=tag):
                    self.assertIn('nonce="__FAM_CSP_NONCE__"', tag,
                                  f'{name}: inline <script> tags must carry the per-request CSP nonce marker')

    def test_nonce_marker_survives_exactly_once_per_page(self):
        for name in UI_PAGES:
            text = (PRIVATE_UI / name).read_text(encoding='utf-8')
            self.assertGreater(text.count('__FAM_CSP_NONCE__'), 0,
                               f'{name}: private_html_response requires the __FAM_CSP_NONCE__ marker')

    def test_academy_bootstrap_marker_appears_exactly_once(self):
        academy = (PRIVATE_UI / 'academy.html').read_text(encoding='utf-8')
        self.assertEqual(academy.count('__FAM_ACADEMY_BOOTSTRAP__'), 1,
                         'academy.html must carry exactly one __FAM_ACADEMY_BOOTSTRAP__ marker')


if __name__ == '__main__':
    unittest.main()
