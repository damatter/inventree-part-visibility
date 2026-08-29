"""InvenTree plugin entry point."""

from plugin import InvenTreePlugin
from plugin.mixins import UrlsMixin, UserInterfaceMixin


class PartVisibilityPlugin(UrlsMixin, UserInterfaceMixin, InvenTreePlugin):
    """Provide a visual manager for the native Part active flag."""

    NAME = "PartVisibility"
    SLUG = "part-visibility"
    TITLE = "Part Visibility"
    DESCRIPTION = "Visual website visibility manager for InvenTree parts"
    VERSION = "0.2.0"
    AUTHOR = "Matt Dick"
    MIN_VERSION = "1.3.2"
    MAX_VERSION = "1.3.99"
    LICENSE = "MIT"

    @property
    def control_panel_url(self) -> str:
        """Return the plugin page as a root-relative browser address."""

        return f"/{self.base_url.lstrip('/')}"

    @property
    def ui_script_url(self) -> str:
        """Return the browser module served directly by this plugin."""

        return f"{self.control_panel_url}ui.js?v={self.VERSION}"

    @property
    def website_sync_url(self) -> str:
        """Return the server-side manual catalog sync address."""

        return f"{self.control_panel_url}sync/"

    def ui_source(self, function_name: str) -> str:
        """Return an InvenTree remote-component source with cache busting."""

        return f"{self.control_panel_url}ui.js:{function_name}?v={self.VERSION}"

    def setup_urls(self):
        """Expose the visual manager and its small browser helper."""

        from django.urls import path
        from InvenTree.permissions import auth_exempt

        return [
            path("ui.js", auth_exempt(self.ui_script_view), name="ui-script"),
            path("sync/", self.website_sync_view, name="website-sync"),
            path(
                "part/<int:part_id>/active/",
                self.toggle_part_active_view,
                name="toggle-part-active",
            ),
            path("", self.part_list_view, name="part-list"),
        ]

    def part_list_view(self, request):
        """Render the filterable part list."""

        from .views import part_list

        return part_list(request, self)

    def toggle_part_active_view(self, request, part_id: int):
        """Change one part's native active flag."""

        from .views import toggle_part_active

        return toggle_part_active(request, self, part_id)

    def website_sync_view(self, request):
        """Queue the configured website catalog Lambda."""

        from .views import request_website_sync

        return request_website_sync(request, self)

    def ui_script_view(self, request):
        """Serve the browser helper without relying on collectstatic."""

        from .views import ui_script

        return ui_script(request)

    def get_ui_navigation_items(self, request, context, **kwargs):
        """Avoid the SPA-only top navigation path for this server-rendered page."""

        del request, context, kwargs
        return []

    def get_ui_spotlight_actions(self, request, context, **kwargs):
        """Provide a Website Parts command in InvenTree search."""

        del request, context, kwargs
        return [
            {
                "key": "open-website-parts",
                "title": "Website Parts",
                "description": "Review part photos and change website visibility",
                "icon": "ti:eye",
                "source": self.ui_source("openPartVisibility"),
            }
        ]

    def get_ui_dashboard_items(self, request, context, **kwargs):
        """Offer an optional Website Parts dashboard shortcut."""

        del request, context, kwargs
        return [
            {
                "key": "website-parts-shortcut",
                "title": "Website Parts",
                "description": "Review website visibility with large part photos",
                "source": self.ui_source("renderVisibilityShortcut"),
                "options": {"width": 3, "height": 2},
            }
        ]
