"""Server-rendered views for Part Visibility."""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass, replace
from pathlib import Path
from urllib.parse import urlencode

logger = logging.getLogger(__name__)

WEBSITE_SYNC_FUNCTION_ENV = "WEBSITE_SYNC_LAMBDA_ARN"
WEBSITE_SYNC_COOLDOWN_SECONDS = 60

SORT_OPTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "name": ("Name A-Z", ("name", "IPN", "pk")),
    "-name": ("Name Z-A", ("-name", "-IPN", "-pk")),
    "ipn": ("IPN A-Z", ("IPN", "name", "pk")),
    "-ipn": ("IPN Z-A", ("-IPN", "name", "pk")),
    "category": ("Category A-Z", ("category__pathstring", "name", "pk")),
    "-category": ("Category Z-A", ("-category__pathstring", "name", "pk")),
    "revision": ("Revision A-Z", ("revision", "name", "pk")),
    "-revision": ("Revision Z-A", ("-revision", "name", "pk")),
    "shown": ("Shown first", ("-active", "name", "pk")),
    "hidden": ("Hidden first", ("active", "name", "pk")),
    "newest": ("Newest first", ("-creation_date", "-pk")),
    "oldest": ("Oldest first", ("creation_date", "pk")),
}

STATUS_OPTIONS = {
    "all": "All parts",
    "active": "Shown on website",
    "inactive": "Hidden from website",
}

PAGE_SIZES = (25, 50, 100)


def _positive_int(value: object, default: int | None = None) -> int | None:
    try:
        result = int(str(value))
    except (TypeError, ValueError):
        return default
    return result if result > 0 else default


