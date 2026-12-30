# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Seed instance Plane dev: setup admin, matikan sign-up, buat user + workspace kosong."""

import os
import uuid

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "plane.settings.production")
django.setup()

from django.contrib.auth.hashers import make_password
from django.utils import timezone

from plane.db.models import Profile, User, Workspace, WorkspaceMember
from plane.license.models import Instance, InstanceAdmin, InstanceConfiguration


PLACEHOLDERS = {
    "",
    "CHANGE_ME_DEV_SEED_PASSWORD",
    "changeme",
    "password",
}


def require_env(name):
    value = (os.environ.get(name) or "").strip()
    if not value:
        raise SystemExit(f"{name} wajib diisi")
    return value


def upsert_config(key, value, category):
    obj, _created = InstanceConfiguration.objects.get_or_create(
        key=key,
        defaults={"value": value, "category": category, "is_encrypted": False},
    )
    if obj.value != value:
        obj.value = value
        obj.category = category
        obj.is_encrypted = False
        obj.save(update_fields=["value", "category", "is_encrypted"])


def main():
    email = require_env("SEED_EMAIL").lower()
    password = require_env("SEED_PASSWORD")
    workspace_name = require_env("SEED_WORKSPACE_NAME")
    workspace_slug = require_env("SEED_WORKSPACE_SLUG")
    first_name = os.environ.get("SEED_FIRST_NAME", "Dev").strip() or "Dev"
    last_name = os.environ.get("SEED_LAST_NAME", "Pesonna").strip() or "Pesonna"

    if password in PLACEHOLDERS or password.startswith("CHANGE_ME"):
        raise SystemExit("SEED_PASSWORD masih placeholder; isi password kuat di dev.env")

    instance = Instance.objects.last()
    if instance is None:
        raise SystemExit("Instance belum terdaftar; jalankan API sampai register_instance selesai")

    user = User.objects.filter(email=email).first()
    if user is None:
        user = User.objects.create(
            email=email,
            username=uuid.uuid4().hex,
            first_name=first_name,
            last_name=last_name,
            display_name=f"{first_name} {last_name}".strip(),
            password=make_password(password),
            is_password_autoset=False,
            is_active=True,
            is_email_verified=True,
        )
        Profile.objects.get_or_create(user=user)
    else:
        Profile.objects.get_or_create(user=user)
        user.is_active = True
        user.save(update_fields=["is_active"])

    InstanceAdmin.objects.get_or_create(user=user, instance=instance, defaults={"role": 20})
    if not instance.is_setup_done:
        instance.is_setup_done = True
        instance.instance_name = workspace_name
        instance.is_telemetry_enabled = False
        instance.save(update_fields=["is_setup_done", "instance_name", "is_telemetry_enabled"])

    upsert_config("ENABLE_SIGNUP", "0", "AUTHENTICATION")
    upsert_config("ENABLE_EMAIL_PASSWORD", "1", "AUTHENTICATION")
    upsert_config("ENABLE_MAGIC_LINK_LOGIN", "0", "AUTHENTICATION")
    upsert_config("DISABLE_WORKSPACE_CREATION", "1", "WORKSPACE_MANAGEMENT")

    workspace = Workspace.objects.filter(slug=workspace_slug).first()
    if workspace is None:
        workspace = Workspace.objects.create(
            name=workspace_name,
            slug=workspace_slug,
            owner=user,
        )
    WorkspaceMember.objects.get_or_create(
        workspace=workspace,
        member=user,
        defaults={"role": 20},
    )

    user.last_active = timezone.now()
    user.save(update_fields=["last_active"])
    print(f"Seed siap: {email} / workspace {workspace_slug}; ENABLE_SIGNUP=0")


if __name__ == "__main__":
    main()
