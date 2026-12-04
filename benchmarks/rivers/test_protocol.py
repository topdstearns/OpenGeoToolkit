import unittest

from .prepare import select
from .run import ranks


class ProtocolTests(unittest.TestCase):
    def test_ties_are_ranked_at_the_published_precision(self):
        self.assertEqual(ranks([.02, .01, .01000000000004, .03]), [(3, 1), (1, 2), (1, 2), (4, 1)])

    def test_ambiguous_names_are_excluded_before_counting_parts(self):
        line = [[-100, 40], [-99, 41]]

        def feature(name, parts):
            return {"properties": {"featurecla": "River", "name_en": name},
                    "geometry": {"type": "MultiLineString", "coordinates": parts}}

        features = [
            feature("Multiple", [line]), feature("Multiple", [line, line[::-1]]),
            feature(" Cross border ", [line]), feature("Cross border", [[[-130, 40], [-99, 41]]]),
            feature("Degenerate", [[line[0], line[0]]]),
        ]
        self.assertEqual(select(features), {"Cross border": line})
