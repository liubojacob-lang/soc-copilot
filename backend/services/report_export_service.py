"""Report Export Service — F3-6: PDF export & F3-7: Compliance templates.

Generates PDF reports from markdown/JSON data using Jinja2 HTML templates
and WeasyPrint for PDF rendering. Includes 3 compliance report templates:
ISO 27001, GDPR, and NIST CSF.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from core.logger import get_logger

logger = get_logger(__name__)

# Template directory relative to this module
_TEMPLATES_DIR = Path(__file__).parent.parent / "templates" / "reports"


class ReportExportService:
    """Generates PDF reports from incident/alert data using HTML templates.

    Supports:
    - Incident response reports
    - ISO 27001 compliance reports
    - GDPR compliance reports
    - NIST CSF compliance reports
    """

    def __init__(self) -> None:
        self._weasyprint_available = self._check_weasyprint()

    @staticmethod
    def _check_weasyprint() -> bool:
        """Check if WeasyPrint is available."""
        try:
            import weasyprint  # type: ignore[import-untyped] # noqa: F401

            return True
        except (ImportError, OSError):
            logger.warning(
                "WeasyPrint not installed or system libraries missing. PDF export will be unavailable. "
                "Install with: pip install weasyprint and system libpango/libgobject"
            )
            return False

    # ── Template helpers ───────────────────────────────────────────────

    @staticmethod
    def _get_template_path(template_name: str) -> Path | None:
        """Resolve a template file path.

        Checks explicit path, then templates/reports/ directory.
        """
        # If it looks like an absolute path or exists as-is
        path = Path(template_name)
        if path.exists():
            return path

        # Try templates/reports/ directory
        candidate = _TEMPLATES_DIR / template_name
        if candidate.exists():
            return candidate
        if candidate.with_suffix(".html").exists():
            return candidate.with_suffix(".html")

        return None

    @staticmethod
    def _render_template(template_path: Path, context: dict[str, Any]) -> str:
        """Render a Jinja2 HTML template with context data.

        Args:
            template_path: Path to .html template file
            context: Template variables

        Returns:
            Rendered HTML string
        """
        try:
            from jinja2 import Environment, FileSystemLoader, select_autoescape
        except ImportError:
            logger.error("Jinja2 not installed. Install with: pip install jinja2")
            return ReportExportService._fallback_html(context)

        env = Environment(
            loader=FileSystemLoader(str(template_path.parent)),
            autoescape=select_autoescape(["html", "xml"]),
        )

        # Add custom filters
        env.filters["datetime"] = lambda v: (
            v.strftime("%Y-%m-%d %H:%M:%S") if hasattr(v, "strftime") else str(v)
        )
        env.filters["severity_color"] = lambda v: {
            "critical": "#dc3545",
            "high": "#fd7e14",
            "medium": "#ffc107",
            "low": "#28a745",
            "info": "#17a2b8",
        }.get(str(v).lower(), "#6c757d")

        template = env.get_template(template_path.name)
        return template.render(**context)

    @staticmethod
    def _fallback_html(context: dict[str, Any]) -> str:
        """Generate a basic HTML report without Jinja2."""
        title = context.get("title", "安全评估报告")
        generated = context.get("generated_at", datetime.now().isoformat())
        body = context.get("body", json.dumps(context, ensure_ascii=False, indent=2))

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>{title}</title>
    <style>
        body {{ font-family: 'PingFang SC', 'Microsoft YaHei', 'Noto Sans SC', Arial, sans-serif; margin: 40px; line-height: 1.6; }}
        h1 {{ color: #1a1a2e; }}
        .meta {{ color: #666; font-size: 0.9em; }}
        .content {{ white-space: pre-wrap; background: #f5f5f5; padding: 20px; border-radius: 4px; }}
    </style>
</head>
<body>
    <h1>{title}</h1>
    <p class="meta">生成时间：{generated}</p>
    <div class="content">{body}</div>
</body>
</html>"""

    # ── PDF generation ─────────────────────────────────────────────────

    async def export_pdf(
        self,
        report_data: dict[str, Any],
        template_name: str = "incident_report.html",
        output_path: str | None = None,
    ) -> bytes:
        """Export report data to PDF.

        Args:
            report_data: Report data dictionary. Key fields:
                - title: Report title
                - alert_data: Alert/incident details
                - timeline: List of timeline events
                - iocs: IOCs found
                - response_measures: Response actions
                - compliance_map: Compliance control mapping
            template_name: Template file name or path
            output_path: Optional path to save PDF file

        Returns:
            PDF bytes (empty bytes if WeasyPrint unavailable)
        """
        # Prepare context
        context = {
            **report_data,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0",
        }

        # Find and render template
        template_path = self._get_template_path(template_name)
        if template_path is None:
            logger.error(f"Template not found: {template_name}")
            return b""

        html_content = self._render_template(template_path, context)

        if not self._weasyprint_available:
            logger.warning("PDF export unavailable — returning HTML as fallback")
            return html_content.encode("utf-8")

        # Optional output path is restricted to the application data directory
        validated_output: Path | None = None
        if output_path:
            from db.session import DATA_DIR

            candidate = Path(output_path).resolve()
            if candidate.is_relative_to(DATA_DIR.resolve()):
                validated_output = candidate
            else:
                logger.error(
                    f"Rejected output_path outside application data directory: {output_path}"
                )

        try:
            import weasyprint  # type: ignore[import-untyped]

            pdf_bytes = weasyprint.HTML(string=html_content).write_pdf()

            if validated_output is not None:
                validated_output.parent.mkdir(parents=True, exist_ok=True)
                with validated_output.open("wb") as f:
                    f.write(pdf_bytes)
                logger.info(f"PDF saved to {validated_output}")

            return pdf_bytes
        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            return b""

    async def export_html(
        self,
        report_data: dict[str, Any],
        template_name: str = "incident_report.html",
    ) -> str:
        """Export report data to HTML.

        Args:
            report_data: Report data dictionary
            template_name: Template file name

        Returns:
            HTML string
        """
        context = {
            **report_data,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "version": "1.0",
        }

        template_path = self._get_template_path(template_name)
        if template_path is None:
            logger.error(f"Template not found: {template_name}")
            return self._fallback_html(context)

        return self._render_template(template_path, context)

    # ── Compliance report generators ───────────────────────────────────

    async def generate_iso27001_report(self, report_data: dict[str, Any]) -> bytes:
        """Generate ISO 27001 compliance report.

        Maps incident to ISO 27001 Annex A controls:
        - A.12: Operations Security
        - A.13: Communications Security
        - A.16: Information Security Incident Management
        - A.18: Compliance

        Args:
            report_data: Report data with incident details

        Returns:
            PDF bytes
        """
        # Auto-map incident type to ISO 27001 controls
        iso_mapping = self._map_iso27001_controls(report_data)
        context = {**report_data, "iso_controls": iso_mapping}
        return await self.export_pdf(context, "compliance_iso27001.html")

    async def generate_gdpr_report(self, report_data: dict[str, Any]) -> bytes:
        """Generate GDPR compliance report.

        Maps incident to GDPR articles:
        - Art. 5: Principles
        - Art. 32: Security of Processing
        - Art. 33: Notification of Data Breach
        - Art. 34: Communication to Data Subjects

        Args:
            report_data: Report data with incident details

        Returns:
            PDF bytes
        """
        gdpr_mapping = self._map_gdpr_articles(report_data)
        context = {**report_data, "gdpr_articles": gdpr_mapping}
        return await self.export_pdf(context, "compliance_gdpr.html")

    async def generate_nist_report(self, report_data: dict[str, Any]) -> bytes:
        """Generate NIST CSF compliance report.

        Maps incident to NIST CSF categories:
        - IDENTIFY (ID): Asset management, risk assessment
        - PROTECT (PR): Access control, data security
        - DETECT (DE): Anomalies, continuous monitoring
        - RESPOND (RS): Response planning, mitigation
        - RECOVER (RC): Recovery planning, improvements

        Args:
            report_data: Report data with incident details

        Returns:
            PDF bytes
        """
        nist_mapping = self._map_nist_csf(report_data)
        context = {**report_data, "nist_controls": nist_mapping}
        return await self.export_pdf(context, "compliance_nist.html")

    @staticmethod
    def _map_iso27001_controls(report_data: dict[str, Any]) -> list[dict]:
        """Map incident data to ISO 27001 Annex A controls."""
        incident_type = report_data.get("incident_type", "").lower()
        severity = report_data.get("severity", "").lower()
        severity_zh = {
            "critical": "严重",
            "high": "高",
            "medium": "中",
            "low": "低",
            "info": "信息",
        }.get(severity, severity or "未知")

        mappings = [
            {
                "control_id": "A.16.1",
                "control_name": "信息安全事件管理",
                "description": "建立一致、有效的信息安全事件发现、报告与应急处置机制",
                "applicable": True,
                "evidence": f"{incident_type or '安全'}事件，严重级别：{severity_zh}",
            },
            {
                "control_id": "A.12.4",
                "control_name": "日志记录与安全监控",
                "description": "完整记录用户活动、系统异常、故障及安全事件日志",
                "applicable": True,
                "evidence": "安全监控系统已自动生成告警并留存日志",
            },
            {
                "control_id": "A.13.1",
                "control_name": "网络安全管理",
                "description": "保障网络通信边界与网络传输中核心信息资产的安全",
                "applicable": "network" in incident_type or "ip" in incident_type,
                "evidence": "已开展网络流量与异常外联分析",
            },
            {
                "control_id": "A.9.2",
                "control_name": "用户访问权限管理",
                "description": "确保仅授权用户访问信息系统并防范越权与未授权访问",
                "applicable": "authentication" in incident_type
                or "login" in incident_type,
                "evidence": "已启动账号访问控制与权限核查",
            },
            {
                "control_id": "A.18.1",
                "control_name": "法律法规与合规要求符合性",
                "description": "识别并遵循适用的网络安全法律法规、行业监管及合同合规义务",
                "applicable": severity in ("high", "critical"),
                "evidence": "已触发高危事件专项合规审查",
            },
        ]
        return mappings

    @staticmethod
    def _map_gdpr_articles(report_data: dict[str, Any]) -> list[dict]:
        """Map incident data to relevant GDPR articles."""
        incident_type = report_data.get("incident_type", "").lower()

        articles = [
            {
                "article": "第 32 条",
                "title": "数据处理的安全性",
                "description": "采取适当的技术与组织防护措施，确保与风险相适应的安全水平",
                "applicable": True,
                "action_required": "全面复核加密、访问控制与安全基线措施",
            },
            {
                "article": "第 33 条",
                "title": "向监管机构通报个人数据泄露",
                "description": "在知悉个人数据泄露后 72 小时内向主管数据保护监管机构通报",
                "applicable": "data" in incident_type
                or "exfil" in incident_type
                or "breach" in incident_type,
                "action_required": "评估个人数据暴露范围并准备监管通报材料",
            },
            {
                "article": "第 34 条",
                "title": "向数据主体告知个人数据泄露",
                "description": "当泄露可能对自然人权利与自由构成高风险时，及时通知受影响个人",
                "applicable": "data" in incident_type or "pii" in incident_type,
                "action_required": "梳理受影响数据主体清单并制定告知方案",
            },
            {
                "article": "第 5 条",
                "title": "个人数据处理基本原则",
                "description": "遵循合法性、公平性、透明性、目的限制与数据最小化原则",
                "applicable": True,
                "action_required": "记录并复核本次涉及数据的合法处理依据与范围",
            },
            {
                "article": "第 30 条",
                "title": "数据处理活动记录",
                "description": "持续维护组织内部数据处理活动及安全事件处置台账",
                "applicable": True,
                "action_required": "将本次事件详情与处置结果归档至合规记录",
            },
        ]
        return articles

    @staticmethod
    def _map_nist_csf(report_data: dict[str, Any]) -> list[dict]:
        """Map incident data to NIST Cybersecurity Framework categories."""
        incident_type = report_data.get("incident_type", "").lower()

        mappings = [
            {
                "function": "识别（IDENTIFY / ID）",
                "category": "ID.AM — 资产管理",
                "description": "识别并清点受影响软硬件资产，支撑精准风险决策",
                "applicable": True,
                "evidence": "已在告警上下文中识别关联资产",
            },
            {
                "function": "防护（PROTECT / PR）",
                "category": "PR.AC — 身份鉴别与访问控制",
                "description": "严格限制资产访问权限，防止未授权账号或设备接入",
                "applicable": "auth" in incident_type
                or "login" in incident_type
                or "access" in incident_type,
                "evidence": "已触发访问控制与身份核验机制",
            },
            {
                "function": "检测（DETECT / DE）",
                "category": "DE.AE — 异常与事件分析",
                "description": "及时发现异常行为并准确评估潜在安全影响",
                "applicable": True,
                "evidence": "监控检测引擎已捕获异常并生成告警",
            },
            {
                "function": "检测（DETECT / DE）",
                "category": "DE.CM — 持续安全监测",
                "description": "持续监测系统与资产运行状态以识别安全威胁",
                "applicable": True,
                "evidence": "持续安全监测基础设施运行正常",
            },
            {
                "function": "响应（RESPOND / RS）",
                "category": "RS.AN — 事件调查分析",
                "description": "开展溯源取证分析以支撑精准应急响应决策",
                "applicable": True,
                "evidence": "已完成事件研判与根因分析",
            },
            {
                "function": "响应（RESPOND / RS）",
                "category": "RS.MI — 缓解与根除",
                "description": "执行应急响应预案以快速遏制并阻断威胁扩散",
                "applicable": True,
                "evidence": "已部署遏制隔离与处置措施",
            },
            {
                "function": "恢复（RECOVER / RC）",
                "category": "RC.RP — 业务恢复规划",
                "description": "按既定恢复流程有序恢复受影响系统与业务服务",
                "applicable": True,
                "evidence": "已启动系统与业务恢复流程",
            },
        ]
        return mappings
