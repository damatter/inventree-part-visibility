import importlib
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


class FakeInvenTreePlugin:
    slug = "part-visibility"


class FakeUrlsMixin:
    base_url = "plugin/part-visibility/"


class FakeUserInterfaceMixin:
    pass


def import_plugin_module():
    plugin_package = ModuleType("plugin")
    plugin_package.InvenTreePlugin = FakeInvenTreePlugin
    mixins_module = ModuleType("plugin.mixins")
    mixins_module.UrlsMixin = FakeUrlsMixin
    mixins_module.UserInterfaceMixin = FakeUserInterfaceMixin

    with patch.dict(
        sys.modules,
        {"plugin": plugin_package, "plugin.mixins": mixins_module},
    ):
        sys.modules.pop("part_visibility.plugin", None)
        return importlib.import_module("part_visibility.plugin")


class PluginTests(unittest.TestCase):
    def test_metadata_and_version_range(self) -> None:
        module = import_plugin_module()
        plugin = module.PartVisibilityPlugin()

        self.assertEqual(plugin.NAME, "PartVisibility")
        self.assertEqual(plugin.SLUG, "part-visibility")
        self.assertEqual(plugin.VERSION, "0.2.0")
        self.assertEqual(plugin.AUTHOR, "Matt Dick")
        self.assertEqual(plugin.MIN_VERSION, "1.3.2")
        self.assertEqual(plugin.MAX_VERSION, "1.3.99")
        self.assertEqual(plugin.control_panel_url, "/plugin/part-visibility/")
        self.assertEqual(
            plugin.website_sync_url,
            "/plugin/part-visibility/sync/",
        )

    def test_urls_include_list_toggle_and_public_script(self) -> None:
        module = import_plugin_module()
        plugin = module.PartVisibilityPlugin()

        django_package = ModuleType("django")
        django_urls = ModuleType("django.urls")
        inventree_package = ModuleType("InvenTree")
        inventree_permissions = ModuleType("InvenTree.permissions")

        def path(route, callback, name):
            return SimpleNamespace(route=route, callback=callback, name=name)

        def auth_exempt(callback):
            def wrapped(*args, **kwargs):
                return callback(*args, **kwargs)

            wrapped.auth_exempt = True
            return wrapped

        django_urls.path = path
        inventree_permissions.auth_exempt = auth_exempt

        with patch.dict(
            sys.modules,
            {
                "django": django_package,
                "django.urls": django_urls,
                "InvenTree": inventree_package,
                "InvenTree.permissions": inventree_permissions,
            },
        ):
            routes = plugin.setup_urls()

        self.assertEqual(
            [route.name for route in routes],
            ["ui-script", "website-sync", "toggle-part-active", "part-list"],
        )
        self.assertTrue(routes[0].callback.auth_exempt)

    def test_shortcuts_point_to_plugin_owned_resources(self) -> None:
        module = import_plugin_module()
        plugin = module.PartVisibilityPlugin()

        spotlight = plugin.get_ui_spotlight_actions(object(), {})[0]
        dashboard = plugin.get_ui_dashboard_items(object(), {})[0]

        self.assertEqual(spotlight["title"], "Website Parts")
        self.assertEqual(
            spotlight["source"],
            "/plugin/part-visibility/ui.js:openPartVisibility?v=0.2.0",
        )
        self.assertEqual(dashboard["title"], "Website Parts")
        self.assertEqual(dashboard["options"], {"width": 3, "height": 2})
        self.assertEqual(
            dashboard["source"],
            "/plugin/part-visibility/ui.js:renderVisibilityShortcut?v=0.2.0",
        )
        self.assertEqual(plugin.get_ui_navigation_items(object(), {}), [])


if __name__ == "__main__":
    unittest.main()
