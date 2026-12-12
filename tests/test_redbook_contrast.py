import unittest

from anki_pipeline.sense_theme import sense_theme_css, themed_model
from anki_pipeline.study_catalog_web_materialize import prepared_frame_html, with_sense_theme
from anki_pipeline.study_joined_sentences import check_joined


class RedBookDeliveryTests(unittest.TestCase):
    def test_same_theme_on_both_hosts_once(self):
        model = {'flds': [{'name': n} for n in ('Word', 'Definition', 'Examples')],
                 'css': 'body{}', 'tmpls': [{'afmt': '{{Examples}}'}], 'mod': 20}
        native = themed_model(model)
        frame = with_sense_theme(prepared_frame_html())
        self.assertEqual(model['css'], 'body{}')
        self.assertEqual(themed_model(native), native)
        self.assertEqual(with_sense_theme(frame), frame)
        self.assertEqual(native['tmpls'], model['tmpls'])
        self.assertNotIn('rb-target-chunk', frame)
        self.assertNotIn('.example-card mark.target-word {', native['css'])
        for selector in ('.exam-usage-labels', '.sf-target-chunk',
                         '.card-chunk-active', '.sf-filters button'):
            self.assertIn(selector, native['css'])
            self.assertIn(selector, frame)
        self.assertIn('html:not([data-study-theme="light"])', sense_theme_css())
        self.assertIn('.night_mode', native['css'])
        self.assertIn('.nightMode', native['css'])
        self.assertIs(themed_model(model := {'flds': []}), model)

    def test_joined_sentence_checks_both_surfaces(self):
        expected = {'occ': ('kaoyan:2011-01:join:b-7-5:b-8-1:0', 'Toyota Motor & Co.')}
        fields = {
            'Definition': '<article data-sf-occurrence-id="occ"><p class="sf-en">'
                          '<mark>Toyota</mark> Motor &amp; Co.</p></article>',
            'Examples': '<span class="example-text"><span>Toyota</span> Motor &amp; Co.</span><a href="#"></a>',
        }
        check_joined(fields, expected)
        for key in fields:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'join:b-7-5'):
                check_joined({**fields, key: fields[key].replace(' Motor', '')}, expected)
        with self.assertRaisesRegex(ValueError, 'Missing'):
            check_joined({**fields, 'Definition': ''}, expected)
