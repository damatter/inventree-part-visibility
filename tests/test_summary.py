import importlib
import importlib.util
import subprocess
import sys
import textwrap
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

views = importlib.import_module("part_visibility.views")


class PartSummaryTests(unittest.TestCase):
    def test_summary_aliases_do_not_shadow_the_active_model_field(self) -> None:
        django = ModuleType("django")
        django_db = ModuleType("django.db")
        django_models = ModuleType("django.db.models")

        def count(field, *, filter=None):
            return SimpleNamespace(field=field, filter=filter)

        def query(**lookups):
            return lookups

        django_models.Count = count
        django_models.Q = query

        class Parts:
            def aggregate(self, **aliases):
                self.aliases = aliases
                return {key: index for index, key in enumerate(aliases, start=1)}

        parts = Parts()
        with patch.dict(
            sys.modules,
            {
                "django": django,
                "django.db": django_db,
                "django.db.models": django_models,
            },
        ):
            summary = views._part_summary(parts)

        self.assertEqual(
            set(parts.aliases), {"total_count", "active_count", "inactive_count"}
        )
        self.assertNotIn("active", parts.aliases)
        self.assertEqual(parts.aliases["active_count"].filter, {"active": True})
        self.assertEqual(parts.aliases["inactive_count"].filter, {"active": False})
        self.assertEqual(summary["total_count"], 1)

    @unittest.skipUnless(
        importlib.util.find_spec("django"),
        "Django is installed by the development extra",
    )
    def test_summary_executes_on_real_django_queryset(self) -> None:
        script = textwrap.dedent(
            f"""
            import sys
            sys.path.insert(0, {str(ROOT / 'src')!r})

            from django.conf import settings
            settings.configure(
                DATABASES={{
                    "default": {{
                        "ENGINE": "django.db.backends.sqlite3",
                        "NAME": ":memory:",
                    }}
                }},
                INSTALLED_APPS=[],
                SECRET_KEY="part-visibility-test",
            )

            import django
            django.setup()

            from django.core.exceptions import FieldError
            from django.db import connection, models
            from django.db.models import Count, Q
            from part_visibility.views import _part_summary

            class Part(models.Model):
                active = models.BooleanField(default=True)

                class Meta:
                    app_label = "part_visibility_tests"

            with connection.schema_editor() as editor:
                editor.create_model(Part)

            Part.objects.bulk_create([
                Part(active=True),
                Part(active=True),
                Part(active=False),
            ])

            try:
                Part.objects.aggregate(
                    total=Count("pk"),
                    active=Count("pk", filter=Q(active=True)),
                    inactive=Count("pk", filter=Q(active=False)),
                )
            except FieldError as error:
                assert "'active' is an aggregate" in str(error), error
            else:
                raise AssertionError("The reported alias collision was not reproduced")

            result = _part_summary(Part.objects.all())
            assert result == {{
                "total_count": 3,
                "active_count": 2,
                "inactive_count": 1,
            }}, result
            """
        )

        result = subprocess.run(
            [sys.executable, "-c", script],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
