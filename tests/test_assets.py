import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "src" / "part_visibility" / "templates" / "part_visibility" / "part_list.html"
SCRIPT = ROOT / "src" / "part_visibility" / "static" / "part_visibility" / "ui.js"


class AssetTests(unittest.TestCase):
    def test_template_contains_visual_filter_and_toggle_requirements(self) -> None:
        source = TEMPLATE.read_text(encoding="utf-8")

        self.assertIn('name="category"', source)
        self.assertIn('name="status"', source)
        self.assertIn('name="sort"', source)
        self.assertIn('name="page_size"', source)
        self.assertIn('<input type="hidden" name="cascade" value="0">', source)
        self.assertIn('loading="lazy"', source)
        self.assertIn("part.get_thumbnail_url", source)
        self.assertIn("part.get_image_url", source)
        self.assertIn("{% csrf_token %}", source)
        self.assertIn("data-toggle-form", source)
        self.assertIn("data-sync-form", source)
        self.assertIn("data-sync-button", source)
        self.assertIn("Sync to Website", source)
        self.assertIn("data-image-dialog", source)
        self.assertIn("width: 144px", source)
        self.assertIn("min-height: 62px", source)

    def test_browser_script_has_two_parameter_dashboard_signature(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")

        self.assertIn("renderVisibilityShortcut(target, context)", source)
        self.assertIn('link.style.maxWidth = "100%"', source)
        self.assertIn('link.style.background = "#1971c2"', source)
        self.assertIn('headers: {"Accept": "application/json"}', source)
        self.assertIn("new FormData(form)", source)
        self.assertIn("navigator.sendBeacon", source)
        self.assertIn('window.addEventListener("pagehide"', source)
        self.assertIn("markWebsiteSyncNeeded()", source)
        self.assertIn("aria-pressed", source)
        self.assertNotIn("replaceChildren", source)


if __name__ == "__main__":
    unittest.main()
