"""CSS box arithmetic; not browser layout measurement."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CONTENT = 1344
REFERENCE_PADDING = 48


def properties(css, selector):
    rule = re.search(re.escape(selector) + r'\{([^}]+)\}', css)
    return dict(part.split(':', 1) for part in rule[1].split(';') if ':' in part)


def block(viewport, maximum, padding, sizing):
    outer = min(viewport, maximum + (2 * padding if sizing == 'content-box' else 0))
    return {'outer': outer, 'content': outer - 2 * padding,
            'content_start': (viewport - outer) / 2 + padding}


class FrontendReferenceTests(unittest.TestCase):
    def test_page_boxes_match_reference_including_padding_and_auto_margins(self):
        css = (ROOT/'frontend/src/styles.css').read_text(encoding='utf-8')
        self.assertEqual(properties(css, '*')['box-sizing'], 'border-box')
        for selector in ('.header-inner', 'main', 'footer'):
            rule = properties(css, selector)
            self.assertEqual(rule['margin'], 'auto')
            self.assertNotIn('box-sizing', rule)
            padding = int(rule['padding'].split()[1].removesuffix('px'))
            maximum = int(rule['max-width'].removesuffix('px'))
            for viewport in (1200, 1440, 1920):
                expected = block(viewport, REFERENCE_CONTENT, REFERENCE_PADDING, 'content-box')
                self.assertEqual(block(viewport, maximum, padding, 'border-box'), expected)
        self.assertEqual(block(1440, 1440, 48, 'border-box'),
                         {'outer':1440, 'content':1344, 'content_start':48})

    def test_previous_numeric_only_match_was_96px_too_narrow(self):
        previous = block(1440, 1344, 48, 'border-box')
        reference = block(1440, 1344, 48, 'content-box')
        self.assertEqual(previous, {'outer':1344, 'content':1248, 'content_start':96})
        self.assertEqual(reference['content'] - previous['content'], 96)

    def test_narrow_override_keeps_16px_padding(self):
        css = (ROOT/'frontend/src/responsive.css').read_text(encoding='utf-8')
        self.assertIn('@media(max-width:480px)',css)
        self.assertIn('.header-inner{padding:16px}',css)
        self.assertIn('main{padding:0 16px 32px}',css)
        self.assertEqual(block(390, 1440, 16, 'border-box'),
                         {'outer':390, 'content':358, 'content_start':16})