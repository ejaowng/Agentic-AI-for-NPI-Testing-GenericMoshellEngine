"""Structured findings extraction (offline, from the stored model text)."""
import unittest
from findings import extract_findings
from query_knowledge import Knowledge

class FindingsTests(unittest.TestCase):
    def test_labelled_blocks(self):
        d = 'Text.\nDependencies: Must be set.\nAlso this line.\nDisturbances: Loss of traffic.\nChange takes effect: Node restart\nDefault=1\nRange: 0,1'
        f = extract_findings(d, {'x': 1}); self.assertEqual([x['kind'] for x in f], ['dependency', 'dependency', 'disturbance', 'effect_timing'])   # one finding per sentence
        self.assertEqual([x['text'] for x in f[:2]], ['Must be set.', 'Also this line.']); self.assertEqual(f[3]['text'], 'Node restart'); self.assertEqual(f[0]['source'], {'x': 1})
        self.assertEqual([x['category'] for x in f], ['prerequisite', 'prerequisite', 'impact', 'usage']); self.assertTrue(all(len(x['id']) == 16 for x in f))
    def test_qualified_reference_does_not_end_block(self):
        f = extract_findings('Dependencies: Must be true if A::b is true.\nMust be false if C::d is set.\nDisturbances: x')
        self.assertEqual([x['kind'] for x in f], ['dependency', 'dependency', 'disturbance']); self.assertIn('C::d', f[1]['text'])
    def test_categories_and_unlabelled_references(self):
        attrs = {'fooEnabled': {}, 'barLevel': {}}
        d = 'Level used for X.\nIf fooEnabled is false, barLevel is ignored.\nDependencies: Only applicable if fooEnabled is true.\nSee also dependencies of barLevel.'
        f = extract_findings(d, None, attrs, {'Cell'}, 'self')
        self.assertEqual([(x['kind'], x['category']) for x in f], [('dependency', 'applicability'), ('dependency', 'usage'), ('reference', 'usage')])
        self.assertEqual(f[2]['mentions']['attributes'], ['fooEnabled', 'barLevel'])                 # unlabelled sentence kept as reference
        self.assertEqual(extract_findings('Plain text without model names.', None, attrs, {'Cell'}), [])
    def test_plain_words_are_not_findings(self):
        self.assertEqual(extract_findings('This must only be used when locked.\nUnit: ms'), [])
    def test_model_wide(self):
        m = Knowledge().model; n = 0
        for c in m['classes'].values():
            for a in c['attributes'].values(): n += bool(extract_findings(a.get('description', '')))
        self.assertGreater(n, 3000)
if __name__ == '__main__': unittest.main()
