import unittest

from text_normalize import normalize_to_list, normalize_to_string, split_text_to_list


class NormalizeToListTests(unittest.TestCase):
    def test_single_string_not_split_by_character(self):
        text = "Consider the specific fire protection requirements"
        result = normalize_to_list(text)
        self.assertEqual(result, [text])
        self.assertNotEqual(len(result), len(text))

    def test_string_array(self):
        result = normalize_to_list(["item1", "item2"])
        self.assertEqual(result, ["item1", "item2"])

    def test_semicolon_split(self):
        result = normalize_to_list("First item; Second item")
        self.assertEqual(result, ["First item", "Second item"])

    def test_newline_split(self):
        result = normalize_to_list("First item\nSecond item")
        self.assertEqual(result, ["First item", "Second item"])

    def test_numbered_list_split(self):
        result = normalize_to_list("1. First\n2. Second")
        self.assertEqual(result, ["First", "Second"])

    def test_none_and_empty(self):
        self.assertEqual(normalize_to_list(None), [])
        self.assertEqual(normalize_to_list(""), [])
        self.assertEqual(normalize_to_list([]), [])

    def test_llm_string_mistaken_for_iterable_chars(self):
        """Simulates the bug: iterating a string in a list comprehension."""
        bad = [str(x).strip() for x in "Consider the specific fire protection requirements" if str(x).strip()]
        self.assertGreater(len(bad), 10)
        fixed = normalize_to_list("Consider the specific fire protection requirements")
        self.assertEqual(len(fixed), 1)


class NormalizeToStringTests(unittest.TestCase):
    def test_string_passthrough(self):
        self.assertEqual(normalize_to_string("Engineer note text"), "Engineer note text")

    def test_list_joined(self):
        self.assertEqual(normalize_to_string(["Note one", "Note two"]), "Note one Note two")


if __name__ == "__main__":
    unittest.main()
