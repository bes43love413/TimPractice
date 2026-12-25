"""Aggregate curator reports; never expose individual applications or review authors."""
import csv
from collections import Counter
from io import StringIO
from unicodedata import normalize

from django.db.models import Count
from django.http import HttpResponse
from rest_framework import serializers
from rest_framework.response import Response

from .metrics import share_percent
from .models import Application, Review
from .roles import IsCurator
from .workflow_views import PrivateWorkflowView


def distribution(counts, choices, total):
    rows = [
        {"status": value, "label": str(label), "count": counts.get(value, 0),
         "percent": share_percent(counts.get(value, 0), total)}
        for value, label in choices
    ]
    other = total - sum(row["count"] for row in rows)
    if other:
        rows.append({"status": "other", "label": "Другие статусы", "count": other,
                     "percent": share_percent(other, total)})
    return rows


def analytics_snapshot():
    # Group once by both fields: total, statuses and directions describe the same
    # current application records, including applications to subsequently hidden places.
    status_counts = Counter()
    direction_counts = Counter()
    direction_names = {}
    groups = Application.objects.values("status", "placement__direction").annotate(n=Count("pk")).order_by()
    for group in groups:
        count = group["n"]
        status_counts[group["status"]] += count
        name = " ".join(normalize("NFC", group["placement__direction"] or "").split())
        key = name.casefold() if name else None
        direction_counts[key] += count
        # Keep a deterministic, readable label when spelling differs only by case.
        if key not in direction_names or (name and name < direction_names[key]):
            direction_names[key] = name
    total = sum(status_counts.values())
    directions = [
        {"direction": direction_names[key] or None, "count": count, "percent": share_percent(count, total)}
        for key, count in direction_counts.items()
    ]
    directions.sort(key=lambda row: (-row["count"], row["direction"] is None,
                                     (row["direction"] or "").casefold(), row["direction"] or ""))
    review_counts = Counter({
        row["status"]: row["n"]
        for row in Review.objects.values("status").annotate(n=Count("pk")).order_by()
    })
    review_total = sum(review_counts.values())
    return {
        "scope": "all",
        "application_count": total,
        "completed_count": status_counts.get(Application.Status.COMPLETED, 0),
        "statuses": distribution(status_counts, Application.Status.choices, total),
        "directions": directions,
        "review_count": review_total,
        "review_statuses": distribution(review_counts, Review.Status.choices, review_total),
    }


def csv_cell(value):
    # A quoted CSV cell is still interpreted as a spreadsheet formula. Treat
    # any potentially active text as literal text, including leading whitespace.
    if value is None:
        return ""
    if isinstance(value, str) and (value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))):
        return "'" + value
    return value


def analytics_csv(snapshot):
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")

    def row(*values):
        writer.writerow(csv_cell(value) for value in values)

    row("Раздел", "Показатель", "Количество", "Доля, %")
    row("Заявки", "Все заявки", snapshot["application_count"], "")
    row("Заявки", "Завершено практик", snapshot["completed_count"],
        share_percent(snapshot["completed_count"], snapshot["application_count"]))
    for item in snapshot["statuses"]:
        row("Статусы заявок", item["label"], item["count"], item["percent"])
    for item in snapshot["directions"]:
        row("Направления", item["direction"] or "Не указано", item["count"], item["percent"])
    row("Отзывы", "Всего анкет", snapshot["review_count"], "")
    for item in snapshot["review_statuses"]:
        row("Модерация отзывов", item["label"], item["count"], item["percent"])
    return buffer.getvalue().encode("utf-8-sig")


class CuratorAnalyticsView(PrivateWorkflowView):
    permission_classes = [IsCurator]

    def get(self, request):
        if request.query_params:
            raise serializers.ValidationError({key: "Неизвестный параметр отчёта." for key in request.query_params})
        return Response(analytics_snapshot())


class CuratorAnalyticsExportView(CuratorAnalyticsView):
    def perform_content_negotiation(self, request, force=False):
        # The URL explicitly chooses CSV on success. Keep JSON error envelopes
        # for denied access or bad input even if Accept is text/csv.
        renderer = self.get_renderers()[0]
        return renderer, renderer.media_type

    def get(self, request):
        if request.query_params:
            raise serializers.ValidationError({key: "Неизвестный параметр отчёта." for key in request.query_params})
        response = HttpResponse(analytics_csv(analytics_snapshot()), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="timpractice-analytics.csv"'
        return response
