"""
Playbook Marketplace Service
Community-driven playbook sharing platform
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any

from core.logger import get_logger

logger = get_logger(__name__)


class PlaybookCategory(Enum):
    """Playbook categories."""

    MALWARE_RESPONSE = "malware_response"
    PHISHING = "phishing"
    DATA_BREACH = "data_breach"
    RANSOMWARE = "ransomware"
    NETWORK_INTRUSION = "network_intrusion"
    INSIDER_THREAT = "insider_threat"
    COMPLIANCE = "compliance"
    CUSTOM = "custom"


class PlaybookDifficulty(Enum):
    """Playbook difficulty levels."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


@dataclass
class PlaybookReview:
    """Playbook review/rating."""

    id: str
    playbook_id: str
    user_id: str
    username: str
    rating: int  # 1-5
    comment: str
    created_at: datetime


@dataclass
class MarketplacePlaybook:
    """Playbook in marketplace."""

    id: str
    name: str
    description: str
    version: str
    category: PlaybookCategory
    difficulty: PlaybookDifficulty
    author: str
    author_id: str
    tags: list[str]

    # Stats
    download_count: int
    rating_average: float
    rating_count: int
    review_count: int

    # Content
    dag_json: dict[str, Any]
    documentation: str

    # Metadata
    created_at: datetime
    updated_at: datetime
    verified: bool
    featured: bool

    # Requirements
    required_plugins: list[str]
    compatible_versions: list[str]


