import unittest

from scraper import get_path, map_api_item


class PathTests(unittest.TestCase):
    def test_nested_dict(self):
        self.assertEqual(get_path({"data": {"items": [1, 2]}}, "data.items"), [1, 2])

    def test_array_index(self):
        self.assertEqual(get_path({"items": [{"id": 7}]}, "items.0.id"), 7)

    def test_missing_path(self):
        self.assertIsNone(get_path({"a": 1}, "a.b"))

    def test_map_fields(self):
        self.assertEqual(
            map_api_item({"id": 3, "title": {"rendered": "Test"}},
                         {"id": "id", "title": "title.rendered"}),
            {"id": 3, "title": "Test"},
        )


if __name__ == "__main__":
    unittest.main()
