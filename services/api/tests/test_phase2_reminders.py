from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models import notifications as notifications_table
from app.preferences.router import Preferences
from app.reminders.activities import deliver_reminder
from app.reminders.service import is_quiet_now, next_delivery_time
from tests.helpers import (
    FakeScheduler,
    auth_headers,
    seed_membership,
    seed_tenant,
    seed_user,
)


async def _setup(client, admin_engine, email="remind@example.test", role="owner"):
    user_id = await seed_user(admin_engine, email)
    tenant_id = await seed_tenant(
        admin_engine, name="Reminders", slug=f"rem-{uuid.uuid4().hex[:10]}"
    )
    await seed_membership(admin_engine, tenant_id, user_id, role)
    headers = await auth_headers(client, email)
    return user_id, tenant_id, headers


def test_quiet_hours_service_overnight_and_daytime() -> None:
    prefs = Preferences(
        quiet_hours_enabled=True,
        quiet_hours_start="22:00",
        quiet_hours_end="08:00",
        timezone="UTC",
    )
    assert is_quiet_now(datetime(2026, 12, 18, 23, 30, tzinfo=UTC), prefs) is True
    assert is_quiet_now(datetime(2026, 12, 18, 3, 0, tzinfo=UTC), prefs) is True
    assert is_quiet_now(datetime(2026, 12, 18, 12, 0, tzinfo=UTC), prefs) is False
    assert is_quiet_now(datetime(2026, 12, 18, 8, 0, tzinfo=UTC), prefs) is False
    assert is_quiet_now(datetime(2026, 12, 18, 22, 0, tzinfo=UTC), prefs) is True

    late = datetime(2026, 12, 18, 23, 30, tzinfo=UTC)
    assert next_delivery_time(late, prefs) == datetime(2026, 12, 19, 8, 0, tzinfo=UTC)
    early = datetime(2026, 12, 18, 3, 0, tzinfo=UTC)
    assert next_delivery_time(early, prefs) == datetime(2026, 12, 18, 8, 0, tzinfo=UTC)
    noon = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    assert next_delivery_time(noon, prefs) == noon
    disabled = prefs.model_copy(update={"quiet_hours_enabled": False})
    assert next_delivery_time(late, disabled) == late

    madrid = prefs.model_copy(update={"timezone": "Europe/Madrid"})
    # 21:30 UTC = 22:30 Madrid -> quiet; ends 08:00 Madrid = 07:00 UTC.
    utc_time = datetime(2026, 12, 18, 21, 30, tzinfo=UTC)
    assert next_delivery_time(utc_time, madrid) == datetime(2026, 12, 19, 7, 0, tzinfo=UTC)