def _truthy(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    return str(value).strip().casefold() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class PartListFilters:
    """Validated browser filter state."""

    query: str = ""
    category_id: int | None = None
    cascade: bool = True
    status: str = "all"
    sort: str = "name"
    page_size: int = 50
    page: int = 1

    @classmethod
    def from_mapping(cls, values) -> PartListFilters:
        """Build safe filter state from request query parameters."""

        query = str(values.get("q", "") or "").strip()[:200]
        category_id = _positive_int(values.get("category"))
        cascade = _truthy(values.get("cascade"), default=True)
        status = str(values.get("status", "all") or "all")
        if status not in STATUS_OPTIONS:
            status = "all"
        sort = str(values.get("sort", "name") or "name")
        if sort not in SORT_OPTIONS:
            sort = "name"
        page_size = _positive_int(values.get("page_size"), 50) or 50
        if page_size not in PAGE_SIZES:
            page_size = 50
        page = _positive_int(values.get("page"), 1) or 1
        return cls(
            query=query,
            category_id=category_id,
            cascade=cascade,
            status=status,
            sort=sort,
            page_size=page_size,
            page=page,
        )

    def query_string(self, *, include_page: bool = True) -> str:
        """Return a normalized query string suitable for links and redirects."""

        values: list[tuple[str, object]] = [
            ("q", self.query),
            ("category", self.category_id or ""),
            ("cascade", "1" if self.cascade else "0"),
            ("status", self.status),
            ("sort", self.sort),
            ("page_size", self.page_size),
        ]
        if include_page:
            values.append(("page", self.page))
        return urlencode(values)


def _accepts_json(request) -> bool:
    return "application/json" in str(
        getattr(request, "headers", {}).get("Accept", "")
    ).casefold()


def _can_access_parts(user, permission: str) -> bool:
    """Use the same model/role permission bridge as the native API."""

    from part.models import Part
    from users.permissions import check_user_permission

    return check_user_permission(user, Part, permission)


def _redirect_url(base_url: str, query: str) -> str:
    return f"{base_url}?{query}" if query else base_url


def _part_summary(parts):
    """Count matching parts without colliding with the Part.active field."""

    from django.db.models import Count, Q

    return parts.aggregate(
        total_count=Count("pk"),
        active_count=Count("pk", filter=Q(active=True)),
        inactive_count=Count("pk", filter=Q(active=False)),
    )


def _website_sync_function() -> str:
    """Return the configured Lambda function name or ARN."""

    return os.environ.get(WEBSITE_SYNC_FUNCTION_ENV, "").strip()


def _website_sync_region() -> str:
    """Use the normal AWS region variables, with the deployed region as fallback."""

    return (
        os.environ.get("AWS_REGION", "").strip()
        or os.environ.get("AWS_DEFAULT_REGION", "").strip()
        or "ca-central-1"
    )


def ui_script(request):
    """Serve the small UI module directly from the installed package."""

    from django.http import HttpResponse

    del request
    script_path = Path(__file__).parent / "static" / "part_visibility" / "ui.js"
    response = HttpResponse(
        script_path.read_text(encoding="utf-8"),
        content_type="text/javascript; charset=utf-8",
    )
    response["Cache-Control"] = "no-cache"
    return response


def part_list(request, plugin):
    """Show all accessible parts with category filters and visual toggles."""

    from django.contrib.auth.decorators import login_required
    from django.core.exceptions import PermissionDenied
    from django.core.paginator import Paginator
    from django.db.models import Q
    from django.shortcuts import render

    @login_required
    def authenticated_view(request):
        if not _can_access_parts(request.user, "view"):
            raise PermissionDenied("You do not have permission to view parts.")

        from part.models import Part, PartCategory

        filters = PartListFilters.from_mapping(request.GET)
        selected_category = None
        if filters.category_id is not None:
            selected_category = PartCategory.objects.filter(
                pk=filters.category_id
            ).first()
            if selected_category is None:
                filters = replace(filters, category_id=None)

        parts = Part.objects.select_related("category").all()

        if filters.query:
            search = filters.query
            parts = parts.filter(
                Q(name__icontains=search)
                | Q(IPN__icontains=search)
                | Q(description__icontains=search)
                | Q(revision__icontains=search)
                | Q(keywords__icontains=search)
                | Q(category__name__icontains=search)
                | Q(category__pathstring__icontains=search)
            ).distinct()

        if selected_category is not None:
            if filters.cascade:
                category_ids = selected_category.get_descendants(
                    include_self=True
                ).values_list("pk", flat=True)
                parts = parts.filter(category_id__in=category_ids)
            else:
                parts = parts.filter(category=selected_category)

        if filters.status == "active":
            parts = parts.filter(active=True)
        elif filters.status == "inactive":
            parts = parts.filter(active=False)

        summary = _part_summary(parts)
        parts = parts.order_by(*SORT_OPTIONS[filters.sort][1])

        paginator = Paginator(parts, filters.page_size)
        page_obj = paginator.get_page(filters.page)
        filters = replace(filters, page=page_obj.number)
        page_links = [
            {
                "ellipsis": str(value) == str(paginator.ELLIPSIS),
                "number": value,
            }
            for value in paginator.get_elided_page_range(
                page_obj.number, on_each_side=2
            )
        ]

        categories = [
            {
                "pk": category.pk,
                "label": category.pathstring or category.name,
            }
            for category in PartCategory.objects.all().order_by("tree_id", "lft")
        ]

        context = {
            "plugin_title": plugin.TITLE,
            "plugin_version": plugin.VERSION,
            "control_panel_url": plugin.control_panel_url,
            "website_sync_url": plugin.website_sync_url,
            "ui_script_url": plugin.ui_script_url,
            "parts": page_obj.object_list,
            "page_obj": page_obj,
            "page_links": page_links,
            "page_query": filters.query_string(include_page=False),
            "return_query": filters.query_string(include_page=True),
            "filters": filters,
            "categories": categories,
            "sort_options": [
                {"value": value, "label": details[0]}
                for value, details in SORT_OPTIONS.items()
            ],
            "status_options": [
                {"value": value, "label": label}
                for value, label in STATUS_OPTIONS.items()
            ],
            "page_sizes": PAGE_SIZES,
            "summary": summary,
            "can_change_parts": _can_access_parts(request.user, "change"),
            "website_sync_configured": bool(_website_sync_function()),
        }
        response = render(
            request,
            "part_visibility/part_list.html",
            context,
        )
        response["Cache-Control"] = "no-store"
        return response

    return authenticated_view(request)


def request_website_sync(request, plugin):
    """Queue the configured catalog Lambda without waiting for the export."""

    from django.contrib import messages
    from django.contrib.auth.decorators import login_required
    from django.core.cache import cache
    from django.core.exceptions import PermissionDenied
    from django.http import JsonResponse
    from django.shortcuts import redirect
    from django.utils import timezone
    from django.views.decorators.http import require_POST

    def reply(message: str, *, status: int, success: bool):
        if _accepts_json(request):
            key = "message" if success else "error"
            response = JsonResponse({key: message}, status=status)
            response["Cache-Control"] = "no-store"
            return response

        if success:
            messages.success(request, message)
        else:
            messages.error(request, message)
        filters = PartListFilters.from_mapping(request.POST)
        return redirect(_redirect_url(plugin.control_panel_url, filters.query_string()))

    @login_required
    @require_POST
    def authenticated_view(request):
        if not _can_access_parts(request.user, "change"):
            raise PermissionDenied("You do not have permission to publish parts.")

        function_name = _website_sync_function()
        if not function_name:
            return reply(
                "Website sync is not configured on the InvenTree server.",
                status=503,
                success=False,
            )

        request_id = uuid.uuid4().hex
        cooldown_key = f"{plugin.SLUG}:website-sync-cooldown"
        if not cache.add(
            cooldown_key,
            request_id,
            timeout=WEBSITE_SYNC_COOLDOWN_SECONDS,
        ):
            return reply(
                "A website sync was already requested recently. Please wait a minute.",
                status=429,
                success=False,
            )

        event = {
            "source": "inventree-part-visibility",
            "action": "sync-website",
            "requestId": request_id,
            "requestedAt": timezone.now().isoformat(),
            "pluginVersion": plugin.VERSION,
        }

        try:
            import boto3
            from botocore.config import Config

            client = boto3.client(
                "lambda",
                region_name=_website_sync_region(),
                config=Config(
                    connect_timeout=3,
                    read_timeout=10,
                    retries={"max_attempts": 2, "mode": "standard"},
                ),
            )
            result = client.invoke(
                FunctionName=function_name,
                InvocationType="Event",
                Payload=json.dumps(event, separators=(",", ":")).encode("utf-8"),
            )
        except Exception:
            cache.delete(cooldown_key)
            logger.exception("Could not queue the website catalog Lambda")
            return reply(
                "The website sync could not be queued. Check the InvenTree server logs.",
                status=502,
                success=False,
            )

        if int(result.get("StatusCode", 0)) != 202:
            cache.delete(cooldown_key)
            logger.error(
                "Lambda did not accept asynchronous website sync: status=%s",
                result.get("StatusCode"),
            )
            return reply(
                "AWS did not accept the website sync request.",
                status=502,
                success=False,
            )

        message = (
            "Website sync queued. The catalog and CloudFront cache should update shortly."
        )
        if _accepts_json(request):
            response = JsonResponse(
                {
                    "message": message,
                    "status": "queued",
                    "request_id": request_id,
                    "cooldown_seconds": WEBSITE_SYNC_COOLDOWN_SECONDS,
                },
                status=202,
            )
            response["Cache-Control"] = "no-store"
            return response

        messages.success(request, message)
        filters = PartListFilters.from_mapping(request.POST)
        return redirect(_redirect_url(plugin.control_panel_url, filters.query_string()))

    return authenticated_view(request)


def toggle_part_active(request, plugin, part_id: int):
    """Update one unlocked part's native Active flag."""

    from django.contrib import messages
    from django.contrib.auth.decorators import login_required
    from django.core.exceptions import PermissionDenied
    from django.db import transaction
    from django.http import JsonResponse
    from django.shortcuts import redirect
    from django.views.decorators.http import require_POST

    @login_required
    @require_POST
    def authenticated_view(request):
        if not _can_access_parts(request.user, "change"):
            raise PermissionDenied("You do not have permission to change parts.")

        desired = str(request.POST.get("active", ""))
        if desired not in {"0", "1"}:
            message = "Choose whether the part should be shown or hidden."
            if _accepts_json(request):
                return JsonResponse({"error": message}, status=400)
            messages.error(request, message)
            return redirect(plugin.control_panel_url)

        from part.models import Part

        with transaction.atomic():
            try:
                part = Part.objects.select_for_update().get(pk=part_id)
            except Part.DoesNotExist as error:
                if _accepts_json(request):
                    return JsonResponse({"error": "Part not found."}, status=404)
                raise PermissionDenied("The selected part no longer exists.") from error

            if part.locked:
                message = "This part is locked in InvenTree and cannot be changed."
                if _accepts_json(request):
                    return JsonResponse({"error": message}, status=409)
                messages.error(request, message)
                return redirect(
                    _redirect_url(
                        plugin.control_panel_url,
                        PartListFilters.from_mapping(request.POST).query_string(),
                    )
                )

            part.active = desired == "1"
            part.save(update_fields=["active"])

        state = "shown on the website" if part.active else "hidden from the website"
        message = f"{part.name} is now {state}."
        if _accepts_json(request):
            response = JsonResponse(
                {
                    "part_id": part.pk,
                    "active": part.active,
                    "message": message,
                }
            )
            response["Cache-Control"] = "no-store"
            return response

        messages.success(request, message)
        filters = PartListFilters.from_mapping(request.POST)
        return redirect(_redirect_url(plugin.control_panel_url, filters.query_string()))

    return authenticated_view(request)
