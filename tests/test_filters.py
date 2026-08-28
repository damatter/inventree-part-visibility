import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from part_visibility.views import PAGE_SIZES, SORT_OPTIONS, PartListFilters


class PartListFilterTests(unittest.TestCase):
    def test_defaults_are_safe_and_predictable(self) -> None:
        filters = PartListFilters.from_mapping({})

        self.assertEqual(filters.query, "")
        self.assertIsNone(filters.category_id)
        self.assertTrue(filters.cascade)
        self.assertEqual(filters.status, "all")
        self.assertEqual(filters.sort, "name")
        self.assertEqual(filters.page_size, 50)
        self.assertEqual(filters.page, 1)

    def test_valid_values_are_preserved(self) -> None:
        filters = PartListFilters.from_mapping(
            {
                "q": "  pump seal  ",
                "category": "42",
                "cascade": "0",
                "status": "inactive",
                "sort": "-category",
                "page_size": "100",
                "page": "3",
            }
        )

        self.assertEqual(filters.query, "pump seal")
        self.assertEqual(filters.category_id, 42)
        self.assertFalse(filters.cascade)
        self.assertEqual(filters.status, "inactive")
        self.assertEqual(filters.sort, "-category")
        self.assertEqual(filters.page_size, 100)
        self.assertEqual(filters.page, 3)

    def test_invalid_values_fall_back_without_raising(self) -> None:
        filters = PartListFilters.from_mapping(
            {
                "category": "-5",
                "status": "deleted",
                "sort": "DROP TABLE",
                "page_size": "5000",
                "page": "zero",
            }
        )

        self.assertIsNone(filters.category_id)
        self.assertEqual(filters.status, "all")
        self.assertEqual(filters.sort, "name")
        self.assertEqual(filters.page_size, 50)
        self.assertEqual(filters.page, 1)

    def test_query_is_limited_to_200_characters(self) -> None:
        filters = PartListFilters.from_mapping({"q": "x" * 300})
        self.assertEqual(len(filters.query), 200)

    def test_normalized_query_string_carries_page_state(self) -> None:
        filters = PartListFilters.from_mapping(
            {"q": "A&B", "category": "3", "status": "active", "page": "4"}
        )

        query = filters.query_string()
        self.assertIn("q=A%26B", query)
        self.assertIn("category=3", query)
        self.assertIn("status=active", query)
        self.assertIn("page=4", query)
        self.assertNotIn("page=", filters.query_string(include_page=False))

    def test_sort_and_page_size_options_cover_the_promised_controls(self) -> None:
        self.assertEqual(PAGE_SIZES, (25, 50, 100))
        self.assertTrue(
            {"name", "ipn", "category", "revision", "shown", "hidden", "newest"}
            <= set(SORT_OPTIONS)
        )


if __name__ == "__main__":
    unittest.main()
