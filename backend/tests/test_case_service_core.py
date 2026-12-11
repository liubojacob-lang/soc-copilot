"""High-value unit tests for CaseService against an isolated in-memory SQLite DB."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from db.session import Base
from models.case import CaseAlertAssociation, CaseComment, CaseModel, CaseTimelineEntry
from models.security_alert import SecurityAlert
from models.user import UserModel as User
from schemas.case import (
    CaseAlertLink,
    CaseAssign,
    CaseCreate,
    CaseSeverity,
    CaseStatus,
    CaseStatusUpdate,
    CaseUpdate,
    CommentCreate,
)
from services.case_service import CaseService

pytestmark = [pytest.mark.asyncio, pytest.mark.unit]


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    tables = [
        User.__table__,
        SecurityAlert.__table__,
        CaseModel.__table__,
        CaseAlertAssociation.__table__,
        CaseTimelineEntry.__table__,
        CaseComment.__table__,
    ]
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


async def _seed_user(session: AsyncSession, user_id: str, username: str) -> User:
    user = User(
        id=user_id,
        username=username,
        email=f"{username}@example.com",
        hashed_password="x",
        role="analyst",
        is_active=True,
    )
    session.add(user)
    await session.commit()
    return user


async def _seed_alert(session: AsyncSession, title: str = "Brute Force") -> SecurityAlert:
    now = datetime.now(UTC)
    alert = SecurityAlert(
        source="wazuh",
        external_event_id=f"ext-{uuid4().hex[:10]}",
        event_type="authentication",
        severity="high",
        title=title,
        description="Multiple failed SSH logins",
        source_ip="203.0.113.5",
        status="new",
        created_at=now,
        updated_at=now,
    )
    session.add(alert)
    await session.commit()
    await session.refresh(alert)
    return alert


class TestCaseServiceCRUDAndLifecycle:
    async def test_create_links_only_valid_existing_alerts_and_records_timeline(
        self, db_session: AsyncSession
    ):
        alert = await _seed_alert(db_session)
        svc = CaseService(db_session)

        detail = await svc.create(
            CaseCreate(
                title="Suspicious SSH Activity",
                description="Investigate brute force",
                severity=CaseSeverity.high,
                status=CaseStatus.new,
                alert_ids=[str(alert.id), "not-a-number", "999999"],
            ),
            user_id="u-creator",
        )

        assert detail.title == "Suspicious SSH Activity"
        assert detail.severity == "high"
        assert detail.status == "new"
        assert detail.alert_count == 1
        assert len(detail.alerts) == 1
        # Initial creation timeline + alert-linking timeline
        assert len(detail.timeline_entries) == 2
        entry_types = {e.entry_type for e in detail.timeline_entries}
        assert entry_types == {"status_change", "alert"}

    async def test_get_by_id_list_update_and_delete(self, db_session: AsyncSession):
        svc = CaseService(db_session)
        assert await svc.get_by_id("nonexistent-id") is None

        c1 = await svc.create(
            CaseCreate(title="Phishing Wave", severity=CaseSeverity.critical),
            user_id="u1",
        )
        c2 = await svc.create(
            CaseCreate(title="Port Scan", severity=CaseSeverity.low),
            user_id="u1",
        )

        listed = await svc.list_cases(severity="critical", search="Phishing")
        assert listed.total == 1
        assert listed.items[0].id == c1.id
        assert listed.items[0].alert_count == 0
        assert listed.items[0].comment_count == 0

        updated = await svc.update(
            c1.id,
            CaseUpdate(title="Phishing Wave (Confirmed)", severity=CaseSeverity.high),
            user_id="u2",
        )
        assert updated.title == "Phishing Wave (Confirmed)"
        assert updated.severity == "high"
        assert any("Case updated:" in e.summary for e in updated.timeline_entries)

        with pytest.raises(ValueError, match="Case not found"):
            await svc.update("missing", CaseUpdate(title="x"))

        await svc.delete(c2.id)
        assert await svc.get_by_id(c2.id) is None

        with pytest.raises(ValueError, match="Case not found"):
            await svc.delete("missing")

    async def test_status_transitions_sla_resolution_and_invalid_rejection(
        self, db_session: AsyncSession
    ):
        svc = CaseService(db_session)
        case = await svc.create(
            CaseCreate(title="Ransomware Triage", severity=CaseSeverity.critical),
            user_id="u1",
        )
        assert case.sla_due_at is None

        # new -> resolved is invalid directly
        with pytest.raises(ValueError, match="Invalid status transition"):
            await svc.update_status(
                case.id, CaseStatusUpdate(status=CaseStatus.resolved), user_id="u1"
            )

        # open -> investigating auto-sets critical SLA (8h)
        before = datetime.now(UTC)
        inv = await svc.update_status(
            case.id, CaseStatusUpdate(status=CaseStatus.investigating), user_id="u1"
        )
        assert inv.status == "investigating"
        assert inv.sla_due_at is not None
        sla_dt = (
            inv.sla_due_at
            if inv.sla_due_at.tzinfo
            else inv.sla_due_at.replace(tzinfo=UTC)
        )
        assert timedelta(hours=7, minutes=50) <= (sla_dt - before) <= timedelta(hours=8, minutes=5)

        # investigating -> resolved sets resolved_at & truncates long resolution in timeline
        long_res = "Contained host and rotated credentials. " * 4
        res = await svc.update_status(
            case.id,
            CaseStatusUpdate(status=CaseStatus.resolved, resolution=long_res),
            user_id="u1",
        )
        assert res.status == "resolved"
        assert res.resolved_at is not None
        assert res.resolution == long_res
        assert any("..." in e.summary for e in res.timeline_entries)

        # resolved -> closed sets closed_at
        closed = await svc.update_status(
            case.id, CaseStatusUpdate(status=CaseStatus.closed), user_id="u1"
        )
        assert closed.status == "closed"
        assert closed.closed_at is not None

        with pytest.raises(ValueError, match="Case not found"):
            await svc.update_status("missing", CaseStatusUpdate(status=CaseStatus.investigating))

    async def test_assign_link_unlink_comment_and_stats(self, db_session: AsyncSession):
        await _seed_user(db_session, "u-alice", "alice")
        await _seed_user(db_session, "u-bob", "bob")
        a1 = await _seed_alert(db_session, "Alert 1")
        a2 = await _seed_alert(db_session, "Alert 2")

        svc = CaseService(db_session)
        case = await svc.create(CaseCreate(title="Lateral Movement"), user_id="u-alice")

        # First assignment + reassignment
        assigned = await svc.assign(case.id, CaseAssign(assigned_to="u-alice"), user_id="u-alice")
        assert assigned.assigned_to == "u-alice"
        assert any("Assigned to 'u-alice'" in e.summary for e in assigned.timeline_entries)

        reassigned = await svc.assign(case.id, CaseAssign(assigned_to="u-bob"), user_id="u-alice")
        assert reassigned.assigned_to == "u-bob"
        assert any("Assignee changed:" in e.summary for e in reassigned.timeline_entries)

        # Link & unlink alerts
        linked = await svc.link_alerts(
            case.id, CaseAlertLink(alert_ids=[str(a1.id), str(a2.id), "bad"]), user_id="u-bob"
        )
        assert linked.alert_count == 2

        unlinked = await svc.unlink_alert(case.id, a1.id, user_id="u-bob")
        assert unlinked.alert_count == 1
        assert any(f"Unlinked alert #{a1.id}" in e.summary for e in unlinked.timeline_entries)

        # Comment
        comment = await svc.add_comment(
            case.id, CommentCreate(content="Isolated endpoint"), user_id="u-bob", username="bob"
        )
        assert comment.content == "Isolated endpoint"
        assert comment.username == "bob"

        # Stats
        stats = await svc.get_stats()
        assert stats.total >= 1

        with pytest.raises(ValueError, match="Case not found"):
            await svc.assign("missing", CaseAssign(assigned_to="u-bob"))
        with pytest.raises(ValueError, match="Case not found"):
            await svc.link_alerts("missing", CaseAlertLink(alert_ids=[str(a1.id)]))
        with pytest.raises(ValueError, match="Case not found"):
            await svc.unlink_alert("missing", a1.id)
        with pytest.raises(ValueError, match="Case not found"):
            await svc.add_comment("missing", CommentCreate(content="x"), "u-bob", "bob")


class TestCaseServiceBatchOperations:
    async def test_batch_update_status_partial_success_and_rollback(self, db_session: AsyncSession):
        svc = CaseService(db_session)
        c_new = await svc.create(CaseCreate(title="New Case", status=CaseStatus.new))
        c_inv = await svc.create(CaseCreate(title="Inv Case", status=CaseStatus.investigating))

        # Target = resolved: valid for investigating, invalid for new, missing for "no-such"
        summary = await svc.batch_update_status(
            case_ids=[c_new.id, c_inv.id, "no-such-case"],
            status="resolved",  # also verifies str coercion to CaseStatus
            resolution="Bulk resolved",
            user_id="u-admin",
        )
        assert summary["total"] == 3
        assert summary["success_count"] == 1
        assert summary["failed_count"] == 2
        assert len(summary["errors"]) == 2

        refreshed = await svc.get_by_id(c_inv.id)
        assert refreshed is not None
        assert refreshed.status == "resolved"
        assert refreshed.resolution == "Bulk resolved"
        assert refreshed.resolved_at is not None

        # Simulate repo failure inside batch loop -> rollback & captured error
        svc.repo.update = AsyncMock(side_effect=RuntimeError("db write error"))
        err_summary = await svc.batch_update_status(
            case_ids=[c_new.id],
            status=CaseStatus.investigating,
            user_id="u-admin",
        )
        assert err_summary["success_count"] == 0
        assert err_summary["failed_count"] == 1
        assert "db write error" in err_summary["errors"][0]["error"]

    async def test_batch_assign_handles_missing_and_exception(self, db_session: AsyncSession):
        await _seed_user(db_session, "u-analyst", "analyst1")
        svc = CaseService(db_session)
        c1 = await svc.create(CaseCreate(title="Batch Assign Target"))

        res = await svc.batch_assign([c1.id, "missing-id"], assigned_to="u-analyst", user_id="u-admin")
        assert res["total"] == 2
        assert res["success_count"] == 1
        assert res["failed_count"] == 1

        detail = await svc.get_by_id(c1.id)
        assert detail is not None
        assert detail.assigned_to == "u-analyst"
        assert detail.assignee == {
            "id": "u-analyst",
            "username": "analyst1",
            "email": "analyst1@example.com",
        }

        svc.repo.update = AsyncMock(side_effect=RuntimeError("assign failed"))
        err_res = await svc.batch_assign([c1.id], assigned_to="u-analyst", user_id="u-admin")
        assert err_res["failed_count"] == 1
        assert "assign failed" in err_res["errors"][0]["error"]

    async def test_batch_update_status_closed_sets_closed_at_and_preserves_sla_and_noop_updates(
        self, db_session: AsyncSession
    ):
        svc = CaseService(db_session)
        custom_sla = datetime.now(UTC) + timedelta(hours=4)
        c_with_sla = await svc.create(
            CaseCreate(
                title="Custom SLA Case",
                severity=CaseSeverity.medium,
                status=CaseStatus.new,
                sla_due_at=custom_sla,
            )
        )
        # No-op update should not add a spurious timeline entry
        initial_timeline_count = len(c_with_sla.timeline_entries)
        unchanged = await svc.update(
            c_with_sla.id, CaseUpdate(title="Custom SLA Case"), user_id="u1"
        )
        assert len(unchanged.timeline_entries) == initial_timeline_count

        # Unlinking a non-existent alert should not add a timeline entry
        after_noop_unlink = await svc.unlink_alert(c_with_sla.id, 999999, user_id="u1")
        assert len(after_noop_unlink.timeline_entries) == initial_timeline_count

        # Transitioning to investigating must preserve existing sla_due_at
        inv = await svc.update_status(
            c_with_sla.id, CaseStatusUpdate(status=CaseStatus.investigating), user_id="u1"
        )
        assert inv.sla_due_at is not None
        sla_dt = (
            inv.sla_due_at if inv.sla_due_at.tzinfo else inv.sla_due_at.replace(tzinfo=UTC)
        )
        assert abs((sla_dt - custom_sla).total_seconds()) < 2

        # Resolve then batch-close to verify closed_at persistence in batch_update_status
        await svc.update_status(
            c_with_sla.id,
            CaseStatusUpdate(status=CaseStatus.resolved, resolution="Fixed"),
            user_id="u1",
        )
        close_summary = await svc.batch_update_status(
            case_ids=[c_with_sla.id],
            status=CaseStatus.closed,
            user_id="u-admin",
        )
        assert close_summary["success_count"] == 1
        assert close_summary["failed_count"] == 0

        closed_case = await svc.get_by_id(c_with_sla.id)
        assert closed_case is not None
        assert closed_case.status == "closed"
        assert closed_case.closed_at is not None