class PlaybookMarketplace:
    """Playbook marketplace engine."""

    def __init__(self):
        self.playbooks: dict[str, MarketplacePlaybook] = {}
        self.reviews: dict[str, list[PlaybookReview]] = {}
        self._initialize_sample_playbooks()

    def _initialize_sample_playbooks(self):
        """Initialize with sample playbooks."""
        sample_playbooks = [
            MarketplacePlaybook(
                id="market_001",
                name="钓鱼邮件自动化响应",
                description="完整的钓鱼邮件事件响应编排剧本，涵盖 IOC 提取、威胁情报研判、恶意指标封禁及受影响用户通知。",
                version="1.2.0",
                category=PlaybookCategory.PHISHING,
                difficulty=PlaybookDifficulty.BEGINNER,
                author="SOC 运营团队",
                author_id="admin",
                tags=["phishing", "email", "ioc", "blocking"],
                download_count=1250,
                rating_average=4.5,
                rating_count=45,
                review_count=12,
                dag_json={
                    "nodes": [
                        {"id": "start", "type": "start", "name": "开始"},
                        {
                            "id": "extract_iocs",
                            "type": "extract_iocs",
                            "name": "提取 IOC 指标",
                        },
                        {
                            "id": "ti_lookup",
                            "type": "ti_lookup_otx",
                            "name": "威胁情报研判",
                        },
                        {
                            "id": "block_iocs",
                            "type": "block_iocs",
                            "name": "封禁恶意 IOC",
                        },
                        {
                            "id": "notify_user",
                            "type": "slack_notify",
                            "name": "通知受影响用户",
                        },
                        {"id": "end", "type": "end", "name": "结束"},
                    ],
                    "edges": [
                        {"source": "start", "target": "extract_iocs"},
                        {"source": "extract_iocs", "target": "ti_lookup"},
                        {"source": "ti_lookup", "target": "block_iocs"},
                        {"source": "block_iocs", "target": "notify_user"},
                        {"source": "notify_user", "target": "end"},
                    ],
                },
                documentation="""# 钓鱼邮件自动化响应剧本

## 概述
本剧本用于自动化处置钓鱼邮件安全事件，缩短从发现到封禁的响应时间。

## 处置步骤
1. 从可疑邮件中自动提取 IOC（URL、发件 IP、附件哈希）
2. 调用威胁情报源进行信誉查询与风险研判
3. 自动阻断确认恶意的 IOC 指标
4. 通知受影响员工与安全值班人员
5. 留存处置记录并生成事件报告

## 前置依赖
- OTX 威胁情报 API 密钥
- Slack / 飞书通知 Webhook
- 防火墙或邮件网关封禁能力
""",
                created_at=datetime.now(),
                updated_at=datetime.now(),
                verified=True,
                featured=True,
                required_plugins=["extract_iocs", "ti_lookup_otx", "slack_notify"],
                compatible_versions=["0.7.0", "0.7.1", "0.7.2"],
            ),
            MarketplacePlaybook(
                id="market_002",
                name="勒索软件应急响应",
                description="针对活跃勒索软件事件的紧急遏制编排剧本，支持一键隔离主机、禁用失陷账号与取证快照留存。",
                version="2.0.0",
                category=PlaybookCategory.RANSOMWARE,
                difficulty=PlaybookDifficulty.ADVANCED,
                author="应急响应专家组",
                author_id="user_002",
                tags=["ransomware", "emergency", "containment", "forensics"],
                download_count=890,
                rating_average=4.8,
                rating_count=32,
                review_count=8,
                dag_json={
                    "nodes": [
                        {"id": "start", "type": "start", "name": "开始"},
                        {
                            "id": "isolate_host",
                            "type": "isolate_host",
                            "name": "隔离受感染主机",
                        },
                        {
                            "id": "disable_account",
                            "type": "disable_account",
                            "name": "禁用失陷账号",
                        },
                        {
                            "id": "snapshot_forensics",
                            "type": "create_snapshot",
                            "name": "创建取证快照",
                        },
                        {
                            "id": "collect_evidence",
                            "type": "collect_logs",
                            "name": "采集日志与证据",
                        },
                        {
                            "id": "analyze_artifacts",
                            "type": "analyze_malware",
                            "name": "恶意样本分析",
                        },
                        {
                            "id": "notify_stakeholders",
                            "type": "slack_notify",
                            "name": "通报应急干系人",
                        },
                        {
                            "id": "create_ticket",
                            "type": "create_ticket",
                            "name": "创建应急工单",
                        },
                        {"id": "end", "type": "end", "name": "结束"},
                    ],
                    "edges": [
                        {"source": "start", "target": "isolate_host"},
                        {"source": "isolate_host", "target": "disable_account"},
                        {"source": "disable_account", "target": "snapshot_forensics"},
                        {"source": "snapshot_forensics", "target": "collect_evidence"},
                        {"source": "collect_evidence", "target": "analyze_artifacts"},
                        {
                            "source": "analyze_artifacts",
                            "target": "notify_stakeholders",
                        },
                        {"source": "notify_stakeholders", "target": "create_ticket"},
                        {"source": "create_ticket", "target": "end"},
                    ],
                },
                documentation="""# 勒索软件应急响应剧本

## 概述
面向活跃勒索软件加密攻击的标准化应急遏制与取证编排流程。

## 紧急处置动作
1. 立即对受感染主机实施网络隔离，阻断横向传播
2. 禁用关联的失陷账号与异常凭据
3. 创建磁盘与内存取证快照，保全攻击现场
4. 自动采集系统日志与关键证据文件
5. 提交可疑样本开展恶意代码分析

## 通知与协作
- 同步告警至安全应急响应团队
- 上报安全管理层
- 自动创建事件调查工单

## 事后恢复
- 校验洁净备份并实施系统恢复
- 修补入侵入口漏洞
- 更新检测规则与防护策略
""",
                created_at=datetime.now(),
                updated_at=datetime.now(),
                verified=True,
                featured=True,
                required_plugins=["isolate_host", "disable_account", "slack_notify"],
                compatible_versions=["0.7.0", "0.7.1", "0.7.2"],
            ),
            MarketplacePlaybook(
                id="market_003",
                name="数据外泄溯源调查",
                description="针对疑似敏感数据外泄事件的综合调查工作流，串联代理日志分析、DLP 告警核查与影响范围评估。",
                version="1.0.0",
                category=PlaybookCategory.DATA_BREACH,
                difficulty=PlaybookDifficulty.INTERMEDIATE,
                author="数据安全防护团队",
                author_id="user_003",
                tags=["data_exfiltration", "dlp", "investigation", "forensics"],
                download_count=567,
                rating_average=4.3,
                rating_count=23,
                review_count=5,
                dag_json={
                    "nodes": [
                        {"id": "start", "type": "start", "name": "开始"},
                        {
                            "id": "analyze_logs",
                            "type": "analyze_logs",
                            "name": "分析代理与外联日志",
                        },
                        {
                            "id": "check_dlp",
                            "type": "check_dlp_alerts",
                            "name": "核查 DLP 告警",
                        },
                        {
                            "id": "identify_files",
                            "type": "identify_files",
                            "name": "识别被访问敏感文件",
                        },
                        {
                            "id": "assess_impact",
                            "type": "assess_impact",
                            "name": "评估数据泄露影响",
                        },
                        {
                            "id": "generate_report",
                            "type": "generate_report",
                            "name": "生成调查报告",
                        },
                        {"id": "end", "type": "end", "name": "结束"},
                    ],
                    "edges": [
                        {"source": "start", "target": "analyze_logs"},
                        {"source": "analyze_logs", "target": "check_dlp"},
                        {"source": "check_dlp", "target": "identify_files"},
                        {"source": "identify_files", "target": "assess_impact"},
                        {"source": "assess_impact", "target": "generate_report"},
                        {"source": "generate_report", "target": "end"},
                    ],
                },
                documentation="面向数据外泄事件的自动化溯源与影响评估编排剧本。",
                created_at=datetime.now(),
                updated_at=datetime.now(),
                verified=False,
                featured=False,
                required_plugins=["analyze_logs", "check_dlp"],
                compatible_versions=["0.7.0", "0.7.1", "0.7.2"],
            ),
            MarketplacePlaybook(
                id="market_004",
                name="恶意软件沙箱分析与隔离",
                description="自动化恶意样本研判流程，联动沙箱动态分析与终端网络隔离处置。",
                version="1.5.0",
                category=PlaybookCategory.MALWARE_RESPONSE,
                difficulty=PlaybookDifficulty.INTERMEDIATE,
                author="恶意代码研究团队",
                author_id="user_004",
                tags=["malware", "sandbox", "quarantine", "analysis"],
                download_count=2100,
                rating_average=4.7,
                rating_count=89,
                review_count=25,
                dag_json={},
                documentation="集成自动化沙箱分析与终端隔离能力的恶意软件处置剧本。",
                created_at=datetime.now(),
                updated_at=datetime.now(),
                verified=True,
                featured=True,
                required_plugins=["malware_scan", "sandbox", "quarantine"],
                compatible_versions=["0.7.0", "0.7.1", "0.7.2"],
            ),
            MarketplacePlaybook(
                id="market_005",
                name="内部威胁行为调查",
                description="结合 UEBA 用户异常行为分析与敏感数据访问日志，排查内部越权或数据窃取风险。",
                version="1.0.0",
                category=PlaybookCategory.INSIDER_THREAT,
                difficulty=PlaybookDifficulty.ADVANCED,
                author="内部威胁治理团队",
                author_id="user_005",
                tags=["insider_threat", "ueba", "data_access", "investigation"],
                download_count=432,
                rating_average=4.4,
                rating_count=18,
                review_count=4,
                dag_json={},
                documentation="联动 UEBA 基线偏离评分与数据访问审计的内部威胁调查剧本。",
                created_at=datetime.now(),
                updated_at=datetime.now(),
                verified=False,
                featured=False,
                required_plugins=["ueba_analyze", "data_access_log"],
                compatible_versions=["0.7.0", "0.7.1", "0.7.2"],
            ),
            MarketplacePlaybook(
                id="market_006",
                name="GDPR 数据泄露合规响应",
                description="遵循 GDPR 第 33/34 条 72 小时通报要求的个人数据泄露合规评估与响应剧本。",
                version="1.0.0",
                category=PlaybookCategory.COMPLIANCE,
                difficulty=PlaybookDifficulty.INTERMEDIATE,
                author="安全合规团队",
                author_id="user_006",
                tags=["gdpr", "compliance", "data_breach", "notification"],
                download_count=756,
                rating_average=4.6,
                rating_count=28,
                review_count=7,
                dag_json={},
                documentation="面向 GDPR 个人数据泄露事件的合规核查与法定通报响应剧本。",
                created_at=datetime.now(),
                updated_at=datetime.now(),
                verified=True,
                featured=False,
                required_plugins=["gdpr_check", "notification"],
                compatible_versions=["0.7.0", "0.7.1", "0.7.2"],
            ),
        ]

        for playbook in sample_playbooks:
            self.playbooks[playbook.id] = playbook
            self.reviews[playbook.id] = []

        logger.info(f"Initialized marketplace with {len(sample_playbooks)} playbooks")

    async def search_playbooks(
        self,
        query: str | None = None,
        category: PlaybookCategory | None = None,
        difficulty: PlaybookDifficulty | None = None,
        tags: list[str] | None = None,
        min_rating: float | None = None,
        verified_only: bool = False,
        sort_by: str = "rating",  # rating, downloads, newest
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[MarketplacePlaybook], int]:
        """
        Search playbooks in marketplace.

        Args:
            query: Text search query
            category: Filter by category
            difficulty: Filter by difficulty
            tags: Filter by tags
            min_rating: Minimum rating filter
            verified_only: Only verified playbooks
            sort_by: Sort field
            page: Page number
            page_size: Items per page

        Returns:
            (playbooks, total_count)
        """
        results = list(self.playbooks.values())

        # Apply filters
        if query:
            query_lower = query.lower()
            results = [
                p
                for p in results
                if query_lower in p.name.lower()
                or query_lower in p.description.lower()
                or any(query_lower in tag.lower() for tag in p.tags)
            ]

        if category:
            results = [p for p in results if p.category == category]

        if difficulty:
            results = [p for p in results if p.difficulty == difficulty]

        if tags:
            results = [p for p in results if any(tag in p.tags for tag in tags)]

        if min_rating:
            results = [p for p in results if p.rating_average >= min_rating]

        if verified_only:
            results = [p for p in results if p.verified]

        # Sort
        if sort_by == "rating":
            results.sort(
                key=lambda p: (p.rating_average, p.download_count), reverse=True
            )
        elif sort_by == "downloads":
            results.sort(key=lambda p: p.download_count, reverse=True)
        elif sort_by == "newest":
            results.sort(key=lambda p: p.created_at, reverse=True)

        # Paginate
        total = len(results)
        start = (page - 1) * page_size
        end = start + page_size

        return results[start:end], total

    async def get_playbook(self, playbook_id: str) -> MarketplacePlaybook | None:
        """Get playbook by ID."""
        return self.playbooks.get(playbook_id)

    async def download_playbook(
        self, playbook_id: str, user_id: str
    ) -> dict[str, Any] | None:
        """
        Download playbook for local use.

        Args:
            playbook_id: Marketplace playbook ID
            user_id: User downloading

        Returns:
            Playbook definition for import
        """
        playbook = self.playbooks.get(playbook_id)
        if not playbook:
            return None

        # Increment download count
        playbook.download_count += 1

        return {
            "name": f"[Marketplace] {playbook.name}",
            "version": playbook.version,
            "description": playbook.description,
            "dag": playbook.dag_json,
            "metadata": {
                "source": "marketplace",
                "marketplace_id": playbook.id,
                "author": playbook.author,
                "downloaded_at": datetime.now().isoformat(),
                "documentation": playbook.documentation,
            },
        }

    async def submit_review(
        self, playbook_id: str, user_id: str, username: str, rating: int, comment: str
    ) -> bool:
        """
        Submit a review for a playbook.

        Args:
            playbook_id: Playbook ID
            user_id: Reviewer user ID
            username: Reviewer username
            rating: Rating 1-5
            comment: Review comment

        Returns:
            Success status
        """
        if playbook_id not in self.playbooks:
            return False

        if not 1 <= rating <= 5:
            return False

        review = PlaybookReview(
            id=f"review_{len(self.reviews.get(playbook_id, [])) + 1}",
            playbook_id=playbook_id,
            user_id=user_id,
            username=username,
            rating=rating,
            comment=comment,
            created_at=datetime.now(),
        )

        if playbook_id not in self.reviews:
            self.reviews[playbook_id] = []

        self.reviews[playbook_id].append(review)

        # Update playbook stats
        playbook = self.playbooks[playbook_id]
        reviews = self.reviews[playbook_id]
        playbook.rating_count = len(reviews)
        playbook.review_count = len([r for r in reviews if r.comment])
        playbook.rating_average = sum(r.rating for r in reviews) / len(reviews)

        logger.info(f"Review submitted for {playbook_id}: {rating} stars")
        return True

    async def get_playbook_reviews(
        self, playbook_id: str, page: int = 1, page_size: int = 10
    ) -> list[PlaybookReview]:
        """Get reviews for a playbook."""
        reviews = self.reviews.get(playbook_id, [])
        start = (page - 1) * page_size
        end = start + page_size
        return reviews[start:end]

    async def get_categories(self) -> list[dict[str, Any]]:
        """Get playbook categories with counts."""
        categories = {}
        for playbook in self.playbooks.values():
            cat = playbook.category.value
            if cat not in categories:
                categories[cat] = {"count": 0, "name": cat.replace("_", " ").title()}
            categories[cat]["count"] += 1

        return [
            {"id": k, "name": v["name"], "count": v["count"]}
            for k, v in sorted(categories.items())
        ]

    async def get_featured_playbooks(self, limit: int = 5) -> list[MarketplacePlaybook]:
        """Get featured playbooks."""
        featured = [p for p in self.playbooks.values() if p.featured]
        featured.sort(key=lambda p: p.rating_average, reverse=True)
        return featured[:limit]

    async def get_trending_playbooks(self, limit: int = 5) -> list[MarketplacePlaybook]:
        """Get trending playbooks (most downloads in last 30 days)."""
        # In production, calculate based on recent downloads
        # For now, sort by total downloads
        trending = sorted(
            self.playbooks.values(), key=lambda p: p.download_count, reverse=True
        )
        return trending[:limit]


# Global marketplace instance
_marketplace: PlaybookMarketplace | None = None


def get_marketplace() -> PlaybookMarketplace:
    """Get or create global marketplace instance."""
    global _marketplace
    if _marketplace is None:
        _marketplace = PlaybookMarketplace()
    return _marketplace


async def initialize_marketplace():
    """Initialize marketplace on application startup."""
    global _marketplace
    _marketplace = PlaybookMarketplace()
    logger.info("Playbook marketplace initialized")


async def close_marketplace():
    """Cleanup marketplace on application shutdown."""
    global _marketplace
    if _marketplace:
        logger.info("Playbook marketplace closed")
        _marketplace = None
