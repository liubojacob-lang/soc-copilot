"""High-value unit tests for AlertLifecycleService against an isolated in-memory SQLite DB."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import null
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from db.session import Base
from models.alert_note import AlertNoteModel
from models.case import CaseAlertAssociation, CaseModel
from models.security_alert import SecurityAlert
from models.user import UserModel as User
from schemas.alert_lifecycle import (
    AlertAssignment,
    AlertEscalationCreate,
    AlertNoteCreate,
    AlertResolution,
    AlertStatus,
)
from services.alerting.alert_lifecycle import AlertLifecycleService

pytestmark = [pytest.mark.unit]


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    tables = [
        User.__table__,
        SecurityAlert.__table__,
        AlertNoteModel.__table__,
        CaseModel.__table__,
        CaseAlertAssociation.__table__,
    ]
    async with engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


async def _seed_alert(
    session: AsyncSession,
    *,
    severity: str = "high",
    status: str = "new",
    source: str = "wazuh",
    source_ip: str | None = "198.51.100.10",
    threat_score: float | None = None,
    iocs: dict | None = None,
    mitre_tactics: list[str] | None = None,
    created_at: datetime | None = None,
    enriched_at: datetime | None = None,
) -> SecurityAlert:
    now = created_at or datetime.now(UTC)
    alert = SecurityAlert(
        source=source,
        external_event_id=f"ext-{uuid4().hex[:10]}",
        event_type="intrusion_detection",
        severity=severity,
        title=f"{severity} alert from {source}",
        description="Test alert",
        source_ip=source_ip,
        status=status,
        threat_score=threat_score,
        iocs=iocs if iocs is not None else null(),
        mitre_tactics=mitre_tactics if mitre_tactics is not None else null(),
        created_at=now,
        updated_at=now,
        enriched_at=enriched_at,
    )
    session.add(alert)
    await session.commit()
    await session.refresh(alert)
    return alert


class TestAlertLifecycleHelpers:
    def test_normalize_status_handles_legacy_and_unknown(self):
        assert AlertLifecycleService._normalize_status("open") == AlertStatus.NEW
        assert AlertLifecycleService._normalize_status("NEW") == AlertStatus.NEW
        assert AlertLifecycleService._normalize_status("closed") == AlertStatus.RESOLVED
        assert AlertLifecycleService._normalize_status("investigating") == AlertStatus.INVESTIGATING
        assert AlertLifecycleService._normalize_status("escalated") == AlertStatus.ESCALATED
        assert AlertLifecycleService._normalize_status("false_positive") == AlertStatus.FALSE_POSITIVE
        assert AlertLifecycleService._normalize_status("unknown") == AlertStatus.NEW
        assert AlertLifecycleService._normalize_status(None) == AlertStatus.NEW

    def test_parse_alert_id(self):
        assert AlertLifecycleService._parse_alert_id("42") == 42
        assert AlertLifecycleService._parse_alert_id(7) == 7
        assert AlertLifecycleService._parse_alert_id("not-int") is None
        assert AlertLifecycleService._parse_alert_id(None) is None


class TestAlertLifecycleWorkflow:
    async def test_lifecycle_not_found_and_invalid_id(self, db_session: AsyncSession):
        svc = AlertLifecycleService(db_session)
        assert await svc.get_alert_lifecycle("abc") is None
        assert await svc.get_alert_lifecycle("99999") is None
        assert await svc.update_status("abc", AlertStatus.INVESTIGATING, "u1") is None
        assert await svc.update_status("99999", AlertStatus.INVESTIGATING, "u1") is None
        assert await svc.assign_alert("abc", AlertAssignment(assigned_to="u2"), "u1") is None
        assert await svc.assign_alert("99999", AlertAssignment(assigned_to="u2"), "u1") is None
        assert (
            await svc.resolve_alert(
                "abc",
                AlertResolution(
                    resolution_type=AlertStatus.RESOLVED,
                    resolution_note="done",
                ),
                "u1",
            )
            is None
        )
        assert (
            await svc.resolve_alert(
                "99999",
                AlertResolution(
                    resolution_type=AlertStatus.RESOLVED,
                    resolution_note="done",
                ),
                "u1",
            )
            is None
        )
        assert (
            await svc.escalate_alert(
                "abc",
                AlertEscalationCreate(escalated_to="tier2", reason="critical"),
                "u1",
            )
            is None
        )
        assert (
            await svc.escalate_alert(
                "99999",
                AlertEscalationCreate(escalated_to="tier2", reason="critical"),
                "u1",
            )
            is None
        )

    async def test_full_lifecycle_transitions_notes_and_related_cases(
        self, db_session: AsyncSession
    ):
        t0 = datetime.now(UTC) - timedelta(hours=2)
        alert = await _seed_alert(
            db_session,
            severity="critical",
            status="open",
            created_at=t0,
            enriched_at=t0 + timedelta(minutes=5),
        )

        # Link one active case and one soft-deleted case (soft-deleted must be excluded)
        active_case = CaseModel(
            id="case-active",
            title="Active Incident",
            severity="critical",
            status="open",
        )
        deleted_case = CaseModel(
            id="case-deleted",
            title="Deleted Incident",
            severity="low",
            status="closed",
            deleted_at=datetime.now(UTC),
        )
        db_session.add_all([active_case, deleted_case])
        await db_session.flush()
        db_session.add_all(
            [
                CaseAlertAssociation(case_id="case-active", alert_id=alert.id),
                CaseAlertAssociation(case_id="case-deleted", alert_id=alert.id),
            ]
        )
        await db_session.commit()

        svc = AlertLifecycleService(db_session)

        # Update status — verify WebSocket push failure does NOT break status update
        with patch("routers.websocket.push_alert", new=AsyncMock(side_effect=RuntimeError("ws down"))):
            updated = await svc.update_status(str(alert.id), AlertStatus.INVESTIGATING, "analyst-1")
        assert updated is not None
        assert updated.status == AlertStatus.INVESTIGATING
        assert len(updated.related_cases) == 1
        assert updated.related_cases[0]["id"] == "case-active"

        # Assign
        assigned = await svc.assign_alert(
            str(alert.id), AlertAssignment(assigned_to="analyst-2"), "lead-1"
        )
        assert assigned is not None
        assert assigned.assigned_to is not None
        assert assigned.assigned_to.user_id == "analyst-2"

        # Escalate
        escalated = await svc.escalate_alert(
            str(alert.id),
            AlertEscalationCreate(escalated_to="soc-tier3", reason="Active C2 beacon"),
            "analyst-2",
        )
        assert escalated is not None
        assert escalated.status == AlertStatus.ESCALATED
        assert escalated.escalated is not None
        assert escalated.escalated.escalated_to == "soc-tier3"
        assert escalated.escalated.reason == "Active C2 beacon"

        # Add notes
        n1 = await svc.add_note(
            str(alert.id), AlertNoteCreate(content="Captured pcap"), "analyst-2", "bob"
        )
        assert n1.content == "Captured pcap"
        assert n1.username == "bob"

        with pytest.raises(ValueError, match="not found"):
            await svc.add_note("bad-id", AlertNoteCreate(content="x"), "u1", "bob")
        with pytest.raises(ValueError, match="not found"):
            await svc.add_note("99999", AlertNoteCreate(content="x"), "u1", "bob")

        # Resolve
        resolved = await svc.resolve_alert(
            str(alert.id),
            AlertResolution(
                resolution_type=AlertStatus.FALSE_POSITIVE,
                resolution_note="Authorized pentest",
                root_cause="Red team exercise",
                remediation="Whitelisted scanner IP",
            ),
            "analyst-2",
        )
        assert resolved is not None
        assert resolved.status == AlertStatus.FALSE_POSITIVE
        assert len(resolved.notes) == 1
        events = [e["event"] for e in resolved.timeline]
        assert {"created", "enriched", "assigned", "status_changed"}.issubset(set(events))


class TestAlertLifecycleAnalytics:
    async def test_statistics_trends_top_threats_and_ti_stats(self, db_session: AsyncSession):
        now = datetime.now(UTC)
        # Seed alerts inside window + one outside window
        await _seed_alert(
            db_session,
            severity="critical",
            status="new",
            source="wazuh",
            source_ip="203.0.113.1",
            threat_score=85.0,
            iocs={"ips": ["203.0.113.1"]},
            mitre_tactics=["Initial Access", "Execution"],
            created_at=now - timedelta(hours=3),
        )
        await _seed_alert(
            db_session,
            severity="critical",
            status="investigating",
            source="wazuh",
            source_ip="203.0.113.1",
            threat_score=50.0,
            iocs=None,
            mitre_tactics=["Execution"],
            created_at=now - timedelta(hours=2),
        )
        await _seed_alert(
            db_session,
            severity="low",
            status="new",
            source="suricata",
            source_ip="198.51.100.9",
            threat_score=10.0,
            created_at=now - timedelta(hours=1),
        )
        # Outside 7-day window
        await _seed_alert(
            db_session,
            severity="high",
            source="old-sensor",
            source_ip="192.0.2.50",
            created_at=now - timedelta(days=30),
        )

        svc = AlertLifecycleService(db_session)
        start = now - timedelta(days=1)
        end = now + timedelta(minutes=5)

        stats = await svc.get_statistics(start_date=start, end_date=end)
        assert stats.total == 3
        assert stats.by_severity["critical"] == 2
        assert stats.by_severity["low"] == 1
        assert stats.by_source["wazuh"] == 2
        assert stats.by_source["suricata"] == 1

        # Trends for hour, day, week + invalid interval
        for interval in ("hour", "day", "week"):
            trends = await svc.get_trends(start_date=start, end_date=end, interval=interval)
            assert sum(t.count for t in trends) == 3

        with pytest.raises(ValueError, match="Invalid interval"):
            await svc.get_trends(start_date=start, end_date=end, interval="month")

        # Top threats & TI stats
        top_ips = await svc.get_top_threats("ip", limit=5, start_date=start, end_date=end)
        assert len(top_ips) == 2
        assert top_ips[0].value == "203.0.113.1"
        assert top_ips[0].count == 2

        ti = await svc.get_threat_intel_stats(start_date=start, end_date=end)
        assert ti.total_iocs == 1
        assert ti.malicious_ips == 1
        assert ti.suspicious_ips == 1
        assert ti.malicious_domains == 1
        assert ti.mitre_tactics == {"Initial Access": 1, "Execution": 2}

    async def test_default_date_windows_domain_threats_and_postgres_trends_branch(
        self, db_session: AsyncSession
    ):
        await _seed_alert(
            db_session,
            severity="high",
            status="new",
            source="wazuh",
            source_ip="198.51.100.77",
            threat_score=75.0,
            iocs={"ips": ["198.51.100.77"]},
            created_at=datetime.now(UTC) - timedelta(hours=1),
        )
        svc = AlertLifecycleService(db_session)

        # Default 7-day windows (start_date=None, end_date=None)
        stats = await svc.get_statistics()
        assert stats.total == 1
        assert stats.avg_resolution_time is None

        top_ips = await svc.get_top_threats()
        assert len(top_ips) == 1
        assert top_ips[0].value == "198.51.100.77"
        assert await svc.get_top_threats(threat_type="domain") == []

        ti = await svc.get_threat_intel_stats()
        assert ti.total_iocs == 1
        assert ti.malicious_ips == 1

        # Verify PostgreSQL dialect branch constructs TO_CHAR(date_trunc(...)) SQL
        from types import SimpleNamespace
        from unittest.mock import MagicMock

        mock_db = MagicMock()
        mock_db.get_bind.return_value = SimpleNamespace(
            dialect=SimpleNamespace(name="postgresql")
        )
        fake_row = SimpleNamespace(
            period="2026-04-01",
            total=2,
            critical=1,
            high=1,
            medium=0,
            low=0,
            info=0,
        )
        mock_db.execute = AsyncMock(return_value=[fake_row])

        pg_svc = AlertLifecycleService(mock_db)
        pg_trends = await pg_svc.get_trends(interval="day")
        assert len(pg_trends) == 1
        assert pg_trends[0].count == 2
        assert pg_trends[0].by_severity["critical"] == 1
        executed_sql = str(mock_db.execute.await_args.args[0])
        assert "TO_CHAR(date_trunc('day', created_at)" in executed_sql
