import sys
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from part_visibility import views


class FakeJsonResponse:
    def __init__(self, data, status=200):
        self.data = data
        self.status_code = status
        self.headers = {}

    def __setitem__(self, key, value):
        self.headers[key] = value


class FakePermissionDenied(Exception):
    pass


class ToggleViewTests(unittest.TestCase):
    def modules_for(self, part, *, allowed=True):
        django = ModuleType("django")
        django_contrib = ModuleType("django.contrib")
        django_auth = ModuleType("django.contrib.auth")
        django_auth_decorators = ModuleType("django.contrib.auth.decorators")
        django_auth_decorators.login_required = lambda function: function
        django_core = ModuleType("django.core")
        django_core_exceptions = ModuleType("django.core.exceptions")
        django_core_exceptions.PermissionDenied = FakePermissionDenied
        django_db = ModuleType("django.db")
        django_db.transaction = SimpleNamespace(atomic=lambda: nullcontext())
        django_http = ModuleType("django.http")
        django_http.JsonResponse = FakeJsonResponse
        django_shortcuts = ModuleType("django.shortcuts")
        django_shortcuts.redirect = lambda url: SimpleNamespace(
            status_code=302, url=url
        )
        django_views = ModuleType("django.views")
        django_views_decorators = ModuleType("django.views.decorators")
        django_http_decorators = ModuleType("django.views.decorators.http")
        django_http_decorators.require_POST = lambda function: function
        django_messages = ModuleType("django.contrib.messages")
        django_messages.success = Mock()
        django_messages.error = Mock()

        class Manager:
            def select_for_update(self):
                return self

            def get(self, pk):
                if part is None:
                    raise FakePart.DoesNotExist
                self.requested_pk = pk
                return part

        class FakePart:
            class DoesNotExist(Exception):
                pass

        FakePart.objects = Manager()

        part_package = ModuleType("part")
        part_models = ModuleType("part.models")
        part_models.Part = FakePart
        users_package = ModuleType("users")
        users_permissions = ModuleType("users.permissions")
        users_permissions.check_user_permission = (
            lambda user, model, permission: allowed
        )

        return {
            "django": django,
            "django.contrib": django_contrib,
            "django.contrib.auth": django_auth,
            "django.contrib.auth.decorators": django_auth_decorators,
            "django.contrib.messages": django_messages,
            "django.core": django_core,
            "django.core.exceptions": django_core_exceptions,
            "django.db": django_db,
            "django.http": django_http,
            "django.shortcuts": django_shortcuts,
            "django.views": django_views,
            "django.views.decorators": django_views_decorators,
            "django.views.decorators.http": django_http_decorators,
            "part": part_package,
            "part.models": part_models,
            "users": users_package,
            "users.permissions": users_permissions,
        }

    def request(self, active="0"):
        return SimpleNamespace(
            user=object(),
            POST={"active": active},
            headers={"Accept": "application/json"},
        )

    def test_successful_toggle_updates_only_active_field(self) -> None:
        part = SimpleNamespace(
            pk=17,
            name="Pump Seal",
            active=True,
            locked=False,
            save=Mock(),
        )
        modules = self.modules_for(part)

        with patch.dict(sys.modules, modules):
            response = views.toggle_part_active(
                self.request("0"),
                SimpleNamespace(control_panel_url="/plugin/part-visibility/"),
                17,
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(part.active)
        self.assertFalse(response.data["active"])
        self.assertIn("hidden from the website", response.data["message"])
        part.save.assert_called_once_with(update_fields=["active"])

    def test_locked_part_is_not_changed(self) -> None:
        part = SimpleNamespace(
            pk=17,
            name="Pump Seal",
            active=True,
            locked=True,
            save=Mock(),
        )

        with patch.dict(sys.modules, self.modules_for(part)):
            response = views.toggle_part_active(
                self.request("0"),
                SimpleNamespace(control_panel_url="/plugin/part-visibility/"),
                17,
            )

        self.assertEqual(response.status_code, 409)
        self.assertTrue(part.active)
        part.save.assert_not_called()

    def test_invalid_active_value_is_rejected(self) -> None:
        part = SimpleNamespace(
            pk=17,
            name="Pump Seal",
            active=True,
            locked=False,
            save=Mock(),
        )

        with patch.dict(sys.modules, self.modules_for(part)):
            response = views.toggle_part_active(
                self.request("yes-please"),
                SimpleNamespace(control_panel_url="/plugin/part-visibility/"),
                17,
            )

        self.assertEqual(response.status_code, 400)
        self.assertTrue(part.active)
        part.save.assert_not_called()

    def test_native_change_permission_is_required(self) -> None:
        part = SimpleNamespace(
            pk=17,
            name="Pump Seal",
            active=True,
            locked=False,
            save=Mock(),
        )

        with (
            patch.dict(sys.modules, self.modules_for(part, allowed=False)),
            self.assertRaises(FakePermissionDenied),
        ):
            views.toggle_part_active(
                self.request("0"),
                SimpleNamespace(control_panel_url="/plugin/part-visibility/"),
                17,
            )

        part.save.assert_not_called()

    def test_missing_part_returns_json_404(self) -> None:
        with patch.dict(sys.modules, self.modules_for(None)):
            response = views.toggle_part_active(
                self.request("0"),
                SimpleNamespace(control_panel_url="/plugin/part-visibility/"),
                999,
            )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["error"], "Part not found.")


if __name__ == "__main__":
    unittest.main()
