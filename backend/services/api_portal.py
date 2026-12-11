"""Backend API Portal, OpenAPI Metadata, and Styled Interactive Docs (Swagger UI / ReDoc).

Provides:
- Rich Chinese OpenAPI overview & tag metadata (`OPENAPI_DESCRIPTION`, `OPENAPI_TAGS_METADATA`)
- Dynamic route introspection from the live FastAPI `app.routes`
- Self-contained, CSP-nonce-compliant Chinese API Portal HTML (`render_api_portal_html`)
- Branded Swagger UI (`render_swagger_ui_html`) and ReDoc (`render_redoc_html`)
"""

from __future__ import annotations

import html
import json
from collections import defaultdict
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.routing import APIRoute, APIWebSocketRoute

# Inline SVG shield favicon (data URI, allowed by img-src 'self' data:)
_FAVICON_DATA_URI = (
    "data:image/svg+xml,"
    "%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E"
    "%3Cstop offset='0%25' stop-color='%2306b6d4'/%3E"
    "%3Cstop offset='100%25' stop-color='%232563eb'/%3E"
    "%3C/linearGradient%3E%3C/defs%3E"
    "%3Cpath fill='url(%23g)' d='M16 2L4 7v8c0 7.7 5.1 14.9 12 17 6.9-2.1 12-9.3 12-17V7L16 2z'/%3E"
    "%3Cpath fill='none' stroke='%23ffffff' stroke-width='2.4' stroke-linecap='round' "
    "stroke-linejoin='round' d='M11 16.5l3.2 3.2L21.5 12.5'/%3E%3C/svg%3E"
)

OPENAPI_DESCRIPTION = """
**SOC Copilot 智能安全运营中心后端接口平台**，提供从告警接入、事件关联、威胁情报富化、AI 研判溯源到 SOAR 自动化响应的全链路 REST 与 WebSocket 接口。

### 认证与安全机制
- **会话 Cookie 认证（推荐用于 Web 端）**：通过 `POST /api/v1/auth/login` 登录后自动写入 `HttpOnly` 访问令牌与刷新令牌。
- **Bearer JWT / API Key**：自动化脚本与外部系统可通过 `Authorization: Bearer <token>` 或 `X-API-Key: <key>` 调用接口。
- **写操作 CSRF 防护**：使用浏览器 Cookie 会话发起 `POST / PUT / PATCH / DELETE` 请求时，需携带 `X-CSRF-Token` 请求头。

### 接口版本与兼容说明
- 所有业务接口均以 `/api/v1/*` 为标准前缀；系统同时在中间件层原地兼容旧版 `/api/*` 路径。
- 根路径 `GET /` 支持内容协商：浏览器访问展示中文 API 门户，API 客户端（`Accept: application/json` 或 `/?format=json`）返回标准 JSON。
""".strip()

# Complete Chinese descriptions mapped to exact router tag names
TAG_DESCRIPTIONS: dict[str, str] = {
    "health": "服务存活探针（Liveness）、就绪探针（Readiness）、组件健康详情与 Prometheus 指标",
    "Dashboard": "安全运营总览仪表盘指标、趋势统计与关键待办汇总",
    "System Dashboard": "系统运行态监控仪表盘、资源负载与服务健康视图",
    "monitor": "实时安全监控态势、指标采集与运行状态接口",
    "Monitoring Alerts": "平台自身监控告警规则与阈值配置管理",
    "WebSocket": "实时告警推送（/ws/alerts）及 WebSocket 连接运维管理",
    "WebSocket Filters": "WebSocket 实时事件订阅过滤规则管理",
    "Wazuh Stream": "Wazuh 实时告警流接入控制与消费状态管理",
    "Alerts": "安全告警查询、分页检索、筛选统计与详情接口",
    "alert": "单条告警研判、分析与基础处置接口",
    "security-alerts": "外部安全告警标准化接入与 Loki 日志转发接口",
    "Alerts Lifecycle": "告警生命周期流转（认领、研判、升级、关闭、误报归档）",
    "Alerts Import": "多格式外部告警批量导入（CEF / Syslog / JSON / CSV）",
    "alert-enrichment": "告警自动威胁情报富化、IOC 提取与上下文补全",
    "correlation": "多源安全事件关联引擎、攻击链聚类与关联事件查询",
    "timeline": "攻击事件时间线回溯与可视化轴线数据接口",
    "blocked-ips": "恶意 IP / 域名封禁策略下发与解封管理",
    "Cases": "安全案件创建、协同调查、证据关联与结案闭环管理",
    "report": "安全事件分析报告与运营周报/月报生成导出",
    "Export": "告警、案件、日志等业务数据的 CSV / JSON / PDF 批量导出",
    "history": "历史研判记录与操作轨迹检索接口",
    "Audit Logs": "全量系统操作审计日志查询与合规追溯",
    "security-vulnerabilities": "资产漏洞清单、CVE 风险评估与修复进度跟踪",
    "assets": "组织网络资产台账、暴露面与风险画像管理",
    "ai": "AI 安全副驾驶对话分析、智能问答与流式研判接口",
    "copilot": "SOC Copilot 智能研判助手与上下文推荐服务",
    "AI Models": "多厂商大语言模型（GLM / Claude / OpenAI / Kimi 等）配置与连通性测试",
    "AI Tasks": "AI 异步后台研判任务队列查询与状态控制",
    "Prompt Registry": "安全研判提示词模板版本管理与灰发调试",
    "root-cause": "基于 AI 的安全事件根因自动定位与攻击路径推演",
    "proactive": "主动安全巡检、风险预测与异常预警接口",
    "playbook": "响应剧本基础执行与内置动作接口",
    "playbook-definitions": "可视化 SOAR 剧本定义、画布编排与校验接口",
    "playbook-runs": "SOAR 剧本运行实例调度、日志追踪与中止重试",
    "playbook-versions": "SOAR 剧本版本历史、差异对比与回滚管理",
    "playbook-approvals": "高危自动化响应动作的人工审批流接口",
    "playbook-queries": "剧本运行统计、耗时分析与查询视图接口",
    "playbook-internal": "剧本引擎内部回调与状态同步接口",
    "triggers": "事件驱动与定时触发器配置（自动联动 SOAR 剧本）",
    "webhooks": "外部 Webhook 回调接入、签名校验与事件路由",
    "marketplace": "安全剧本与集成模板市场浏览与一键安装",
    "community": "安全运营社区模板、评分与共享策略接口",
    "threat_intel": "外部威胁情报查询（OTX / VirusTotal / MISP / AbuseIPDB）与本地缓存",
    "ioc_hits": "失陷指标（IOC）命中记录检索与处置联动",
    "threat-hunting": "主动威胁狩猎查询模板、假设验证与狩猎任务管理",
    "ueba": "用户与实体行为分析（UEBA）异常基线与风险评分",
    "analytics": "安全运营统计分析、MTTR/MTTD 效能指标与报表聚合",
    "SIEM": "SIEM 海量安全日志存储、全文检索与聚合分析接口",
    "cloud-native": "云原生安全态势评估与合规检查接口",
    "kubernetes": "Kubernetes 集群工作负载、RBAC 与运行时安全监控",
    "containers": "容器镜像扫描、逃逸检测与运行时防护接口",
    "Authentication": "用户登录、登出、令牌刷新与当前会话状态接口",
    "Two-Factor Authentication": "TOTP 双因素认证（2FA）绑定、校验与恢复码管理",
    "Users": "用户账号生命周期、角色权限（RBAC）与安全策略管理",
    "API Keys": "程序化访问密钥（API Key）签发、轮换与吊销管理",
    "secrets": "第三方集成凭据与敏感密钥加密托管（Fernet）",
    "settings": "系统运行参数与安全策略动态配置",
    "admin": "系统管理员专属运维配置与全局策略管理",
    "notifications": "告警通知渠道（Webhook / 邮件 / 飞书 / 钉钉等）与发送队列管理",
}

