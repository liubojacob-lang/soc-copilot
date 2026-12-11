#!/usr/bin/env python3
"""
Wazuh 日志转发器
将 Wazuh 告警转发到 SOC Copilot 后端 API
"""

import asyncio
from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional

import httpx

try:
    from elasticsearch import AsyncElasticsearch
except ImportError:  # pragma: no cover - optional when running without ES client
    AsyncElasticsearch = None  # type: ignore[assignment]

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class WazuhLogForwarder:
    """Wazuh 日志转发器"""

    def __init__(self):
        # 配置
        self.wazuh_api_url = os.getenv('WAZUH_API_URL', 'http://wazuh-manager:55000').rstrip('/')
        self.wazuh_username = os.getenv('WAZUH_API_USERNAME', 'wazuh-wui')
        # 凭据必须显式注入：'wazuh-wui' 是 Wazuh 出厂默认口令，静默使用它
        # 等于带着默认弱口令去连生产 API。
        self.wazuh_password = os.getenv('WAZUH_API_PASSWORD')
        if not self.wazuh_password:
            raise SystemExit(
                "WAZUH_API_PASSWORD is not set. Refusing to start with "
                "default/empty credentials."
            )
        self.wazuh_verify_certs = os.getenv('WAZUH_VERIFY_CERTS', 'true').lower() == 'true'
        self.wazuh_alerts_file = os.getenv('WAZUH_ALERTS_FILE', '').strip()

        self.soc_api_url = os.getenv('SOC_COPILOT_API_URL', 'http://soc-copilot-backend:8000').rstrip('/')
        self.soc_api_key = os.getenv('SOC_COPILOT_API_KEY', '')

        self.es_url = os.getenv('ELASTICSEARCH_URL', 'http://elasticsearch:9200')
        self.es_username = os.getenv('ELASTICSEARCH_USERNAME', 'elastic')
        # 凭据必须显式注入：默认 'changeme' 会让误配静默地用弱口令打生产 ES。
        self.es_password = os.getenv('ELASTICSEARCH_PASSWORD')
        if not self.es_password:
            raise SystemExit(
                "ELASTICSEARCH_PASSWORD is not set. Refusing to start with "
                "default/empty credentials."
            )
        # TLS 校验默认开启；仅在内网自签环境显式设置 ES_VERIFY_CERTS=false 关闭
        self.es_verify_certs = os.getenv('ES_VERIFY_CERTS', 'true').lower() == 'true'

        # 客户端
        self.http_client = httpx.AsyncClient(timeout=30.0)
        self.wazuh_http_client = httpx.AsyncClient(
            timeout=30.0, verify=self.wazuh_verify_certs
        )
        self.es_client: Optional[AsyncElasticsearch] = None

        # 配置
        self.poll_interval = int(os.getenv('POLL_INTERVAL', '30'))  # 秒
        self.alert_time_window = os.getenv('ALERT_TIME_WINDOW', 'now-5m')
        self.batch_size = int(os.getenv('BATCH_SIZE', '100'))
        self.dedup_cache_size = int(os.getenv('DEDUP_CACHE_SIZE', '10000'))

        # 游标与去重状态（防止轮询时间窗口重叠导致重复投递）
        self._last_timestamp: Optional[str] = None
        self._seen_alert_ids: "OrderedDict[str, None]" = OrderedDict()
        self._alerts_file_offset: int = 0
        self._wazuh_jwt_token: Optional[str] = None
        self._wazuh_fallback_warned: bool = False

    def _alert_dedup_key(self, alert: Dict) -> str:
        """Compute a stable deduplication key for a Wazuh alert."""
        alert_id = alert.get('id')
        if alert_id:
            return str(alert_id)
        ts = alert.get('@timestamp') or alert.get('timestamp') or ''
        rule_id = (alert.get('rule') or {}).get('id', '')
        agent_id = (alert.get('agent') or {}).get('id', '')
        full_log = alert.get('full_log') or ''
        digest = hashlib.sha256(
            f"{ts}|{rule_id}|{agent_id}|{full_log}".encode("utf-8", errors="replace")
        ).hexdigest()[:24]
        return f"wazuh-{digest}"

    def _is_seen(self, key: str) -> bool:
        return key in self._seen_alert_ids

    def _mark_seen(self, key: str) -> None:
        self._seen_alert_ids[key] = None
        self._seen_alert_ids.move_to_end(key)
        while len(self._seen_alert_ids) > self.dedup_cache_size:
            self._seen_alert_ids.popitem(last=False)

    def _advance_cursor(self, timestamp: Optional[str]) -> None:
        if not timestamp:
            return
        if self._last_timestamp is None or timestamp > self._last_timestamp:
            self._last_timestamp = timestamp

    async def close(self) -> None:
        """Gracefully close HTTP and Elasticsearch clients."""
        if self.es_client is not None:
            try:
                await self.es_client.close()
            except Exception as e:
                logger.warning(f"关闭 Elasticsearch 客户端时出错: {e}")
            finally:
                self.es_client = None

        for client_name, client in (
            ("SOC HTTP", self.http_client),
            ("Wazuh HTTP", self.wazuh_http_client),
        ):
            try:
                await client.aclose()
            except Exception as e:
                logger.warning(f"关闭 {client_name} 客户端时出错: {e}")

    async def start(self):
        """启动转发器"""
        logger.info("=" * 60)
        logger.info("Wazuh 日志转发器启动")
        logger.info("=" * 60)
        logger.info(f"Wazuh API: {self.wazuh_api_url}")
        logger.info(f"SOC Copilot API: {self.soc_api_url}")
        logger.info(f"Elasticsearch: {self.es_url}")
        logger.info(f"轮询间隔: {self.poll_interval}秒")
        logger.info("")

        try:
            # 初始化 Elasticsearch 客户端
            try:
                if AsyncElasticsearch is None:
                    raise RuntimeError("elasticsearch package is not installed")
                self.es_client = AsyncElasticsearch(
                    [self.es_url],
                    basic_auth=(self.es_username, self.es_password),
                    verify_certs=self.es_verify_certs,
                    request_timeout=30
                )

                # 测试连接
                info = await self.es_client.info()
                logger.info(f"已连接到 Elasticsearch: {info['cluster_name']}")

            except Exception as e:
                logger.error(f"无法连接到 Elasticsearch: {e}")
                logger.info("将使用 Wazuh 备用数据源")
                if self.es_client is not None:
                    try:
                        await self.es_client.close()
                    except Exception:
                        pass
                self.es_client = None

            # 启动转发循环
            await self.run_forwarding_loop()
        finally:
            await self.close()

    async def run_forwarding_loop(self):
        """运行转发循环"""
        logger.info("开始转发告警...")

        while True:
            try:
                # 1. 获取新告警
                alerts = await self.fetch_new_alerts()

                if alerts:
                    logger.info(f"📊 获取到 {len(alerts)} 个新告警")

                    # 2. 转发到 SOC Copilot
                    stats = await self.forward_to_soc(alerts)

                    # 3. 统计
                    success_count = stats.get('success', 0)
                    fail_count = stats.get('failed', 0)
                    skipped_count = stats.get('skipped', 0)

                    if success_count > 0:
                        logger.info(f"✅ 成功转发: {success_count}/{len(alerts)}")
                    if skipped_count > 0:
                        logger.debug(f"⏭️ 跳过重复告警: {skipped_count}/{len(alerts)}")
                    if fail_count > 0:
                        logger.warning(f"❌ 转发失败: {fail_count}/{len(alerts)}")
                else:
                    logger.debug("无新告警")

                # 4. 等待下一次轮询
                await asyncio.sleep(self.poll_interval)

            except asyncio.CancelledError:
                logger.info("收到停止信号，退出转发循环")
                raise
            except Exception as e:
                logger.error(f"转发循环错误: {e}")
                await asyncio.sleep(60)  # 错误后等待1分钟

    async def fetch_new_alerts(self) -> List[Dict]:
        """从 Elasticsearch 获取新告警（使用时间游标与去重）"""
        if not self.es_client:
            return await self.fetch_from_wazuh_api()

        try:
            range_start = self._last_timestamp or self.alert_time_window
            query = {
                "query": {
                    "range": {
                        "@timestamp": {
                            "gte": range_start
                        }
                    }
                },
                "size": self.batch_size,
                "sort": [{"@timestamp": {"order": "asc"}}]
            }

            response = await self.es_client.search(
                index="wazuh-alerts-*",
                body=query
            )

            hits = response['hits']['hits']
            alerts = []
            for hit in hits:
                source = hit['_source']
                dedup_key = self._alert_dedup_key(source)
                if not self._is_seen(dedup_key):
                    alerts.append(source)

            logger.debug(f"从 Elasticsearch 获取 {len(alerts)} 个未处理告警")
            return alerts

        except Exception as e:
            logger.error(f"从 Elasticsearch 获取告警失败: {e}")
            # 降级到 Wazuh 备用路径
            return await self.fetch_from_wazuh_api()

    async def _authenticate_wazuh_api(self) -> Optional[str]:
        """Authenticate against Wazuh Manager API using JWT endpoint."""
        try:
            resp = await self.wazuh_http_client.post(
                f"{self.wazuh_api_url}/security/user/authenticate",
                auth=(self.wazuh_username, self.wazuh_password),
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                token = (data.get("data") or {}).get("token")
                if token:
                    self._wazuh_jwt_token = token
                    return token
            logger.error(f"Wazuh Manager JWT 认证失败: HTTP {resp.status_code}")
        except Exception as e:
            logger.error(f"Wazuh Manager JWT 认证异常: {e}")
        return None

    def _read_alerts_from_file(self) -> List[Dict]:
        """Tail new JSON lines from WAZUH_ALERTS_FILE (e.g. alerts.json)."""
        alerts_path = Path(self.wazuh_alerts_file)
        if not alerts_path.is_file():
            logger.warning(f"配置的 WAZUH_ALERTS_FILE 不存在: {self.wazuh_alerts_file}")
            return []

        file_size = alerts_path.stat().st_size
        if file_size < self._alerts_file_offset:
            # Log rotated
            self._alerts_file_offset = 0

        alerts: List[Dict] = []
        with alerts_path.open("r", encoding="utf-8", errors="replace") as fh:
            fh.seek(self._alerts_file_offset)
            while len(alerts) < self.batch_size:
                line = fh.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                dedup_key = self._alert_dedup_key(record)
                if not self._is_seen(dedup_key):
                    alerts.append(record)
            self._alerts_file_offset = fh.tell()

        return alerts

    async def fetch_from_wazuh_api(self) -> List[Dict]:
        """Wazuh 备用数据源：优先读取 WAZUH_ALERTS_FILE，否则通过 JWT 探活并提示。

        Wazuh Manager REST API 使用 JWT 鉴权且不提供原始告警检索端点
        （原始告警存储在 Wazuh Indexer/Elasticsearch 或本地 alerts.json）。
        """
        if self.wazuh_alerts_file:
            return self._read_alerts_from_file()

        token = self._wazuh_jwt_token or await self._authenticate_wazuh_api()
        if token:
            try:
                resp = await self.wazuh_http_client.get(
                    f"{self.wazuh_api_url}/manager/status",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=15.0,
                )
                if resp.status_code == 401:
                    self._wazuh_jwt_token = None
                    token = await self._authenticate_wazuh_api()
                elif resp.status_code == 200 and not self._wazuh_fallback_warned:
                    logger.warning(
                        "Wazuh Manager API JWT 探活正常，但 Wazuh Manager API 不提供历史告警查询端点；"
                        "请恢复 Elasticsearch/Wazuh Indexer 连接或配置 WAZUH_ALERTS_FILE（如 alerts.json）以继续拉取告警。"
                    )
                    self._wazuh_fallback_warned = True
            except Exception as e:
                logger.error(f"Wazuh Manager API 健康探活失败: {e}")

        return []

    async def forward_to_soc(self, alerts: List[Dict]) -> Dict[str, int]:
        """转发告警到 SOC Copilot"""
        stats = {'success': 0, 'failed': 0, 'skipped': 0}

        for alert in alerts:
            dedup_key = self._alert_dedup_key(alert)
            if self._is_seen(dedup_key):
                stats['skipped'] += 1
                continue

            try:
                # 转换格式
                soc_alert = self.convert_to_soc_format(alert)

                # 发送到 SOC Copilot
                success = await self.send_alert_to_soc(soc_alert)

                if success:
                    stats['success'] += 1
                    self._mark_seen(dedup_key)
                    self._advance_cursor(
                        alert.get('@timestamp') or alert.get('timestamp')
                    )
                    logger.debug(f"✅ 告警转发成功: {dedup_key}")
                else:
                    stats['failed'] += 1
                    logger.warning(f"❌ 告警转发失败: {dedup_key}")

            except Exception as e:
                logger.error(f"转发告警异常: {e}")
                stats['failed'] += 1

        return stats

    async def send_alert_to_soc(self, alert: Dict) -> bool:
        """发送告警到 SOC Copilot API"""
        try:
            headers = {}
            if self.soc_api_key:
                headers['X-API-Key'] = self.soc_api_key

            response = await self.http_client.post(
                f"{self.soc_api_url}/api/v1/security-alerts/ingest",
                json=alert,
                headers=headers,
                timeout=10.0
            )

            if response.status_code in [200, 201]:
                return True
            else:
                logger.error(f"SOC API 返回错误: {response.status_code} - {response.text}")
                return False

        except Exception as e:
            logger.error(f"发送告警到 SOC 失败: {e}")
            return False

    def convert_to_soc_format(self, wazuh_alert: Dict) -> Dict:
        """转换 Wazuh 告警为 SOC Copilot 格式"""
        rule = wazuh_alert.get('rule', {})
        agent = wazuh_alert.get('agent', {})
        src_ip = wazuh_alert.get('src_ip')
        dst_ip = wazuh_alert.get('dst_ip')
        timestamp = (
            wazuh_alert.get('@timestamp')
            or wazuh_alert.get('timestamp')
            or datetime.now(timezone.utc).isoformat()
        )
        event_id = self._alert_dedup_key(wazuh_alert)

        return {
            "source": "wazuh",
            "event_id": event_id,
            "timestamp": timestamp,
            "event_type": self.map_event_type(rule),
            "severity": self.map_severity(rule.get('level', 0)),
            "title": rule.get('description', 'Security Alert'),
            "description": self.generate_description(wazuh_alert),
            "source_ip": src_ip,
            "destination_ip": dst_ip,
            "protocol": wazuh_alert.get('protocol'),
            "agent_name": agent.get('name'),
            "agent_id": agent.get('id'),
            "agent_ip": agent.get('ip'),
            "rule_id": str(rule.get('id')) if rule.get('id') is not None else None,
            "rule_level": rule.get('level'),
            "rule_groups": rule.get('groups', []),
            "rule_mitre": self.extract_mitre_tactics(rule),
            "full_log": wazuh_alert.get('full_log'),
            "location": wazuh_alert.get('location'),
            "geoip": wazuh_alert.get('geoip'),
            "raw_data": wazuh_alert
        }

    def map_event_type(self, rule: Dict) -> str:
        """映射事件类型"""
        groups = rule.get('groups', [])

        group_mapping = {
            'web': 'web_attack',
            'web_attack': 'web_attack',
            'authentication': 'authentication',
            'authentication_failed': 'authentication',
            'malware': 'malware',
            'malicious_code': 'malware',
            'scan': 'reconnaissance',
            'reconnaissance': 'reconnaissance',
            'policy': 'policy_violation',
            'policy_violation': 'policy_violation',
            'ids': 'intrusion_detection',
            'firewall': 'firewall',
            'suspicious': 'suspicious_activity'
        }

        for group in groups:
            if group in group_mapping:
                return group_mapping[group]

        return 'other'

    def map_severity(self, level: int) -> str:
        """映射严重级别"""
        if level >= 15:
            return 'critical'
        elif level >= 12:
            return 'high'
        elif level >= 8:
            return 'medium'
        elif level >= 4:
            return 'low'
        else:
            return 'info'

    def generate_description(self, alert: Dict) -> str:
        """生成告警描述"""
        parts = []

        # 规则信息
        rule = alert.get('rule', {})
        parts.append(f"Rule: {rule.get('description', 'Unknown')}")

        # 代理信息
        agent = alert.get('agent', {})
        if agent.get('name'):
            parts.append(f"Agent: {agent.get('name')} ({agent.get('id')})")

        # 网络信息
        src_ip = alert.get('src_ip')
        dst_ip = alert.get('dst_ip')
        if src_ip:
            parts.append(f"Source: {src_ip}")
        if dst_ip:
            parts.append(f"Destination: {dst_ip}")

        # 地理位置
        geoip = alert.get('geoip')
        if geoip and geoip.get('country_name'):
            parts.append(f"Country: {geoip.get('country_name')}")

        # 日志
        full_log = alert.get('full_log')
        if full_log:
            log_preview = full_log[:200] + "..." if len(full_log) > 200 else full_log
            parts.append(f"Log: {log_preview}")

        return " | ".join(parts)

    def extract_mitre_tactics(self, rule: Dict) -> List[str]:
        """提取 MITRE ATT&CK 战术"""
        mitre = rule.get('mitre', {})
        tactics = mitre.get('tactics') or mitre.get('tactic') or []
        techniques = mitre.get('techniques') or mitre.get('id') or []

        all_techniques: List[str] = []
        for item in tactics:
            if isinstance(item, str) and item:
                all_techniques.append(item)
        for item in techniques:
            if isinstance(item, dict):
                tid = item.get('id', '')
                if tid:
                    all_techniques.append(tid)
            elif isinstance(item, str) and item:
                all_techniques.append(item)

        return sorted(set(all_techniques))


async def main():
    """主函数"""
    forwarder = WazuhLogForwarder()
    try:
        await forwarder.start()
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("Wazuh 日志转发器已停止")


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
