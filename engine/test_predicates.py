"""Generic predicate grammar and evaluation (offline). Uses synthetic attribute sets; no model names are needed for the logic."""
import unittest
import predicates as PR
from query_knowledge import Knowledge

A = {'owner': {'type': 'boolean'}, 'flagA': {'type': 'boolean'}, 'mode': {'type': 'enumRef:X.Mode'}, 'lo': {'type': 'int32'}, 'hi': {'type': 'int32'}, 'ref': {'type': 'moRef:X.Y'}}
M = {'enums': {'X.Mode': {'values': {'0': 'OFF', '1': 'ON'}}}, 'derived_types': {}}
K = {n: PR.kind_of(a, M) for n, a in A.items()}
V = lambda raw, value, label=None, items=None: {k: v for k, v in dict(raw=raw, value=value, label=label, items=items).items() if v is not None}
T, F = V('true', True), V('false', False)


class PredicateTests(unittest.TestCase):
    def p(self, s, owner='owner'): return PR.parse(s, owner, 'Leaf', A)

    def test_requires(self):
        p = self.p('Value can only be changed if mode is OFF.'); self.assertEqual(p['form'], 'requires')
        self.assertEqual(PR.evaluate(p, 'owner', {'mode': V('0 (OFF)', 0, 'OFF')}, K, T)[0], 'SATISFIED')
        self.assertEqual(PR.evaluate(p, 'owner', {'mode': V('1', 1)}, K, T)[0], 'VIOLATED')          # label derived from enum value
        self.assertEqual(PR.evaluate(p, 'owner', {}, K, T)[0], 'UNRESOLVED')                         # value not read -> unresolved

    def test_direction(self):
        p = self.p('Attribute ref must be set for owner to change to true.')
        self.assertEqual(PR.evaluate(p, 'owner', {'ref': V('[0] =', '[0] =')}, K, F)[0], 'NOT_APPLICABLE')     # other direction
        self.assertEqual(PR.evaluate(p, 'owner', {'ref': V('[0] =', '[0] =')}, K, T)[0], 'VIOLATED')
        self.assertEqual(PR.evaluate(p, 'owner', {'ref': V('[1] =', '[1] =', items=['x'])}, K, T)[0], 'SATISFIED')

    def test_constraint(self):
        p = self.p('Must be false if flagA is true.')
        self.assertEqual(PR.evaluate(p, 'owner', {'flagA': T}, K, T)[0], 'VIOLATED')
        self.assertEqual(PR.evaluate(p, 'owner', {'flagA': F}, K, T)[0], 'NOT_APPLICABLE')
        q = self.p('Must be less than hi.', 'lo')
        self.assertEqual(PR.evaluate(q, 'lo', {'hi': V('5', 5)}, K, V('4', 4))[0], 'SATISFIED')
        self.assertEqual(PR.evaluate(q, 'lo', {'hi': V('5', 5)}, K, V('5', 5))[0], 'VIOLATED')

    def test_qualified_same_class_only(self):
        self.assertIsNotNone(self.p('Must be false if Leaf::flagA is true.')); self.assertIsNone(self.p('Must be false if Other::flagA is true.'))

    def test_ambiguous_left_unparsed(self):
        for s in ('Value can only be changed if mode is OFF or flagA is true.', 'Must be unique among cells.', 'Must be false if unknownAttr is true.',
                  'Value can only be changed when cell has mode OFF, flagA true.', 'Must be greater than Other::hi.', 'Only applicable if feature X is active.'):
            self.assertIsNone(self.p(s), s)

    def test_untypable_literal_unresolved(self):
        p = self.p('Value can only be changed if mode is BOGUS.'); self.assertEqual(PR.evaluate(p, 'owner', {'mode': V('0 (OFF)', 0, 'OFF')}, K, T)[0], 'UNRESOLVED')
        p = self.p('Value can only be changed if flagA is 3.'); self.assertEqual(PR.evaluate(p, 'owner', {'flagA': T}, K, T)[0], 'UNRESOLVED')

    def test_model_text_parses_without_errors(self):
        from findings import extract_findings
        k = Knowledge(); n = 0
        for cn, c in k.model['classes'].items():
            for an, a in c['attributes'].items():
                for f in extract_findings(a.get('description', ''), None, c['attributes'], k.leaf_names(), an):
                    if f['category'] == 'prerequisite' and PR.parse(f['text'], an, cn.rsplit('.', 1)[-1], c['attributes']): n += 1
        self.assertGreater(n, 100)


if __name__ == '__main__': unittest.main()