# Domain grouping for the interactive API portal
DOMAIN_DEFINITIONS: list[dict[str, Any]] = [
    {
        "id": "monitoring",
        "name": "核心监控与实时通道",
        "short": "核心监控",
        "desc": "健康探针、运营态势大盘、WebSocket 实时推送与 Wazuh 流接入",
        "tags": {
            "health",
            "Dashboard",
            "System Dashboard",
            "monitor",
            "Monitoring Alerts",
            "WebSocket",
            "WebSocket Filters",
            "Wazuh Stream",
        },
    },
    {
        "id": "alerts",
        "name": "安全告警与事件关联",
        "short": "告警关联",
        "desc": "多源告警接入导入、生命周期流转、情报富化、关联聚类与 IP 封禁",
        "tags": {
            "Alerts",
            "alert",
            "security-alerts",
            "Alerts Lifecycle",
            "Alerts Import",
            "alert-enrichment",
            "correlation",
            "timeline",
            "blocked-ips",
        },
    },
    {
        "id": "cases",
        "name": "案件调查、资产与审计",
        "short": "案件审计",
        "desc": "案件协同处置、资产与漏洞台账、合规审计日志与报表导出",
        "tags": {
            "Cases",
            "report",
            "Export",
            "history",
            "Audit Logs",
            "security-vulnerabilities",
            "assets",
        },
    },
    {
        "id": "ai",
        "name": "AI 安全副驾驶与根因分析",
        "short": "AI 副驾驶",
        "desc": "大模型研判对话、根因定位、多模型配置、异步任务与提示词管理",
        "tags": {
            "ai",
            "copilot",
            "AI Models",
            "AI Tasks",
            "Prompt Registry",
            "root-cause",
            "proactive",
        },
    },
    {
        "id": "soar",
        "name": "SOAR 剧本编排与自动化",
        "short": "SOAR 剧本",
        "desc": "自动化响应剧本编排、版本审批、触发器、Webhook 与模板市场",
        "tags": {
            "playbook",
            "playbook-definitions",
            "playbook-runs",
            "playbook-versions",
            "playbook-approvals",
            "playbook-queries",
            "playbook-internal",
            "triggers",
            "webhooks",
            "marketplace",
            "community",
        },
    },
    {
        "id": "intel",
        "name": "威胁情报、狩猎与 SIEM",
        "short": "情报与 SIEM",
        "desc": "威胁情报检索、IOC 命中、主动威胁狩猎、UEBA 行为分析与 SIEM 日志",
        "tags": {
            "threat_intel",
            "ioc_hits",
            "threat-hunting",
            "ueba",
            "analytics",
            "SIEM",
        },
    },
    {
        "id": "cloud",
        "name": "云原生与容器安全",
        "short": "云原生安全",
        "desc": "Kubernetes 集群安全态势、容器运行时检测与云原生合规评估",
        "tags": {"cloud-native", "kubernetes", "containers"},
    },
    {
        "id": "iam",
        "name": "认证授权与系统管理",
        "short": "认证与管理",
        "desc": "登录认证、2FA、RBAC 用户权限、API 密钥、加密凭据与通知渠道",
        "tags": {
            "Authentication",
            "Two-Factor Authentication",
            "Users",
            "API Keys",
            "secrets",
            "settings",
            "admin",
            "notifications",
        },
    },
]

OPENAPI_TAGS_METADATA: list[dict[str, str]] = [
    {"name": name, "description": desc} for name, desc in TAG_DESCRIPTIONS.items()
]

_TAG_TO_DOMAIN: dict[str, dict[str, Any]] = {}
for _domain in DOMAIN_DEFINITIONS:
    for _tag in _domain["tags"]:
        _TAG_TO_DOMAIN[_tag] = _domain

_FALLBACK_DOMAIN: dict[str, Any] = {
    "id": "other",
    "name": "其他扩展接口",
    "short": "扩展接口",
    "desc": "平台扩展与自定义功能模块",
    "tags": set(),
}

_EXCLUDED_PATHS = {
    "/",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/docs/oauth2-redirect",
}


def _iter_leaf_routes(
    routes: list[Any],
    prefix: str = "",
    inherited_tags: tuple[str, ...] = (),
    include_in_schema: bool = True,
):
    """Yield flattened (route, full_path, merged_tags, include_in_schema).

    Supports both classic flat `app.routes` (FastAPI <= 0.12x) and nested
    `_IncludedRouter` wrappers introduced in newer FastAPI versions.
    """
    for route in routes:
        if hasattr(route, "original_router") and hasattr(route, "include_context"):
            ctx = route.include_context
            sub_prefix = prefix + (getattr(ctx, "prefix", "") or "")
            ctx_tags = tuple(str(t) for t in (getattr(ctx, "tags", None) or ()))
            sub_include = include_in_schema and bool(
                getattr(ctx, "include_in_schema", True)
            )
            yield from _iter_leaf_routes(
                route.original_router.routes,
                prefix=sub_prefix,
                inherited_tags=inherited_tags + ctx_tags,
                include_in_schema=sub_include,
            )
            continue

        if isinstance(route, APIRoute):
            full_path = prefix + route.path
            route_tags = [str(t) for t in (route.tags or [])]
            merged_tags = list(dict.fromkeys([*inherited_tags, *route_tags]))
            yield (
                route,
                full_path,
                merged_tags,
                include_in_schema and bool(route.include_in_schema),
            )
        elif isinstance(route, APIWebSocketRoute):
            full_path = prefix + route.path
            merged_tags = list(dict.fromkeys([*inherited_tags, "WebSocket"]))
            yield (route, full_path, merged_tags, include_in_schema)


