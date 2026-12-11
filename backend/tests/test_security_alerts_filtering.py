"""Tests for multi-value severity/status filtering and extended IP/agent/rule search."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from db.session import Base
from models.security_alert import SecurityAlert
from routers.security_alerts import list_alerts


@pytest.mark.asyncio
async def test_list_alerts_multi_severity_status_and_ip_agent_search():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    now = datetime.now(UTC)
    sample_rows = [
        SecurityAlert(
            source="wazuh",
            external_event_id="evt-1",
            event_type="auth",
            severity="critical",
            status="new",
            title="LSASS Credential Access",
            description="Memory read on lsass.exe",
            source_ip="10.24.8.19",
            destination_ip="185.220.101.47",
            agent_name="FIN-DB-01.corp",
            rule_id="100301",
            event_timestamp=now,
        ),
        SecurityAlert(
            source="wazuh",
            external_event_id="evt-2",
            event_type="network",
            severity="high",
            status="escalated",
            title="Suspicious Outbound C2",
            description="Periodic beacon detected",
            source_ip="10.24.9.42",
            destination_ip="198.51.100.77",
            agent_name="APP-WEB-02.corp",
            rule_id="100405",
            event_timestamp=now,
        ),
        SecurityAlert(
            source="snort",
            external_event_id="evt-3",
            event_type="scan",
            severity="low",
            status="resolved",
            title="Port Scan Noise",
            description="Benign internal scanner",
            source_ip="192.168.1.50",
            destination_ip="10.24.8.1",
            agent_name="NET-SENSOR-01",
            rule_id="200010",
            event_timestamp=now,
        ),
    ]

    dummy_user = SimpleNamespace(id="u-1", username="analyst", role="analyst")

    async with session_factory() as session:
        session.add_all(sample_rows)
        await session.commit()

        with patch(
            "routers.security_alerts.ensure_security_alerts_schema",
            new=AsyncMock(return_value=None),
        ):
            # Multi-value severity + status
            res = await list_alerts(
                source=None,
                severity="critical,high",
                status="new,escalated",
                agent_name=None,
                source_ip=None,
                event_type=None,
                search=None,
                page=1,
                page_size=20,
                session=session,
                current_user=dummy_user,
            )
            assert res.total == 2
            assert {a.external_event_id for a in res.alerts} == {"evt-1", "evt-2"}

            # Search by source IP
            res_ip = await list_alerts(
                source=None,
                severity=None,
                status=None,
                agent_name=None,
                source_ip=None,
                event_type=None,
                search="10.24.8.19",
                page=1,
                page_size=20,
                session=session,
                current_user=dummy_user,
            )
            assert res_ip.total == 1
            assert res_ip.alerts[0].external_event_id == "evt-1"

            # Search by destination IP
            res_dst = await list_alerts(
                source=None,
                severity=None,
                status=None,
                agent_name=None,
                source_ip=None,
                event_type=None,
                search="198.51.100.77",
                page=1,
                page_size=20,
                session=session,
                current_user=dummy_user,
            )
            assert res_dst.total == 1
            assert res_dst.alerts[0].external_event_id == "evt-2"

            # Search by agent name
            res_agent = await list_alerts(
                source=None,
                severity=None,
                status=None,
                agent_name=None,
                source_ip=None,
                event_type=None,
                search="FIN-DB-01",
                page=1,
                page_size=20,
                session=session,
                current_user=dummy_user,
            )
            assert res_agent.total == 1
            assert res_agent.alerts[0].external_event_id == "evt-1"

            # Search by rule_id
            res_rule = await list_alerts(
                source=None,
                severity=None,
                status=None,
                agent_name=None,
                source_ip=None,
                event_type=None,
                search="100405",
                page=1,
                page_size=20,
                session=session,
                current_user=dummy_user,
            )
            assert res_rule.total == 1
            assert res_rule.alerts[0].external_event_id == "evt-2"

    await engine.dispose()
