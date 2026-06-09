import unittest

from section_utils import is_plausible_section, section_prefixes
from citation_resolver import parse_citation, resolve_citation


class CitationResolverTests(unittest.TestCase):
    def test_reject_implausible_section(self):
        self.assertFalse(is_plausible_section("1206.2.8.3"))
        self.assertTrue(is_plausible_section("4.2.8.3"))
        self.assertTrue(is_plausible_section("9.4"))

    def test_parse_citation_rejects_bad_section(self):
        self.assertIsNone(parse_citation("NFPA 855 1206.2.8.3"))

    def test_section_prefixes(self):
        self.assertEqual(section_prefixes("4.2.8.3"), ["4.2.8.3", "4.2.8", "4.2", "4"])

    def test_resolve_known_section(self):
        match = resolve_citation("NFPA 855 14.3.2.1")
        self.assertTrue(match.valid)
        self.assertTrue(match.requirement_id)
        self.assertEqual(match.matched_section, "14.3.2.1")

    def test_resolve_fuzzy_parent_section(self):
        match = resolve_citation("NFPA 855 4.2.8.3")
        self.assertTrue(match.valid)
        self.assertIn(match.match_type, ("exact", "fuzzy", "prefix", "section_index"))

    def test_resolve_missing_returns_unavailable(self):
        match = resolve_citation("NFPA 855 18.99.99")
        self.assertFalse(match.valid)
        self.assertEqual(match.match_type, "not_found")


if __name__ == "__main__":
    unittest.main()
