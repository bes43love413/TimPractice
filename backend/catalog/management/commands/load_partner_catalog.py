"""Добавляет документированные места по стабильным ключам, не обновляя прежние данные."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import Organization, Placement, PracticeReference

DATA = Path(__file__).resolve().parents[2] / "data" / "partner_catalog.json"


class Command(BaseCommand):
    help = "Добавить справочные карточки практик без замены существующих записей"

    @transaction.atomic
    def handle(self, *args, **options):
        with DATA.open(encoding="utf-8") as source:
            data = json.load(source)
        created = existing = conflicts = 0
        seen = set()
        for row in data["places"]:
            key = row["key"]
            if key in seen:
                raise CommandError(f"Повтор ключа в наборе: {key}")
            seen.add(key)
            if PracticeReference.objects.filter(pk=key).exists():
                existing += 1
                continue
            sources = [data["sources"][name] for name in row["sources"]]
            website_key = row.get("website_source")
            website = data["sources"][website_key]["url"] if website_key in row["sources"] else ""
            org, new_org = Organization.objects.get_or_create(name=row["org"], defaults={
                "district": row["region"] or "Не указан",
                "description": row["profile"],
                "kind": Organization.Kind.REAL,
                "city": row.get("city", ""),
                "website": website,
                "info_source": sources[0]["url"],
            })
            if not new_org and (org.kind != Organization.Kind.REAL or not PracticeReference.objects.filter(placement__organization=org).exists()):
                self.stderr.write(f"Пропуск {key}: одноимённая организация уже есть в вашей базе.")
                conflicts += 1
                continue
            place, new_place = Placement.objects.get_or_create(organization=org, title=row["title"], defaults={
                "direction": row["direction"], "min_course": None, "work_format": row["format"],
                "skills": ", ".join(row["topics"]), "stipend_rub": None,
                "admission_status": Placement.Admission.UNKNOWN,
            })
            if not new_place:
                self.stderr.write(f"Пропуск {key}: одноимённая карточка уже есть в вашей базе.")
                conflicts += 1
                continue
            ref = PracticeReference(key=key, placement=place, kind=row["kind"], summary=row["summary"], sources=sources)
            ref.full_clean()
            ref.save()
            created += 1
        self.stdout.write(f"Добавлено: {created}. Уже загружено: {existing}. Конфликтов имён: {conflicts}.")
