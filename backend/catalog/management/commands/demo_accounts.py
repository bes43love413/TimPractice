import secrets
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.roles import CURATOR, ROLE_GROUPS, STUDENT


class Command(BaseCommand):
    help = "Создать/обновить только локальных демонстрационных пользователей. Пароль выводится только при создании."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        only_catalog = Permission.objects.filter(
            content_type__app_label="catalog", content_type__model__in=["organization", "placement"])
        demo_roles = [("demo_student", False, STUDENT), ("demo_curator", True, CURATOR)]
        for username, staff, role in demo_roles:
            user = get_user_model().objects.filter(username=username).first()
            is_new = user is None
            if is_new:
                password = secrets.token_urlsafe(16)
                user = get_user_model().objects.create_user(username=username, password=password, is_staff=staff)
                if staff:
                    user.user_permissions.set(only_catalog)
            if user.is_staff != staff or user.is_superuser:
                self.stderr.write(f"{username}: нетипичная учётная запись, оставлена без изменений.")
                continue
            existing_roles = set(user.groups.filter(name__in=ROLE_GROUPS.values()).values_list("name", flat=True))
            if existing_roles - {ROLE_GROUPS[role]}:
                self.stderr.write(f"{username}: конфликт ролей, учётная запись оставлена без изменений.")
                continue
            user.groups.add(Group.objects.get(name=ROLE_GROUPS[role]))
            if is_new:
                self.stdout.write(f"Локальный демо-пользователь {username}. Начальный пароль: {password}")
            else:
                self.stdout.write(f"{username}: роль проверена, пароль не изменён.")