def collect_route_catalog(app: FastAPI) -> dict[str, Any]:
    """Introspect live FastAPI routes and summarize them by OpenAPI tag and domain."""
    tag_routes: dict[str, list[dict[str, str]]] = defaultdict(list)
    method_counts: dict[str, int] = defaultdict(int)
    http_count = 0
    ws_count = 0

    for route, full_path, merged_tags, in_schema in _iter_leaf_routes(app.routes):
        if isinstance(route, APIRoute):
            if full_path in _EXCLUDED_PATHS or not in_schema:
                continue
            methods = sorted(
                m for m in (route.methods or set()) if m not in {"HEAD", "OPTIONS"}
            )
            if not methods:
                continue
            tags = merged_tags if merged_tags else ["未分组"]
            summary = (route.summary or route.name or "").strip()
            for method in methods:
                http_count += 1
                method_counts[method] += 1
                for tag in tags:
                    tag_routes[tag].append(
                        {"method": method, "path": full_path, "summary": summary}
                    )
        elif isinstance(route, APIWebSocketRoute):
            if full_path in _EXCLUDED_PATHS:
                continue
            ws_count += 1
            method_counts["WS"] += 1
            for tag in merged_tags or ["WebSocket"]:
                tag_routes[tag].append(
                    {
                        "method": "WS",
                        "path": full_path,
                        "summary": (route.name or "WebSocket 实时通道").strip(),
                    }
                )

    # Order tags according to DOMAIN_DEFINITIONS order first, then alphabetically
    domain_order = {d["id"]: idx for idx, d in enumerate(DOMAIN_DEFINITIONS)}
    domain_order["other"] = 999
    tag_order = {name: idx for idx, name in enumerate(TAG_DESCRIPTIONS.keys())}

    modules: list[dict[str, Any]] = []
    domain_counts: dict[str, int] = defaultdict(int)

    for tag_name, endpoints in tag_routes.items():
        domain = _TAG_TO_DOMAIN.get(tag_name, _FALLBACK_DOMAIN)
        domain_counts[domain["id"]] += len(endpoints)
        # Deduplicate sample paths while preserving stable order
        endpoints_sorted = sorted(endpoints, key=lambda e: (e["path"], e["method"]))
        modules.append(
            {
                "tag": tag_name,
                "description": TAG_DESCRIPTIONS.get(
                    tag_name, f"{tag_name} 模块相关接口"
                ),
                "domain_id": domain["id"],
                "domain_name": domain["name"],
                "domain_short": domain["short"],
                "count": len(endpoints_sorted),
                "samples": endpoints_sorted[:5],
                "search_blob": " ".join(
                    [
                        tag_name.lower(),
                        TAG_DESCRIPTIONS.get(tag_name, "").lower(),
                        domain["name"].lower(),
                        domain["short"].lower(),
                        " ".join(e["path"].lower() for e in endpoints_sorted),
                    ]
                ),
            }
        )

    modules.sort(
        key=lambda m: (
            domain_order.get(m["domain_id"], 999),
            tag_order.get(m["tag"], 999),
            m["tag"].lower(),
        )
    )

    domains_summary = [
        {
            "id": d["id"],
            "name": d["name"],
            "short": d["short"],
            "desc": d["desc"],
            "count": domain_counts.get(d["id"], 0),
        }
        for d in DOMAIN_DEFINITIONS
        if domain_counts.get(d["id"], 0) > 0
    ]
    if domain_counts.get("other", 0) > 0:
        domains_summary.append(
            {
                "id": "other",
                "name": _FALLBACK_DOMAIN["name"],
                "short": _FALLBACK_DOMAIN["short"],
                "desc": _FALLBACK_DOMAIN["desc"],
                "count": domain_counts["other"],
            }
        )

    return {
        "total_endpoints": http_count + ws_count,
        "http_endpoints": http_count,
        "ws_endpoints": ws_count,
        "module_count": len(modules),
        "method_counts": dict(method_counts),
        "domains": domains_summary,
        "modules": modules,
    }


def _env_badge_label(environment: str) -> str:
    env_lower = (environment or "development").lower()
    if env_lower == "production":
        return "生产 / 仿真模式"
    if env_lower in {"staging", "preprod"}:
        return "预发环境"
    return "开发模式"


def _method_css_class(method: str) -> str:
    mapping = {
        "GET": "m-get",
        "POST": "m-post",
        "PUT": "m-put",
        "PATCH": "m-patch",
        "DELETE": "m-delete",
        "WS": "m-ws",
    }
    return mapping.get(method.upper(), "m-get")


def _safe_url(url: str) -> str:
    cleaned = (url or "").strip()
    if cleaned.startswith(("http://", "https://", "/")):
        return cleaned
    return "http://127.0.0.1:13000"