async def test_preferences_defaults_and_update(client, admin_engine) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/preferences"
    defaults = await client.get(base, headers=headers)
    assert defaults.status_code == 200
    assert defaults.json() == {
        "quiet_hours_enabled": True,
        "quiet_hours_start": "22:00",
        "quiet_hours_end": "08:00",
        "timezone": "UTC",
        "theme": "quiet-rail",
        "locale": None,
        "onboarding_dismissed": False,
    }
    updated = await client.put(
        base,
        json={"timezone": "Europe/Madrid", "quiet_hours_start": "23:00"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["timezone"] == "Europe/Madrid"
    assert updated.json()["quiet_hours_start"] == "23:00"
    assert updated.json()["quiet_hours_end"] == "08:00"
    assert updated.json()["theme"] == "quiet-rail"

    # The layout theme is saved per user and survives partial updates.
    themed = await client.put(base, json={"theme": "triage-desk"}, headers=headers)
    assert themed.status_code == 200
    assert themed.json()["theme"] == "triage-desk"
    assert themed.json()["timezone"] == "Europe/Madrid"
    fetched = await client.get(base, headers=headers)
    assert fetched.json()["theme"] == "triage-desk"
    assert fetched.json()["quiet_hours_start"] == "23:00"

    # Another user in the same workspace keeps their own theme.
    other_id = await seed_user(admin_engine, "prefs-other@example.test")
    await seed_membership(admin_engine, tenant_id, other_id, "member")
    other_headers = await auth_headers(client, "prefs-other@example.test")
    other_prefs = await client.get(base, headers=other_headers)
    assert other_prefs.status_code == 200
    assert other_prefs.json()["theme"] == "quiet-rail"

    bad = await client.put(base, json={"quiet_hours_start": "25:00"}, headers=headers)
    assert bad.status_code == 422
    bad_tz = await client.put(base, json={"timezone": "Mars/Olympus"}, headers=headers)
    assert bad_tz.status_code == 422
    bad_theme = await client.put(base, json={"theme": "neon-rain"}, headers=headers)
    assert bad_theme.status_code == 422
    assert (await client.get(base, headers=headers)).json()["theme"] == "triage-desk"


async def test_reminders_create_list_cancel_and_scheduler(client, admin_engine, app) -> None:
    fake = FakeScheduler()
    app.state.scheduler = fake
    _, tenant_id, headers = await _setup(client, admin_engine)
    base = f"/v1/workspaces/{tenant_id}/reminders"
    remind_at = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    created = await client.post(
        base,
        json={"message": "Check the draft", "remind_at": remind_at, "timezone": "UTC"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    reminder = created.json()
    assert reminder["status"] == "scheduled"
    assert reminder["message"] == "Check the draft"
    assert len(fake.scheduled) == 1
    assert str(fake.scheduled[0][1]) == reminder["id"]

    listed = await client.get(base, headers=headers)
    assert [item["id"] for item in listed.json()] == [reminder["id"]]

    cancelled = await client.delete(f"{base}/{reminder['id']}", headers=headers)
    assert cancelled.status_code == 204
    assert fake.cancelled == [f"reminder-{reminder['id']}"]
    assert (await client.delete(f"{base}/{reminder['id']}", headers=headers)).status_code == 404

    # Viewers cannot create reminders.
    viewer_id = await seed_user(admin_engine, "rem-viewer@example.test")
    await seed_membership(admin_engine, tenant_id, viewer_id, "viewer")
    viewer_headers = await auth_headers(client, "rem-viewer@example.test")
    denied = await client.post(
        base,
        json={"message": "nope", "remind_at": remind_at},
        headers=viewer_headers,
    )
    assert denied.status_code == 403


async def test_deliver_reminder_activity_creates_notification_idempotently(
    client, admin_engine, settings, app
) -> None:
    user_id, tenant_id, headers = await _setup(client, admin_engine)
    await client.put(
        f"/v1/workspaces/{tenant_id}/preferences",
        json={"quiet_hours_enabled": False},
        headers=headers,
    )
    created = await client.post(
        f"/v1/workspaces/{tenant_id}/reminders",
        json={
            "message": "Take a breath",
            "remind_at": (datetime.now(UTC) + timedelta(minutes=5)).isoformat(),
        },
        headers=headers,
    )
    reminder_id = created.json()["id"]
    engine = app.state.engine
    result = await deliver_reminder(engine, str(tenant_id), reminder_id)
    assert result == {"status": "delivered"}
    again = await deliver_reminder(engine, str(tenant_id), reminder_id)
    assert again == {"status": "delivered"}

    async with admin_engine.connect() as conn:
        count = await conn.scalar(
            select(func.count())
            .select_from(notifications_table)
            .where(notifications_table.c.reminder_id == reminder_id)
        )
    assert count == 1

    listing = await client.get(f"/v1/workspaces/{tenant_id}/notifications", headers=headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["unread_count"] == 1
    assert body["items"][0]["body"] == "Take a breath"
    notification_id = body["items"][0]["id"]
    read = await client.post(
        f"/v1/workspaces/{tenant_id}/notifications/{notification_id}/read",
        headers=headers,
    )
    assert read.status_code == 200
    assert read.json()["read_at"] is not None
    listing2 = await client.get(f"/v1/workspaces/{tenant_id}/notifications", headers=headers)
    assert listing2.json()["unread_count"] == 0
    _ = user_id, settings


async def test_deliver_reminder_defers_during_quiet_hours(client, admin_engine, app) -> None:
    _, tenant_id, headers = await _setup(client, admin_engine)
    now = datetime.now(UTC)
    start = (now - timedelta(hours=1)).strftime("%H:%M")
    end = (now + timedelta(hours=1)).strftime("%H:%M")
    # Avoid equality edge near midnight by using a wide window; if wrap, still covers now.
    await client.put(
        f"/v1/workspaces/{tenant_id}/preferences",
        json={
            "quiet_hours_enabled": True,
            "quiet_hours_start": start,
            "quiet_hours_end": end,
            "timezone": "UTC",
        },
        headers=headers,
    )
    created = await client.post(
        f"/v1/workspaces/{tenant_id}/reminders",
        json={
            "message": "Quiet please",
            "remind_at": (now + timedelta(minutes=1)).isoformat(),
        },
        headers=headers,
    )
    result = await deliver_reminder(app.state.engine, tenant_id, created.json()["id"])
    assert result["status"] == "deferred"
    assert result["wait_seconds"] > 0
    async with admin_engine.connect() as conn:
        count = await conn.scalar(
            select(func.count())
            .select_from(notifications_table)
            .where(notifications_table.c.reminder_id == created.json()["id"])
        )
    assert count == 0
