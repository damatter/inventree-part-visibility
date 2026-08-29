import importlib
import json
import os
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

views = importlib.import_module("part_visibility.views")


class FakeJsonResponse:
    def __init__(self, data, status=200):
        self.data = data
        self.status_code = status
        self.headers = {}

    def __setitem__(self, key, value):
        self.headers[key] = value


class FakePermissionDenied(Exception):
    pass


class SyncViewTests(unittest.TestCase):
    def modules_for(self, client, cache, *, allowed=True):
        django = ModuleType("django")
        django_contrib = ModuleType("django.contrib")
        django_auth = ModuleType("django.contrib.auth")
        django_auth_decorators = ModuleType("django.contrib.auth.decorators")
        django_auth_decorators.login_required = lambda function: function
        django_messages = ModuleType("django.contrib.messages")
        django_messages.success = Mock()
        django_messages.error = Mock()
        django_core = ModuleType("django.core")
        django_core_cache = ModuleType("django.core.cache")
        django_core_cache.cache = cache
        django_core_exceptions = ModuleType("django.core.exceptions")
        django_core_exceptions.PermissionDenied = FakePermissionDenied
        django_http = ModuleType("django.http")
        django_http.JsonResponse = FakeJsonResponse
        django_shortcuts = ModuleType("django.shortcuts")
        django_shortcuts.redirect = lambda url: SimpleNamespace(
            status_code=302,
            url=url,
        )
        django_utils = ModuleType("django.utils")
        django_timezone = ModuleType("django.utils.timezone")
        django_timezone.now = lambda: datetime(2026, 8, 28, 20, 0, tzinfo=UTC)
        django_utils.timezone = django_timezone
        django_views = ModuleType("django.views")
        django_views_decorators = ModuleType("django.views.decorators")
        django_http_decorators = ModuleType("django.views.decorators.http")
        django_http_decorators.require_POST = lambda function: function

        part_package = ModuleType("part")
        part_models = ModuleType("part.models")
        part_models.Part = type("Part", (), {})
        users_package = ModuleType("users")
        users_permissions = ModuleType("users.permissions")
        users_permissions.check_user_permission = (
            lambda user, model, permission: allowed
        )

        boto3 = ModuleType("boto3")
        boto3.client = Mock(return_value=client)
        botocore = ModuleType("botocore")
        botocore_config = ModuleType("botocore.config")
        botocore_config.Config = lambda **kwargs: SimpleNamespace(**kwargs)

        return {
            "django": django,
            "django.contrib": django_contrib,
            "django.contrib.auth": django_auth,
            "django.contrib.auth.decorators": django_auth_decorators,
            "django.contrib.messages": django_messages,
            "django.core": django_core,
            "django.core.cache": django_core_cache,
            "django.core.exceptions": django_core_exceptions,
            "django.http": django_http,
            "django.shortcuts": django_shortcuts,
            "django.utils": django_utils,
            "django.utils.timezone": django_timezone,
            "django.views": django_views,
            "django.views.decorators": django_views_decorators,
            "django.views.decorators.http": django_http_decorators,
            "part": part_package,
            "part.models": part_models,
            "users": users_package,
            "users.permissions": users_permissions,
            "boto3": boto3,
            "botocore": botocore,
            "botocore.config": botocore_config,
        }

    @staticmethod
    def request():
        return SimpleNamespace(
            user=object(),
            POST={},
            headers={"Accept": "application/json"},
        )

    @staticmethod
    def plugin():
        return SimpleNamespace(
            SLUG="part-visibility",
            VERSION="0.2.0",
            control_panel_url="/plugin/part-visibility/",
        )

    def test_success_queues_async_lambda_invocation(self) -> None:
        client = SimpleNamespace(invoke=Mock(return_value={"StatusCode": 202}))
        cache = SimpleNamespace(add=Mock(return_value=True), delete=Mock())
        modules = self.modules_for(client, cache)
        target = (
            "arn:aws:lambda:ca-central-1:123456789012:"
            "function:dicor-catalog-sync"
        )

        with (
            patch.dict(sys.modules, modules),
            patch.dict(
                os.environ,
                {
                    "WEBSITE_SYNC_LAMBDA_ARN": target,
                    "AWS_DEFAULT_REGION": "ca-central-1",
                },
                clear=False,
            ),
            patch.object(views.uuid, "uuid4", return_value=SimpleNamespace(hex="abc123")),
        ):
            response = views.request_website_sync(self.request(), self.plugin())

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["status"], "queued")
        self.assertEqual(response.data["request_id"], "abc123")
        cache.add.assert_called_once_with(
            "part-visibility:website-sync-cooldown",
            "abc123",
            timeout=60,
        )

        call = client.invoke.call_args.kwargs
        self.assertEqual(call["FunctionName"], target)
        self.assertEqual(call["InvocationType"], "Event")
        event = json.loads(call["Payload"])
        self.assertEqual(event["source"], "inventree-part-visibility")
        self.assertEqual(event["action"], "sync-website")
        self.assertEqual(event["requestId"], "abc123")
        self.assertEqual(event["pluginVersion"], "0.2.0")

        boto3 = modules["boto3"]
        boto3.client.assert_called_once()
        self.assertEqual(boto3.client.call_args.args, ("lambda",))
        self.assertEqual(
            boto3.client.call_args.kwargs["region_name"],
            "ca-central-1",
        )

    def test_missing_function_configuration_is_rejected(self) -> None:
        client = SimpleNamespace(invoke=Mock())
        cache = SimpleNamespace(add=Mock(return_value=True), delete=Mock())

        with (
            patch.dict(sys.modules, self.modules_for(client, cache)),
            patch.dict(os.environ, {"WEBSITE_SYNC_LAMBDA_ARN": ""}, clear=False),
        ):
            response = views.request_website_sync(self.request(), self.plugin())

        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.data["error"])
        client.invoke.assert_not_called()
        cache.add.assert_not_called()

    def test_duplicate_request_is_rate_limited(self) -> None:
        client = SimpleNamespace(invoke=Mock())
        cache = SimpleNamespace(add=Mock(return_value=False), delete=Mock())

        with (
            patch.dict(sys.modules, self.modules_for(client, cache)),
            patch.dict(
                os.environ,
                {"WEBSITE_SYNC_LAMBDA_ARN": "dicor-catalog-sync"},
                clear=False,
            ),
        ):
            response = views.request_website_sync(self.request(), self.plugin())

        self.assertEqual(response.status_code, 429)
        client.invoke.assert_not_called()

    def test_aws_failure_releases_cooldown_without_leaking_details(self) -> None:
        client = SimpleNamespace(
            invoke=Mock(side_effect=RuntimeError("secret diagnostic"))
        )
        cache = SimpleNamespace(add=Mock(return_value=True), delete=Mock())

        with (
            patch.dict(sys.modules, self.modules_for(client, cache)),
            patch.dict(
                os.environ,
                {"WEBSITE_SYNC_LAMBDA_ARN": "dicor-catalog-sync"},
                clear=False,
            ),
            self.assertLogs("part_visibility.views", level="ERROR"),
        ):
            response = views.request_website_sync(self.request(), self.plugin())

        self.assertEqual(response.status_code, 502)
        self.assertNotIn("secret diagnostic", response.data["error"])
        cache.delete.assert_called_once_with(
            "part-visibility:website-sync-cooldown"
        )

    def test_part_change_permission_is_required(self) -> None:
        client = SimpleNamespace(invoke=Mock())
        cache = SimpleNamespace(add=Mock(return_value=True), delete=Mock())
        modules = self.modules_for(client, cache, allowed=False)

        with (
            patch.dict(sys.modules, modules),
            patch.dict(
                os.environ,
                {"WEBSITE_SYNC_LAMBDA_ARN": "dicor-catalog-sync"},
                clear=False,
            ),
            self.assertRaises(FakePermissionDenied),
        ):
            views.request_website_sync(self.request(), self.plugin())

        client.invoke.assert_not_called()


if __name__ == "__main__":
    unittest.main()