def render_api_portal_html(
    *,
    request: Request,
    app: FastAPI,
    version: str,
    environment: str,
    docs_enabled: bool,
    frontend_url: str,
) -> str:
    """Render the self-contained, CSP-nonce-compliant Chinese API Portal."""
    nonce = html.escape(str(getattr(request.state, "csp_nonce", "") or ""), quote=True)
    esc_version = html.escape(version, quote=True)
    esc_env = html.escape(environment, quote=True)
    esc_env_label = html.escape(_env_badge_label(environment), quote=True)
    safe_frontend = html.escape(_safe_url(frontend_url), quote=True)
    base_origin = html.escape(str(request.base_url).rstrip("/"), quote=True)

    catalog = collect_route_catalog(app)

    # Render domain filter buttons
    domain_buttons_html = [
        f'<button type="button" class="filter-pill is-active" data-domain="all">'
        f'全部模块 <span class="pill-count">{catalog["module_count"]}</span></button>'
    ]
    for dom in catalog["domains"]:
        dom_id = html.escape(dom["id"], quote=True)
        dom_short = html.escape(dom["short"])
        dom_cnt = dom["count"]
        domain_buttons_html.append(
            f'<button type="button" class="filter-pill" data-domain="{dom_id}">'
            f'{dom_short} <span class="pill-count">{dom_cnt}</span></button>'
        )

    # Render module cards
    module_cards_html: list[str] = []
    for mod in catalog["modules"]:
        tag_esc = html.escape(mod["tag"])
        desc_esc = html.escape(mod["description"])
        dom_id_esc = html.escape(mod["domain_id"], quote=True)
        dom_short_esc = html.escape(mod["domain_short"])
        blob_esc = html.escape(mod["search_blob"], quote=True)

        samples_items: list[str] = []
        for ep in mod["samples"]:
            m_upper = ep["method"].upper()
            m_cls = _method_css_class(m_upper)
            p_esc = html.escape(ep["path"])
            samples_items.append(
                f'<li class="route-row">'
                f'<span class="method-badge {m_cls}">{html.escape(m_upper)}</span>'
                f'<code class="route-path" title="{p_esc}">{p_esc}</code>'
                f"</li>"
            )
        extra_count = mod["count"] - len(mod["samples"])
        if extra_count > 0:
            samples_items.append(
                f'<li class="route-more">还有 {extra_count} 个端点，前往交互文档查看完整定义</li>'
            )

        if docs_enabled:
            tag_anchor = quote(mod["tag"], safe="")
            doc_link = (
                f'<a class="card-link" href="/docs#/{tag_anchor}">'
                f"在 Swagger 中调试 →</a>"
            )
        else:
            doc_link = '<span class="card-link-muted">交互文档已关闭</span>'

        module_cards_html.append(
            f'<article class="module-card" data-domain="{dom_id_esc}" data-search="{blob_esc}">'
            f'  <div class="module-head">'
            f'    <div class="module-title-wrap">'
            f'      <span class="domain-chip">{dom_short_esc}</span>'
            f'      <h3 class="module-name">{tag_esc}</h3>'
            f"    </div>"
            f'    <span class="route-count">{mod["count"]} 接口</span>'
            f"  </div>"
            f'  <p class="module-desc">{desc_esc}</p>'
            f'  <ul class="route-list">{"".join(samples_items)}</ul>'
            f'  <div class="module-foot">{doc_link}</div>'
            f"</article>"
        )

    # Top action buttons
    if docs_enabled:
        hero_actions_html = f"""
        <a class="btn btn-primary" href="/docs">
          <span>⚡ 打开 Swagger 交互文档</span>
        </a>
        <a class="btn btn-secondary" href="/redoc">
          <span>📘 阅读 ReDoc 接口规范</span>
        </a>
        <a class="btn btn-ghost" href="/openapi.json" target="_blank" rel="noopener">
          <span>&#123;&#125; OpenAPI JSON</span>
        </a>
        <a class="btn btn-ghost" href="{safe_frontend}" target="_blank" rel="noopener">
          <span>🛡️ 前往前端控制台 ↗</span>
        </a>
        """
    else:
        hero_actions_html = f"""
        <span class="badge-warn">🔒 交互文档已在生产模式关闭（设置 ENABLE_API_DOCS=true 可开启）</span>
        <a class="btn btn-primary" href="{safe_frontend}" target="_blank" rel="noopener">
          <span>🛡️ 前往前端控制台 ↗</span>
        </a>
        <a class="btn btn-ghost" href="/?format=json">
          <span>&#123;&#125; 查看 JSON 响应</span>
        </a>
        """

    curl_health = f"curl -s {base_origin}/api/v1/health | jq"
    curl_login = (
        f"curl -i -c cookies.txt -X POST {base_origin}/api/v1/auth/login \\\n"
        f'  -H "Content-Type: application/json" \\\n'
        f'  -d \'{{"username":"admin","password":"YOUR_PASSWORD"}}\''
    )
    curl_json = f'curl -s -H "Accept: application/json" {base_origin}/'

    method_summary_parts = [
        f'{m} {catalog["method_counts"][m]}'
        for m in ("GET", "POST", "PUT", "PATCH", "DELETE", "WS")
        if catalog["method_counts"].get(m, 0) > 0
    ]
    method_summary_text = html.escape(" · ".join(method_summary_parts))

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>SOC Copilot API 门户 · v{esc_version}</title>
  <link rel="icon" type="image/svg+xml" href="{_FAVICON_DATA_URI}" />
  <style nonce="{nonce}">
    :root {{
      --bg: #070d19;
      --bg-elev: #0f172a;
      --bg-card: rgba(15, 23, 42, 0.86);
      --bg-code: #020617;
      --border: rgba(148, 163, 184, 0.16);
      --border-strong: rgba(56, 189, 248, 0.35);
      --text: #f1f5f9;
      --text-muted: #94a3b8;
      --text-soft: #cbd5e1;
      --accent: #38bdf8;
      --accent-2: #2563eb;
      --ok: #10b981;
      --warn: #f59e0b;
      --err: #ef4444;
      --shadow: 0 18px 42px -18px rgba(2, 6, 23, 0.78);
      --radius: 14px;
      --font-sans: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      --font-mono: "JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, ui-monospace, SFMono-Regular, monospace;
    }}

    :root[data-theme="light"] {{
      --bg: #f1f5f9;
      --bg-elev: #ffffff;
      --bg-card: rgba(255, 255, 255, 0.94);
      --bg-code: #0f172a;
      --border: rgba(15, 23, 42, 0.10);
      --border-strong: rgba(37, 99, 235, 0.35);
      --text: #0f172a;
      --text-muted: #64748b;
      --text-soft: #334155;
      --accent: #0284c7;
      --accent-2: #1d4ed8;
      --shadow: 0 14px 32px -16px rgba(15, 23, 42, 0.14);
    }}

    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background-color: var(--bg);
      color: var(--text);
      font-family: var(--font-sans);
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}

    body {{
      background-image:
        radial-gradient(900px 420px at 12% -8%, rgba(56, 189, 248, 0.14), transparent 60%),
        radial-gradient(760px 380px at 88% 0%, rgba(37, 99, 235, 0.14), transparent 60%);
      min-height: 100vh;
    }}

    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}

    .topbar {{
      position: sticky;
      top: 0;
      z-index: 20;
      backdrop-filter: blur(14px);
      background: rgba(7, 13, 25, 0.78);
      border-bottom: 1px solid var(--border);
    }}
    :root[data-theme="light"] .topbar {{
      background: rgba(255, 255, 255, 0.85);
    }}

    .topbar-inner {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 14px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
    }}

    .brand {{
      display: flex;
      align-items: center;
      gap: 12px;
    }}
    .brand-icon {{
      width: 34px;
      height: 34px;
      flex-shrink: 0;
    }}
    .brand-title {{
      font-size: 16px;
      font-weight: 700;
      letter-spacing: 0.2px;
      color: var(--text);
    }}
    .brand-sub {{
      font-size: 12px;
      color: var(--text-muted);
      display: block;
      margin-top: -2px;
    }}

    .top-meta {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }}
    .chip {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--bg-card);
      color: var(--text-soft);
    }}
    .chip-version {{
      color: var(--accent);
      border-color: var(--border-strong);
    }}
    .status-dot {{
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--warn);
      display: inline-block;
    }}
    .status-dot.is-ok {{ background: var(--ok); box-shadow: 0 0 10px rgba(16, 185, 129, 0.65); }}
    .status-dot.is-warn {{ background: var(--warn); }}
    .status-dot.is-err {{ background: var(--err); }}

    .theme-btn {{
      border: 1px solid var(--border);
      background: var(--bg-card);
      color: var(--text-soft);
      border-radius: 999px;
      padding: 5px 12px;
      font-size: 12px;
      cursor: pointer;
      font-family: inherit;
      transition: border-color 0.15s ease, color 0.15s ease;
    }}
    .theme-btn:hover {{
      border-color: var(--border-strong);
      color: var(--text);
    }}

    .container {{
      max-width: 1240px;
      margin: 0 auto;
      padding: 28px 24px 56px;
    }}

    .hero {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 28px 30px;
      box-shadow: var(--shadow);
      margin-bottom: 22px;
    }}
    .hero-eyebrow {{
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.9px;
      text-transform: uppercase;
      color: var(--accent);
      margin-bottom: 8px;
    }}
    .hero h1 {{
      margin: 0 0 10px;
      font-size: clamp(22px, 3vw, 30px);
      line-height: 1.25;
      font-weight: 800;
    }}
    .hero p {{
      margin: 0 0 20px;
      max-width: 780px;
      color: var(--text-muted);
      font-size: 14.5px;
    }}

    .actions {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
    }}
    .btn {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 10px 16px;
      border-radius: 10px;
      font-size: 13.5px;
      font-weight: 600;
      border: 1px solid transparent;
      cursor: pointer;
      transition: transform 0.12s ease, box-shadow 0.15s ease, border-color 0.15s ease;
      text-decoration: none;
    }}
    .btn:hover {{
      text-decoration: none;
      transform: translateY(-1px);
    }}
    .btn-primary {{
      background: linear-gradient(135deg, #0ea5e9, #2563eb);
      color: #ffffff;
      box-shadow: 0 10px 24px -10px rgba(37, 99, 235, 0.75);
    }}
    .btn-secondary {{
      background: rgba(56, 189, 248, 0.12);
      border-color: var(--border-strong);
      color: var(--accent);
    }}
    .btn-ghost {{
      background: transparent;
      border-color: var(--border);
      color: var(--text-soft);
    }}
    .btn-ghost:hover {{
      border-color: var(--border-strong);
      color: var(--text);
    }}
    .badge-warn {{
      display: inline-flex;
      align-items: center;
      padding: 8px 12px;
      border-radius: 10px;
      background: rgba(245, 158, 11, 0.12);
      border: 1px solid rgba(245, 158, 11, 0.35);
      color: var(--warn);
      font-size: 13px;
      font-weight: 600;
    }}

    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 28px;
    }}
    @media (max-width: 960px) {{
      .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
    @media (max-width: 560px) {{
      .kpi-grid {{ grid-template-columns: 1fr; }}
    }}

    .kpi-card {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .kpi-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 12.5px;
      color: var(--text-muted);
      font-weight: 600;
    }}
    .kpi-value {{
      font-size: 22px;
      font-weight: 800;
      letter-spacing: -0.3px;
      color: var(--text);
    }}
    .kpi-value.is-ok {{ color: var(--ok); }}
    .kpi-value.is-warn {{ color: var(--warn); }}
    .kpi-value.is-err {{ color: var(--err); }}
    .kpi-sub {{
      font-size: 12px;
      color: var(--text-muted);
      font-family: var(--font-mono);
      word-break: break-word;
    }}
    .mini-btn {{
      background: transparent;
      border: 1px solid var(--border);
      color: var(--text-muted);
      border-radius: 6px;
      padding: 2px 8px;
      font-size: 11px;
      cursor: pointer;
      font-family: inherit;
    }}
    .mini-btn:hover {{
      color: var(--text);
      border-color: var(--border-strong);
    }}

    .section-header {{
      display: flex;
      align-items: flex-end;
      justify-content: space-between;
      gap: 16px;
      flex-wrap: wrap;
      margin-bottom: 14px;
    }}
    .section-title {{
      margin: 0;
      font-size: 18px;
      font-weight: 700;
    }}
    .section-sub {{
      margin: 3px 0 0;
      font-size: 13px;
      color: var(--text-muted);
    }}

    .search-box {{
      width: min(360px, 100%);
      padding: 9px 14px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--bg-card);
      color: var(--text);
      font-size: 13.5px;
      font-family: inherit;
      outline: none;
      transition: border-color 0.15s ease;
    }}
    .search-box:focus {{
      border-color: var(--accent);
    }}

    .filter-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 18px;
    }}
    .filter-pill {{
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--bg-card);
      color: var(--text-soft);
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      font-family: inherit;
      transition: all 0.14s ease;
    }}
    .filter-pill:hover {{
      border-color: var(--border-strong);
      color: var(--text);
    }}
    .filter-pill.is-active {{
      background: rgba(56, 189, 248, 0.16);
      border-color: var(--accent);
      color: var(--accent);
    }}
    .pill-count {{
      font-size: 11px;
      opacity: 0.78;
      font-family: var(--font-mono);
    }}

    .module-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 34px;
    }}
    @media (max-width: 1040px) {{
      .module-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    }}
    @media (max-width: 680px) {{
      .module-grid {{ grid-template-columns: 1fr; }}
    }}

    .module-card {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px 18px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      transition: border-color 0.15s ease, transform 0.15s ease;
    }}
    .module-card:hover {{
      border-color: var(--border-strong);
      transform: translateY(-1px);
    }}
    .module-card.is-hidden {{
      display: none;
    }}

    .module-head {{
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
    }}
    .module-title-wrap {{
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 0;
    }}
    .domain-chip {{
      align-self: flex-start;
      font-size: 11px;
      font-weight: 600;
      color: var(--accent);
      background: rgba(56, 189, 248, 0.12);
      padding: 2px 8px;
      border-radius: 999px;
    }}
    .module-name {{
      margin: 0;
      font-size: 15px;
      font-weight: 700;
      font-family: var(--font-mono);
      word-break: break-word;
    }}
    .route-count {{
      flex-shrink: 0;
      font-size: 11.5px;
      font-weight: 600;
      color: var(--text-muted);
      background: rgba(148, 163, 184, 0.12);
      padding: 3px 8px;
      border-radius: 6px;
      font-family: var(--font-mono);
    }}
    .module-desc {{
      margin: 0;
      font-size: 12.8px;
      color: var(--text-muted);
      min-height: 38px;
    }}

    .route-list {{
      list-style: none;
      margin: 0;
      padding: 0;
      display: flex;
      flex-direction: column;
      gap: 5px;
      flex: 1;
    }}
    .route-row {{
      display: flex;
      align-items: center;
      gap: 7px;
      font-size: 12px;
      min-width: 0;
    }}
    .method-badge {{
      flex-shrink: 0;
      width: 48px;
      text-align: center;
      font-size: 10.5px;
      font-weight: 700;
      padding: 2px 0;
      border-radius: 5px;
      font-family: var(--font-mono);
    }}
    .m-get {{ background: rgba(16, 185, 129, 0.16); color: #34d399; }}
    .m-post {{ background: rgba(56, 189, 248, 0.16); color: #38bdf8; }}
    .m-put {{ background: rgba(245, 158, 11, 0.16); color: #fbbf24; }}
    .m-patch {{ background: rgba(168, 85, 247, 0.16); color: #c084fc; }}
    .m-delete {{ background: rgba(239, 68, 68, 0.16); color: #f87171; }}
    .m-ws {{ background: rgba(236, 72, 153, 0.16); color: #f472b6; }}

    :root[data-theme="light"] .m-get {{ color: #047857; }}
    :root[data-theme="light"] .m-post {{ color: #0369a1; }}
    :root[data-theme="light"] .m-put {{ color: #b45309; }}
    :root[data-theme="light"] .m-patch {{ color: #7e22ce; }}
    :root[data-theme="light"] .m-delete {{ color: #b91c1c; }}
    :root[data-theme="light"] .m-ws {{ color: #be185d; }}

    .route-path {{
      font-family: var(--font-mono);
      font-size: 11.8px;
      color: var(--text-soft);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .route-more {{
      font-size: 11.5px;
      color: var(--text-muted);
      padding-top: 2px;
    }}
    .module-foot {{
      padding-top: 10px;
      border-top: 1px solid var(--border);
      display: flex;
      justify-content: flex-end;
    }}
    .card-link {{
      font-size: 12.5px;
      font-weight: 600;
      color: var(--accent);
    }}
    .card-link-muted {{
      font-size: 12px;
      color: var(--text-muted);
    }}

    .empty-state {{
      display: none;
      text-align: center;
      padding: 36px 16px;
      border: 1px dashed var(--border);
      border-radius: var(--radius);
      color: var(--text-muted);
      margin-bottom: 34px;
    }}
    .empty-state.is-visible {{
      display: block;
    }}

    .guide-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 14px;
      margin-bottom: 36px;
    }}
    @media (max-width: 960px) {{
      .guide-grid {{ grid-template-columns: 1fr; }}
    }}

    .guide-card {{
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }}
    .guide-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }}
    .guide-card h3 {{
      margin: 0;
      font-size: 14.5px;
      font-weight: 700;
    }}
    .guide-card p {{
      margin: 0;
      font-size: 12.8px;
      color: var(--text-muted);
    }}
    .code-block {{
      margin: 0;
      padding: 12px 14px;
      border-radius: 10px;
      background: var(--bg-code);
      color: #e2e8f0;
      font-family: var(--font-mono);
      font-size: 11.8px;
      overflow-x: auto;
      line-height: 1.55;
      border: 1px solid rgba(148, 163, 184, 0.16);
    }}

    .footer {{
      border-top: 1px solid var(--border);
      padding-top: 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 12px;
      font-size: 12.5px;
      color: var(--text-muted);
    }}
    .footer-links {{
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <svg class="brand-icon" viewBox="0 0 32 32" aria-hidden="true">
          <defs>
            <linearGradient id="shieldGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#06b6d4" />
              <stop offset="100%" stop-color="#2563eb" />
            </linearGradient>
          </defs>
          <path fill="url(#shieldGrad)" d="M16 2L4 7v8c0 7.7 5.1 14.9 12 17 6.9-2.1 12-9.3 12-17V7L16 2z" />
          <path fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M11 16.5l3.2 3.2L21.5 12.5" />
        </svg>
        <div>
          <span class="brand-title">SOC Copilot 后端 API 门户</span>
          <span class="brand-sub">智能安全运营中心 · 统一开放接口与实时诊断面板</span>
        </div>
      </div>

      <div class="top-meta">
        <span class="chip chip-version">v{esc_version}</span>
        <span class="chip" title="ENVIRONMENT={esc_env}">{esc_env_label}</span>
        <span class="chip" id="top-health-chip">
          <span class="status-dot" id="top-health-dot"></span>
          <span id="top-health-text">正在检测健康状态…</span>
        </span>
        <button type="button" class="theme-btn" id="theme-toggle">切换明暗主题</button>
      </div>
    </div>
  </header>

  <main class="container">
    <section class="hero">
      <div class="hero-eyebrow">SECURITY OPERATIONS CENTER · BACKEND SERVICE</div>
      <h1>SOC Copilot 统一接口服务正在运行</h1>
      <p>
        提供安全告警接入与关联分析、案件协同处置、AI 智能研判溯源、SOAR 剧本自动化编排、威胁情报富化与 SIEM 日志检索等全栈后端能力。
        支持在线交互调试，同时保留标准 JSON 响应以兼容脚本与自动化探活。
      </p>
      <div class="actions">
        {hero_actions_html}
      </div>
    </section>

    <section class="kpi-grid" aria-label="服务运行概览">
      <div class="kpi-card">
        <div class="kpi-head">
          <span>服务运行状态</span>
          <button type="button" class="mini-btn" id="refresh-health-btn">刷新探活</button>
        </div>
        <div class="kpi-value" id="kpi-status">检测中…</div>
        <div class="kpi-sub" id="kpi-uptime">正在请求 /api/v1/health</div>
      </div>

      <div class="kpi-card">
        <div class="kpi-head">
          <span>核心组件连通性</span>
          <span>DB / Redis</span>
        </div>
        <div class="kpi-value" id="kpi-deps">--</div>
        <div class="kpi-sub" id="kpi-deps-detail">等待组件健康指标…</div>
      </div>

      <div class="kpi-card">
        <div class="kpi-head">
          <span>已注册 API 端点</span>
          <span>HTTP + WS</span>
        </div>
        <div class="kpi-value">{catalog["total_endpoints"]}</div>
        <div class="kpi-sub">{method_summary_text}</div>
      </div>

      <div class="kpi-card">
        <div class="kpi-head">
          <span>功能模块与认证</span>
          <span>安全启用</span>
        </div>
        <div class="kpi-value">{catalog["module_count"]} 模块</div>
        <div class="kpi-sub">JWT Cookie · API Key · CSRF 防护</div>
      </div>
    </section>

    <section aria-label="接口模块目录">
      <div class="section-header">
        <div>
          <h2 class="section-title">接口能力目录</h2>
          <p class="section-sub">实时自检 FastAPI 路由表生成，支持按业务域筛选或按路径关键字快速检索</p>
        </div>
        <input
          type="search"
          id="module-search"
          class="search-box"
          placeholder="搜索模块、标签或路径（如 alerts / playbook / ai / siem）…"
          autocomplete="off"
        />
      </div>

      <div class="filter-bar" id="domain-filters">
        {"".join(domain_buttons_html)}
      </div>

      <div class="module-grid" id="module-grid">
        {"".join(module_cards_html)}
      </div>

      <div class="empty-state" id="empty-state">
        未找到匹配的接口模块，请尝试更换关键字或点击“全部模块”重置筛选。
      </div>
    </section>

    <section aria-label="开发者快速接入">
      <div class="section-header">
        <div>
          <h2 class="section-title">开发者快速接入指南</h2>
          <p class="section-sub">标准前缀 <code>/api/v1/*</code>（同时兼容旧版 <code>/api/*</code> 原地转发）</p>
        </div>
      </div>

      <div class="guide-grid">
        <div class="guide-card">
          <div class="guide-head">
            <h3>1. 服务健康检查</h3>
            <button type="button" class="mini-btn copy-btn" data-copy="{html.escape(curl_health, quote=True)}">复制命令</button>
          </div>
          <p>免认证访问，返回数据库、Redis 与令牌黑名单的实时延迟及运行状态。</p>
          <pre class="code-block">{html.escape(curl_health)}</pre>
        </div>

        <div class="guide-card">
          <div class="guide-head">
            <h3>2. 登录并获取会话 Cookie</h3>
            <button type="button" class="mini-btn copy-btn" data-copy="{html.escape(curl_login, quote=True)}">复制命令</button>
          </div>
          <p>登录成功后将写入 HttpOnly 令牌；亦可在后台签发 <code>X-API-Key</code> 用于自动化集成。</p>
          <pre class="code-block">{html.escape(curl_login)}</pre>
        </div>

        <div class="guide-card">
          <div class="guide-head">
            <h3>3. 获取 JSON 根元数据</h3>
            <button type="button" class="mini-btn copy-btn" data-copy="{html.escape(curl_json, quote=True)}">复制命令</button>
          </div>
          <p>脚本或监控探针通过 <code>Accept: application/json</code> 或 <code>/?format=json</code> 获取兼容 JSON。</p>
          <pre class="code-block">{html.escape(curl_json)}</pre>
        </div>
      </div>
    </section>

    <footer class="footer">
      <div>SOC Copilot API v{esc_version} · 安全运营中心后端服务</div>
      <div class="footer-links">
        <a href="/?format=json">JSON 原始输出</a>
        <a href="/api/v1/health">详细健康检查</a>
        <a href="/health/ready">就绪探针</a>
        {('<a href="/docs">Swagger UI</a><a href="/redoc">ReDoc</a><a href="/openapi.json">OpenAPI Schema</a>' if docs_enabled else '')}
        <a href="{safe_frontend}" target="_blank" rel="noopener">前端控制台 ↗</a>
      </div>
    </footer>
  </main>

  <script nonce="{nonce}">
    (function () {{
      var rootEl = document.documentElement;
      var savedTheme = "";
      try {{
        savedTheme = window.localStorage.getItem("soc_api_portal_theme") || "";
      }} catch (e) {{}}
      if (savedTheme === "light") {{
        rootEl.setAttribute("data-theme", "light");
      }}

      var themeBtn = document.getElementById("theme-toggle");
      if (themeBtn) {{
        themeBtn.addEventListener("click", function () {{
          var isLight = rootEl.getAttribute("data-theme") === "light";
          if (isLight) {{
            rootEl.removeAttribute("data-theme");
            try {{ window.localStorage.setItem("soc_api_portal_theme", "dark"); }} catch (e) {{}}
          }} else {{
            rootEl.setAttribute("data-theme", "light");
            try {{ window.localStorage.setItem("soc_api_portal_theme", "light"); }} catch (e) {{}}
          }}
        }});
      }}

      function formatUptime(sec) {{
        if (typeof sec !== "number" || !isFinite(sec)) return "未知";
        var total = Math.max(0, Math.floor(sec));
        var d = Math.floor(total / 86400);
        var h = Math.floor((total % 86400) / 3600);
        var m = Math.floor((total % 3600) / 60);
        var s = total % 60;
        if (d > 0) return d + "天 " + h + "小时 " + m + "分";
        if (h > 0) return h + "小时 " + m + "分 " + s + "秒";
        if (m > 0) return m + "分 " + s + "秒";
        return s + "秒";
      }}

      function formatCompStatus(comp) {{
        if (!comp) return "未知";
        var map = {{ ok: "正常", degraded: "降级", error: "异常", disabled: "未启用" }};
        var label = map[comp.status] || comp.status;
        if (typeof comp.latency_ms === "number") {{
          return label + " (" + comp.latency_ms.toFixed(1) + "ms)";
        }}
        return label;
      }}

      async function probeHealth() {{
        var topDot = document.getElementById("top-health-dot");
        var topText = document.getElementById("top-health-text");
        var kpiStatus = document.getElementById("kpi-status");
        var kpiUptime = document.getElementById("kpi-uptime");
        var kpiDeps = document.getElementById("kpi-deps");
        var kpiDepsDetail = document.getElementById("kpi-deps-detail");

        var start = performance.now();
        try {{
          var res = await fetch("/api/v1/health", {{ headers: {{ Accept: "application/json" }} }});
          var elapsed = Math.round(performance.now() - start);
          if (!res.ok) throw new Error("HTTP " + res.status);
          var data = await res.json();
          var status = data.status || "ok";
          var statusMap = {{ ok: "运行正常", degraded: "部分降级", error: "服务异常" }};
          var cls = status === "ok" ? "is-ok" : (status === "degraded" ? "is-warn" : "is-err");

          if (topDot) {{
            topDot.className = "status-dot " + cls;
          }}
          if (topText) {{
            topText.textContent = (statusMap[status] || status) + " · " + elapsed + "ms";
          }}
          if (kpiStatus) {{
            kpiStatus.className = "kpi-value " + cls;
            kpiStatus.textContent = statusMap[status] || status;
          }}
          if (kpiUptime) {{
            kpiUptime.textContent = "已持续运行 " + formatUptime(data.uptime_seconds) + " · 响应 " + elapsed + "ms";
          }}

          var comps = data.components || {{}};
          var db = comps.database;
          var redis = comps.redis;
          var allOk = db && db.status === "ok" && (!redis || redis.status === "ok" || redis.status === "disabled");
          if (kpiDeps) {{
            kpiDeps.className = "kpi-value " + (allOk ? "is-ok" : "is-warn");
            kpiDeps.textContent = allOk ? "全部就绪" : "需关注";
          }}
          if (kpiDepsDetail) {{
            kpiDepsDetail.textContent = "DB: " + formatCompStatus(db) + " · Redis: " + formatCompStatus(redis);
          }}
        }} catch (err) {{
          if (topDot) topDot.className = "status-dot is-err";
          if (topText) topText.textContent = "健康检测失败";
          if (kpiStatus) {{
            kpiStatus.className = "kpi-value is-err";
            kpiStatus.textContent = "检测失败";
          }}
          if (kpiUptime) {{
            kpiUptime.textContent = String(err && err.message ? err.message : err);
          }}
        }}
      }}

      var refreshBtn = document.getElementById("refresh-health-btn");
      if (refreshBtn) {{
        refreshBtn.addEventListener("click", probeHealth);
      }}
      probeHealth();

      // Domain filter + search
      var activeDomain = "all";
      var searchInput = document.getElementById("module-search");
      var filterContainer = document.getElementById("domain-filters");
      var cards = Array.prototype.slice.call(document.querySelectorAll(".module-card"));
      var emptyState = document.getElementById("empty-state");

      function applyFilters() {{
        var q = searchInput ? searchInput.value.trim().toLowerCase() : "";
        var visible = 0;
        cards.forEach(function (card) {{
          var dom = card.getAttribute("data-domain") || "";
          var blob = card.getAttribute("data-search") || "";
          var matchDomain = activeDomain === "all" || dom === activeDomain;
          var matchQuery = !q || blob.indexOf(q) !== -1;
          if (matchDomain && matchQuery) {{
            card.classList.remove("is-hidden");
            visible += 1;
          }} else {{
            card.classList.add("is-hidden");
          }}
        }});
        if (emptyState) {{
          if (visible === 0) emptyState.classList.add("is-visible");
          else emptyState.classList.remove("is-visible");
        }}
      }}

      if (filterContainer) {{
        filterContainer.addEventListener("click", function (ev) {{
          var btn = ev.target.closest(".filter-pill");
          if (!btn) return;
          activeDomain = btn.getAttribute("data-domain") || "all";
          filterContainer.querySelectorAll(".filter-pill").forEach(function (el) {{
            el.classList.toggle("is-active", el === btn);
          }});
          applyFilters();
        }});
      }}

      if (searchInput) {{
        searchInput.addEventListener("input", applyFilters);
      }}

      // Copy buttons
      document.querySelectorAll(".copy-btn").forEach(function (btn) {{
        btn.addEventListener("click", function () {{
          var text = btn.getAttribute("data-copy") || "";
          if (!text) return;
          var original = btn.textContent;
          var done = function () {{
            btn.textContent = "已复制 ✓";
            setTimeout(function () {{ btn.textContent = original; }}, 1500);
          }};
          if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(text).then(done).catch(function () {{
              btn.textContent = "请手动复制";
              setTimeout(function () {{ btn.textContent = original; }}, 1500);
            }});
          }} else {{
            btn.textContent = "请手动复制";
            setTimeout(function () {{ btn.textContent = original; }}, 1500);
          }}
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def _render_docs_topbar(active: str, version: str, frontend_url: str) -> str:
    """Shared branded navigation bar for Swagger UI and ReDoc pages."""
    esc_version = html.escape(version, quote=True)
    safe_frontend = html.escape(_safe_url(frontend_url), quote=True)
    swagger_cls = "nav-link is-active" if active == "swagger" else "nav-link"
    redoc_cls = "nav-link is-active" if active == "redoc" else "nav-link"
    return f"""
  <nav class="soc-docs-nav">
    <div class="soc-docs-nav-left">
      <a class="soc-docs-brand" href="/">
        <svg width="24" height="24" viewBox="0 0 32 32" aria-hidden="true">
          <defs>
            <linearGradient id="navShield" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="#06b6d4" />
              <stop offset="100%" stop-color="#2563eb" />
            </linearGradient>
          </defs>
          <path fill="url(#navShield)" d="M16 2L4 7v8c0 7.7 5.1 14.9 12 17 6.9-2.1 12-9.3 12-17V7L16 2z" />
          <path fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" d="M11 16.5l3.2 3.2L21.5 12.5" />
        </svg>
        <span>SOC Copilot API</span>
        <span class="soc-docs-ver">v{esc_version}</span>
      </a>
      <a class="nav-link" href="/">← 返回 API 门户</a>
      <a class="{swagger_cls}" href="/docs">Swagger 交互调试</a>
      <a class="{redoc_cls}" href="/redoc">ReDoc 接口规范</a>
    </div>
    <div class="soc-docs-nav-right">
      <a class="nav-link" href="/openapi.json" target="_blank" rel="noopener">OpenAPI JSON</a>
      <a class="nav-link nav-console" href="{safe_frontend}" target="_blank" rel="noopener">前端控制台 ↗</a>
    </div>
  </nav>
"""


_DOCS_NAV_CSS = """
    .soc-docs-nav {
      position: sticky;
      top: 0;
      z-index: 1000;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 12px;
      padding: 10px 22px;
      background: #0b1220;
      border-bottom: 1px solid rgba(148, 163, 184, 0.18);
      font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, -apple-system, sans-serif;
    }
    .soc-docs-nav-left, .soc-docs-nav-right {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .soc-docs-brand {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      color: #f8fafc;
      font-weight: 700;
      font-size: 14.5px;
      text-decoration: none;
      margin-right: 8px;
    }
    .soc-docs-ver {
      font-size: 11px;
      font-weight: 600;
      color: #38bdf8;
      background: rgba(56, 189, 248, 0.14);
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 999px;
      padding: 1px 8px;
    }
    .soc-docs-nav .nav-link {
      color: #cbd5e1;
      text-decoration: none;
      font-size: 12.5px;
      font-weight: 600;
      padding: 5px 11px;
      border-radius: 8px;
      border: 1px solid transparent;
      transition: background 0.14s ease, color 0.14s ease, border-color 0.14s ease;
    }
    .soc-docs-nav .nav-link:hover {
      color: #ffffff;
      background: rgba(148, 163, 184, 0.14);
    }
    .soc-docs-nav .nav-link.is-active {
      color: #38bdf8;
      background: rgba(56, 189, 248, 0.14);
      border-color: rgba(56, 189, 248, 0.35);
    }
    .soc-docs-nav .nav-console {
      color: #ffffff;
      background: linear-gradient(135deg, #0ea5e9, #2563eb);
    }
"""


def render_swagger_ui_html(
    *,
    openapi_url: str,
    title: str,
    version: str,
    frontend_url: str,
) -> str:
    """Render branded, Chinese-friendly Swagger UI page."""
    esc_title = html.escape(title)
    openapi_json_str = json.dumps(openapi_url)
    nav_html = _render_docs_topbar("swagger", version, frontend_url)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc_title}</title>
  <link rel="icon" type="image/svg+xml" href="{_FAVICON_DATA_URI}" />
  <link rel="stylesheet" type="text/css" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css" />
  <style>
    html, body {{
      margin: 0;
      padding: 0;
      background: #f8fafc;
      font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, -apple-system, sans-serif;
    }}
    {_DOCS_NAV_CSS}
    .swagger-ui .topbar {{ display: none; }}
    .swagger-ui {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 12px 20px 48px;
      font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, -apple-system, sans-serif;
    }}
    .swagger-ui .info .title {{
      font-family: inherit;
      font-weight: 800;
      color: #0f172a;
    }}
    .swagger-ui .opblock-tag {{
      border-radius: 10px;
      padding: 10px 14px;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      margin-bottom: 10px;
    }}
    .swagger-ui .opblock {{
      border-radius: 10px;
      box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
    }}
    .swagger-ui .scheme-container {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      box-shadow: none;
      margin: 16px 0;
      padding: 16px 20px;
    }}
    .swagger-ui .filter-container {{
      background: transparent;
      padding: 8px 0 12px;
      margin: 0;
    }}
    .swagger-ui .filter-container .operation-filter-input {{
      border: 1px solid #cbd5e1;
      border-radius: 10px;
      padding: 9px 14px;
      font-size: 13.5px;
      background: #ffffff;
    }}
  </style>
</head>
<body>
  {nav_html}
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.ui = SwaggerUIBundle({{
      url: {openapi_json_str},
      dom_id: "#swagger-ui",
      deepLinking: true,
      displayRequestDuration: true,
      docExpansion: "none",
      filter: true,
      persistAuthorization: true,
      defaultModelsExpandDepth: 1,
      tryItOutEnabled: true,
      presets: [
        SwaggerUIBundle.presets.apis,
        SwaggerUIBundle.SwaggerUIStandalonePreset
      ],
      layout: "BaseLayout"
    }});
  </script>
</body>
</html>
"""


def render_redoc_html(
    *,
    openapi_url: str,
    title: str,
    version: str,
    frontend_url: str,
) -> str:
    """Render branded, Chinese-friendly ReDoc page."""
    esc_title = html.escape(title)
    esc_openapi_url = html.escape(openapi_url, quote=True)
    nav_html = _render_docs_topbar("redoc", version, frontend_url)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc_title}</title>
  <link rel="icon" type="image/svg+xml" href="{_FAVICON_DATA_URI}" />
  <style>
    html, body {{
      margin: 0;
      padding: 0;
      background: #ffffff;
      font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, -apple-system, sans-serif;
    }}
    {_DOCS_NAV_CSS}
  </style>
</head>
<body>
  {nav_html}
  <redoc
    spec-url="{esc_openapi_url}"
    hide-download-button="false"
    expand-responses="200,201"
    native-scrollbars="true"
  ></redoc>
  <script src="https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"></script>
</body>
</html>
"""
