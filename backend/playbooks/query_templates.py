"""SIEM query templates for Splunk, Elastic KQL, and Microsoft Sentinel KQL."""

from typing import Final

# Time range mappings
TIME_RANGE_MAP: Final[dict[str, dict[str, str]]] = {
    "splunk": {
        "last_1h": "earliest=-1h latest=now",
        "last_24h": "earliest=-24h latest=now",
        "last_7d": "earliest=-7d latest=now",
    },
    "elastic_kql": {
        "last_1h": "@timestamp >= now-1h",
        "last_24h": "@timestamp >= now-24h",
        "last_7d": "@timestamp >= now-7d",
    },
    "sentinel_kql": {
        "last_1h": "where TimeGenerated > ago(1h)",
        "last_24h": "where TimeGenerated > ago(24h)",
        "last_7d": "where TimeGenerated > ago(7d)",
    },
}


def format_time_range(platform: str, time_range: str) -> str:
    """Get formatted time range for platform."""
    return TIME_RANGE_MAP.get(platform, {}).get(time_range, "")


# Common field names for different log sources
FIELD_ALIASES: Final[dict[str, dict[str, list[str]]]] = {
    "dest_ip": ["dest_ip", "dst_ip", "destination_ip", "DestinationIp", "d_ip"],
    "src_ip": ["src_ip", "source_ip", "SourceIp", "s_ip", "ip_address"],
    "dest_port": [
        "dest_port",
        "dst_port",
        "destination_port",
        "DestinationPort",
        "dport",
    ],
    "src_port": ["src_port", "source_port", "SourcePort", "sport"],
    "hostname": ["hostname", "host", "computer_name", "Computer", "dest_host"],
    "user": ["user", "username", "User", "user_name", "account"],
    "domain": ["domain", "dns_query", "query_name", "query"],
    "url": ["url", "request_url", "uri", "full_url"],
    "hash": ["hash", "file_hash", "md5", "sha256", "sha1"],
    "process_name": ["process_name", "process", "process_name_string", "Image"],
    "file_name": ["file_name", "filename", "target_filename", "FileName"],
}


def get_field_expr(platform: str, field: str, alias_index: int = 0) -> str:
    """Get field expression for platform with optional alias."""
    aliases = FIELD_ALIASES.get(field, [field])
    selected_alias = aliases[alias_index % len(aliases)]

    if platform == "splunk" or platform == "elastic_kql":
        return selected_alias
    elif platform == "sentinel_kql":
        # Sentinel uses PascalCase typically
        return selected_alias
    return selected_alias


# ============================================================================
# SPLUNK QUERY TEMPLATES
# ============================================================================

SPLUNK_QUERIES: Final[dict[str, dict]] = {
    "outbound_to_ioc_ip": {
        "name": "命中恶意 IOC IP 的外联通信",
        "description": "排查内网主机向已知可疑/恶意外部 IP 发起的放行连接",
        "query_template": "index=firewall OR index=proxy {time_range} action=allowed | where dest_ip in ({ioc_ips}) | stats count by src_ip, dest_ip, dest_port, user | sort - count",
        "time_range": "last_24h",
        "fields_expected": ["src_ip", "dest_ip", "dest_port", "user", "count"],
        "prerequisite": "需要防火墙或代理服务器网络流量日志",
    },
    "dns_query_ioc_domain": {
        "name": "命中恶意 IOC 域名的 DNS 解析",
        "description": "检测内网终端针对已知恶意域名的异常 DNS 解析请求",
        "query_template": "index=dns {time_range} | where domain in ({ioc_domains}) | stats count by host, domain, response_code | sort - count",
        "time_range": "last_24h",
        "fields_expected": ["host", "domain", "response_code", "count"],
        "prerequisite": "需要 DNS 解析日志",
    },
    "web_access_ioc_url": {
        "name": "命中恶意 IOC URL 的 Web 访问",
        "description": "排查向可疑或钓鱼 URL 发起的 HTTP/HTTPS 访问请求",
        "query_template": 'index=proxy OR index=web {time_range} | where match(url, "({ioc_url_pattern})") | stats count by src_ip, url, user_agent | sort - count',
        "time_range": "last_24h",
        "fields_expected": ["src_ip", "url", "user_agent", "count"],
        "prerequisite": "需要 Web 代理或应用服务器访问日志",
    },
    "suspicious_process_execution": {
        "name": "可疑脚本与编码进程执行",
        "description": "检测包含混淆编码或下载执行参数的 PowerShell、CMD 等高危进程行为",
        "query_template": 'index=sysmon {time_range} EventCode=1 | where match(process_name, "(?i)(powershell|pwsh|cmd|cscript|wscript)") | where match(command_line, "(?i)(-enc|-encoded|-e |downloadstring|iex|invoke-expression)") | stats count by host, process_name, command_line | sort - count',
        "time_range": "last_24h",
        "fields_expected": ["host", "process_name", "command_line", "count"],
        "prerequisite": "需要 Sysmon Event ID 1（进程创建）日志",
    },
    "login_failure_bruteforce": {
        "name": "高频登录失败（暴力破解检测）",
        "description": "检测同一源地址短时间内触发的多次身份认证失败行为",
        "query_template": "index=winlog {time_range} EventCode=4625 | stats count as failures by src_ip, user, host | where failures >= 5 | sort - failures",
        "time_range": "last_24h",
        "fields_expected": ["src_ip", "user", "host", "failures"],
        "prerequisite": "需要 Windows 安全事件 4625（登录失败）日志",
    },
    "lateral_movement_rdp": {
        "name": "基于 RDP 的内网横向移动",
        "description": "检测内网主机之间异常的 RDP（3389 端口）远程桌面连接",
        "query_template": 'index=firewall OR index=sysmon {time_range} action=allowed dest_port=3389 | where NOT match(dest_ip, "10\\.0\\.0\\.0/8|192\\.168\\.0\\.0/16|172\\.16\\.0\\.0/12") OR (match(dest_ip, "10\\.0\\.0\\.0/8|192\\.168\\.0\\.0/16|172\\.16\\.0\\.0/12") AND match(src_ip, "10\\.0\\.0\\.0/8|192\\.168\\.0\\.0/16|172\\.16\\.0\\.0/12")) | stats count by src_ip, dest_ip, user | sort - count',
        "time_range": "last_24h",
        "fields_expected": ["src_ip", "dest_ip", "user", "count"],
        "prerequisite": "需要防火墙或 Sysmon 网络连接日志",
    },
    "lateral_movement_smb": {
        "name": "基于 SMB 的内网横向移动",
        "description": "检测内网主机之间的异常 SMB（139/445 端口）连接及潜在漏洞利用",
        "query_template": "index=sysmon {time_range} EventCode=3 dest_port in (139, 445) | stats count by src_ip, dest_ip, user | sort - count",
        "time_range": "last_24h",
        "fields_expected": ["src_ip", "dest_ip", "user", "count"],
        "prerequisite": "需要 Sysmon Event ID 3（网络连接）日志",
    },
    "file_drop_by_hash": {
        "name": "命中恶意 IOC 哈希的文件落地",
        "description": "按已知恶意文件哈希排查终端落地或加载的可疑文件",
        "query_template": "index=sysmon {time_range} EventCode=6 | where hash in ({ioc_hashes}) | stats count by host, file_name, hash | sort - count",
        "time_range": "last_7d",
        "fields_expected": ["host", "file_name", "hash", "count"],
        "prerequisite": "需要带文件哈希计算的 Sysmon Event ID 6 日志",
    },
    "host_anomaly_aggregation": {
        "name": "主机多信号异常聚合分析",
        "description": "聚合 1 小时内同时触发多种可疑进程、外联与文件行为的高危主机",
        "query_template": "index=sysmon {time_range} (EventCode=1 OR EventCode=3 OR EventCode=6) | bin _time span=1h | stats count BY host, EventCode | where count > 10 | eval risk_score = case(EventCode=1, 2, EventCode=3, 1, EventCode=6, 3) | stats sum(risk_score) as total_risk by host | sort - total_risk",
        "time_range": "last_1h",
        "fields_expected": ["host", "total_risk", "EventCode"],
        "prerequisite": "需要包含多类事件类型的 Sysmon 日志",
    },
    "privilege_escalation": {
        "name": "权限提升与高权进程检测",
        "description": "检测尝试申请高权限（sudo/runas/admin）或以 SYSTEM 身份运行的异常进程",
        "query_template": 'index=sysmon {time_range} EventCode=1 | where match(command_line, "(?i)(-privileges|admin|system|sudo|runas)") OR user_name="*SYSTEM" | stats count by host, process_name, user_name | sort - count',
        "time_range": "last_24h",
        "fields_expected": ["host", "process_name", "user_name", "count"],
        "prerequisite": "需要 Sysmon Event ID 1（进程创建）日志",
    },
    "new_service_creation": {
        "name": "可疑系统服务创建（持久化）",
        "description": "检测通过 sc create / New-Service 等方式新建 Windows 服务的持久化行为",
        "query_template": 'index=sysmon {time_range} EventCode=6 | where match(file_name, "(?i)(\\\\svchost\\.exe|\\\\services\\.exe)") OR match(command_line, "(?i)(sc create|net start|New-Service)") | stats count by host, file_name, command_line | sort - count',
        "time_range": "last_24h",
        "fields_expected": ["host", "file_name", "command_line", "count"],
        "prerequisite": "需要 Sysmon Event ID 6 日志",
    },
    "scheduled_task_creation": {
        "name": "可疑计划任务创建（持久化）",
        "description": "检测通过 schtasks.exe 创建持久化定时任务的行为",
        "query_template": 'index=sysmon {time_range} EventCode=1 | where match(process_name, "(?i)schtasks\\.exe") AND match(command_line, "(?i)(/create|/sc)") | stats count by host, command_line | sort - count',
        "time_range": "last_24h",
        "fields_expected": ["host", "command_line", "count"],
        "prerequisite": "需要 Sysmon Event ID 1（进程创建）日志",
    },
}


# ============================================================================
# ELASTIC KQL QUERY TEMPLATES
# ============================================================================

ELASTIC_KQL_QUERIES: Final[dict[str, dict]] = {
    "outbound_to_ioc_ip": {
        "name": "命中恶意 IOC IP 的外联通信",
        "description": "排查内网主机向已知可疑/恶意外部 IP 发起的放行连接",
        "query_template": '{time_range} AND (event.dataset:"firewall" OR event.dataset:"proxy") AND action:"allowed" AND destination_ip:("{ioc_ips}") | stats count=connections by source_ip, destination_ip, destination_port, user.name | sort connections: desc',
        "time_range": "last_24h",
        "fields_expected": [
            "source_ip",
            "destination_ip",
            "destination_port",
            "user.name",
            "connections",
        ],
        "prerequisite": "需要防火墙或代理服务器网络流量日志",
    },
    "dns_query_ioc_domain": {
        "name": "命中恶意 IOC 域名的 DNS 解析",
        "description": "检测内网终端针对已知恶意域名的异常 DNS 解析请求",
        "query_template": '{time_range} AND event.dataset:"dns" AND dns.query.name:("{ioc_domains}") | stats count=queries by host.hostname, dns.query.name, dns.response_code | sort queries: desc',
        "time_range": "last_24h",
        "fields_expected": [
            "host.hostname",
            "dns.query.name",
            "dns.response_code",
            "queries",
        ],
        "prerequisite": "需要 DNS 解析日志",
    },
    "web_access_ioc_url": {
        "name": "命中恶意 IOC URL 的 Web 访问",
        "description": "排查向可疑或钓鱼 URL 发起的 HTTP/HTTPS 访问请求",
        "query_template": '{time_range} AND (event.dataset:"proxy" OR event.dataset:"web") AND url.original: *{ioc_url_pattern}* | stats count=requests by source_ip, url.original, user_agent.original | sort requests: desc',
        "time_range": "last_24h",
        "fields_expected": [
            "source_ip",
            "url.original",
            "user_agent.original",
            "requests",
        ],
        "prerequisite": "需要 Web 代理或应用服务器访问日志",
    },
    "suspicious_process_execution": {
        "name": "可疑脚本与编码进程执行",
        "description": "检测包含混淆编码或下载执行参数的 PowerShell、CMD 等高危进程行为",
        "query_template": '{time_range} AND event.code:"1" AND process.name:(*powershell* OR *pwsh* OR *cmd.exe OR *cscript.exe* OR *wscript.exe*) AND process.command_line:(*-enc* OR *-encoded* OR *-e * OR *downloadstring* OR *iex* OR *invoke-expression*) | stats count=executions by host.hostname, process.name, process.command_line | sort executions: desc',
        "time_range": "last_24h",
        "fields_expected": [
            "host.hostname",
            "process.name",
            "process.command_line",
            "executions",
        ],
        "prerequisite": "需要 Sysmon Event ID 1（进程创建）日志",
    },
    "login_failure_bruteforce": {
        "name": "高频登录失败（暴力破解检测）",
        "description": "检测同一源地址短时间内触发的多次身份认证失败行为",
        "query_template": '{time_range} AND winlog.event_id:"4625" | stats count=failures by winlog.computer_name, source.ip, user.name | filter failures >= 5 | sort failures: desc',
        "time_range": "last_24h",
        "fields_expected": [
            "winlog.computer_name",
            "source.ip",
            "user.name",
            "failures",
        ],
        "prerequisite": "需要 Windows 安全事件 4625（登录失败）日志",
    },
    "lateral_movement_rdp": {
        "name": "基于 RDP 的内网横向移动",
        "description": "检测内网主机之间异常的 RDP（3389 端口）远程桌面连接",
        "query_template": '{time_range} AND event.code:"3" AND destination.port:3389 | stats count=connections by source.ip, destination.ip, user.name | sort connections: desc',
        "time_range": "last_24h",
        "fields_expected": ["source.ip", "destination.ip", "user.name", "connections"],
        "prerequisite": "需要 Sysmon 网络连接日志",
    },
    "lateral_movement_smb": {
        "name": "基于 SMB 的内网横向移动",
        "description": "检测内网主机之间的异常 SMB（139/445 端口）连接及潜在漏洞利用",
        "query_template": '{time_range} AND event.code:"3" AND destination.port:(139 OR 445) | stats count=connections by source.ip, destination.ip, user.name | sort connections: desc',
        "time_range": "last_24h",
        "fields_expected": ["source.ip", "destination.ip", "user.name", "connections"],
        "prerequisite": "需要 Sysmon Event ID 3（网络连接）日志",
    },
    "file_drop_by_hash": {
        "name": "命中恶意 IOC 哈希的文件落地",
        "description": "按已知恶意文件哈希排查终端落地或加载的可疑文件",
        "query_template": '{time_range} AND event.code:"6" AND hash.imphash:("{ioc_hashes}") | stats count=detections by host.hostname, file.name, hash.imphash | sort detections: desc',
        "time_range": "last_7d",
        "fields_expected": ["host.hostname", "file.name", "hash.imphash", "detections"],
        "prerequisite": "需要带文件哈希计算的 Sysmon Event ID 6 日志",
    },
    "host_anomaly_aggregation": {
        "name": "主机多信号异常聚合分析",
        "description": "聚合 1 小时内同时触发多种可疑进程、外联与文件行为的高危主机",
        "query_template": '{time_range} AND event.provider:"Microsoft-Windows-Sysmon" AND event.code:(1 OR 3 OR 6) | stats count=sysmon_events by host.hostname, event.code | filter sysmon_events > 10 | eval risk_score = case(event.code == "1", 2, event.code == "3", 1, event.code == "6", 3) | stats sum(risk_score)=total_risk by host.hostname | sort total_risk: desc',
        "time_range": "last_1h",
        "fields_expected": ["host.hostname", "total_risk", "event.code"],
        "prerequisite": "需要包含多类事件类型的 Sysmon 日志",
    },
    "privilege_escalation": {
        "name": "权限提升与高权进程检测",
        "description": "检测尝试申请高权限（sudo/runas/admin）或以 SYSTEM 身份运行的异常进程",
        "query_template": '{time_range} AND event.code:"1" AND (process.command_line:(*privileges* OR *admin* OR *system* OR *sudo* OR *runas*) OR user.name:*SYSTEM*) | stats count=attempts by host.hostname, process.name, user.name | sort attempts: desc',
        "time_range": "last_24h",
        "fields_expected": ["host.hostname", "process.name", "user.name", "attempts"],
        "prerequisite": "需要 Sysmon Event ID 1（进程创建）日志",
    },
    "new_service_creation": {
        "name": "可疑系统服务创建（持久化）",
        "description": "检测通过 sc create / New-Service 等方式新建 Windows 服务的持久化行为",
        "query_template": '{time_range} AND event.code:"6" AND (file.name:(*svchost.exe* OR *services.exe*) OR process.command_line:(*sc create* OR *net start* OR *New-Service*)) | stats count=creations by host.hostname, file.name, process.command_line | sort creations: desc',
        "time_range": "last_24h",
        "fields_expected": [
            "host.hostname",
            "file.name",
            "process.command_line",
            "creations",
        ],
        "prerequisite": "需要 Sysmon Event ID 6 日志",
    },
    "scheduled_task_creation": {
        "name": "可疑计划任务创建（持久化）",
        "description": "检测通过 schtasks.exe 创建持久化定时任务的行为",
        "query_template": '{time_range} AND event.code:"1" AND process.name:(*schtasks.exe*) AND process.command_line:(*create* OR *sc*) | stats count=creations by host.hostname, process.command_line | sort creations: desc',
        "time_range": "last_24h",
        "fields_expected": ["host.hostname", "process.command_line", "creations"],
        "prerequisite": "需要 Sysmon Event ID 1（进程创建）日志",
    },
}


# ============================================================================
# SENTINEL KQL QUERY TEMPLATES
# ============================================================================

SENTINEL_KQL_QUERIES: Final[dict[str, dict]] = {
    "outbound_to_ioc_ip": {
        "name": "命中恶意 IOC IP 的外联通信",
        "description": "排查内网主机向已知可疑/恶意外部 IP 发起的放行连接",
        "query_template": 'let iocIps = dynamic({ioc_ips});\nDeviceNetworkEvents\n| where TimeGenerated > ago({time_value})\n| where ActionType == "ConnectionAllowed" and RemoteIP in (iocIps)\n| summarize Count=count() by DeviceName, RemoteIP, RemotePort, InitiatingProcessAccountName\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": [
            "DeviceName",
            "RemoteIP",
            "RemotePort",
            "InitiatingProcessAccountName",
            "Count",
        ],
        "prerequisite": "需要 Microsoft Defender for Endpoint（DeviceNetworkEvents 表）",
    },
    "dns_query_ioc_domain": {
        "name": "命中恶意 IOC 域名的 DNS 解析",
        "description": "检测内网终端针对已知恶意域名的异常 DNS 解析请求",
        "query_template": "let iocDomains = dynamic({ioc_domains});\nDnsEvents\n| where TimeGenerated > ago({time_value})\n| where Name in (iocDomains)\n| summarize Count=count() by Computer, Name, ResponseCode\n| sort by Count desc",
        "time_range": "last_24h",
        "fields_expected": ["Computer", "Name", "ResponseCode", "Count"],
        "prerequisite": "需要 DNS 解析日志（DnsEvents 表）",
    },
    "web_access_ioc_url": {
        "name": "命中恶意 IOC URL 的 Web 访问",
        "description": "排查向可疑或钓鱼 URL 发起的 HTTP/HTTPS 访问请求",
        "query_template": 'let iocUrls = dynamic({ioc_urls});\nDeviceNetworkEvents\n| where TimeGenerated > ago({time_value})\n| where ActionType in ("ConnectionAllowed", "NetworkConnectionConnected")\n| where Url has_any (iocUrls)\n| summarize Count=count() by DeviceName, Url, InitiatingProcessAccountName\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": [
            "DeviceName",
            "Url",
            "InitiatingProcessAccountName",
            "Count",
        ],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
    "suspicious_process_execution": {
        "name": "可疑脚本与编码进程执行",
        "description": "检测包含混淆编码或下载执行参数的 PowerShell、CMD 等高危进程行为",
        "query_template": 'DeviceProcessEvents\n| where TimeGenerated > ago({time_value})\n| where InitiatingProcessFileName in~ ("powershell.exe", "pwsh.exe", "cmd.exe", "cscript.exe", "wscript.exe")\n| where ProcessCommandLine has_any ("-enc", "-encoded", "-e ", "downloadstring", "iex", "invoke-expression")\n| summarize Count=count() by DeviceName, InitiatingProcessFileName, ProcessCommandLine\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": [
            "DeviceName",
            "InitiatingProcessFileName",
            "ProcessCommandLine",
            "Count",
        ],
        "prerequisite": "需要 Microsoft Defender for Endpoint（DeviceProcessEvents 表）",
    },
    "login_failure_bruteforce": {
        "name": "高频登录失败（暴力破解检测）",
        "description": "检测同一源地址短时间内触发的多次身份认证失败行为",
        "query_template": 'SigninLogs\n| where TimeGenerated > ago({time_value})\n| where ResultDescription == "Invalid credentials" or ResultType >= 500\n| summarize Failures=count() by AppDisplayName, UserPrincipalName, IPAddress\n| where Failures >= 5\n| sort by Failures desc',
        "time_range": "last_24h",
        "fields_expected": [
            "AppDisplayName",
            "UserPrincipalName",
            "IPAddress",
            "Failures",
        ],
        "prerequisite": "需要 Azure AD 登录审计日志（SigninLogs）",
    },
    "lateral_movement_rdp": {
        "name": "基于 RDP 的内网横向移动",
        "description": "检测内网主机之间异常的 RDP（3389 端口）远程桌面连接",
        "query_template": 'DeviceNetworkEvents\n| where TimeGenerated > ago({time_value})\n| where RemotePort == 3389 and ActionType == "ConnectionAllowed"\n| summarize Count=count() by DeviceName, RemoteIP, InitiatingProcessAccountName\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": [
            "DeviceName",
            "RemoteIP",
            "InitiatingProcessAccountName",
            "Count",
        ],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
    "lateral_movement_smb": {
        "name": "基于 SMB 的内网横向移动",
        "description": "检测内网主机之间的异常 SMB（139/445 端口）连接及潜在漏洞利用",
        "query_template": 'DeviceNetworkEvents\n| where TimeGenerated > ago({time_value})\n| where RemotePort in (139, 445) and ActionType == "ConnectionAllowed"\n| summarize Count=count() by DeviceName, RemoteIP, InitiatingProcessAccountName\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": [
            "DeviceName",
            "RemoteIP",
            "InitiatingProcessAccountName",
            "Count",
        ],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
    "file_drop_by_hash": {
        "name": "命中恶意 IOC 哈希的文件落地",
        "description": "按已知恶意文件哈希排查终端落地或加载的可疑文件",
        "query_template": "let iocHashes = dynamic({ioc_hashes});\nDeviceFileEvents\n| where TimeGenerated > ago({time_value})\n| where SHA256 in (iocHashes) or MD5 in (iocHashes) or SHA1 in (iocHashes)\n| summarize Count=count() by DeviceName, FileName, SHA256\n| sort by Count desc",
        "time_range": "last_7d",
        "fields_expected": ["DeviceName", "FileName", "SHA256", "Count"],
        "prerequisite": "需要 Microsoft Defender for Endpoint（DeviceFileEvents 表）",
    },
    "host_anomaly_aggregation": {
        "name": "主机多信号异常聚合分析",
        "description": "聚合 1 小时内同时触发多种可疑进程、外联与文件行为的高危主机",
        "query_template": 'let startTime = ago(1h);\nDeviceProcessEvents\n| where Timestamp > startTime\n| summarize EventCount=count() by DeviceName, ActionType\n| where EventCount > 10\n| extend RiskScore = case(ActionType == "ProcessCreated", 2, ActionType == "NetworkConnectionConnected", 1, ActionType == "FileCreated", 3, 0)\n| summarize TotalRisk=sum(RiskScore) by DeviceName\n| sort by TotalRisk desc',
        "time_range": "last_1h",
        "fields_expected": ["DeviceName", "TotalRisk", "ActionType"],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
    "privilege_escalation": {
        "name": "权限提升与高权进程检测",
        "description": "检测尝试申请高权限（sudo/runas/admin）或以 SYSTEM 身份运行的异常进程",
        "query_template": 'DeviceProcessEvents\n| where TimeGenerated > ago({time_value})\n| where ProcessCommandLine has_any ("privileges", "admin", "system", "sudo", "runas") or AccountName == "SYSTEM"\n| summarize Count=count() by DeviceName, FolderPath, AccountName\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": ["DeviceName", "FolderPath", "AccountName", "Count"],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
    "new_service_creation": {
        "name": "可疑系统服务创建（持久化）",
        "description": "检测通过 sc.exe create 新建 Windows 服务的持久化行为",
        "query_template": 'DeviceProcessEvents\n| where TimeGenerated > ago({time_value})\n| where InitiatingProcessFileName =~ "sc.exe" and ProcessCommandLine has "create"\n| summarize Count=count() by DeviceName, ProcessCommandLine\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": ["DeviceName", "ProcessCommandLine", "Count"],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
    "scheduled_task_creation": {
        "name": "可疑计划任务创建（持久化）",
        "description": "检测通过 schtasks.exe 创建持久化定时任务的行为",
        "query_template": 'DeviceProcessEvents\n| where TimeGenerated > ago({time_value})\n| where InitiatingProcessFileName =~ "schtasks.exe" and ProcessCommandLine has_any ("create", "/sc")\n| summarize Count=count() by DeviceName, ProcessCommandLine\n| sort by Count desc',
        "time_range": "last_24h",
        "fields_expected": ["DeviceName", "ProcessCommandLine", "Count"],
        "prerequisite": "需要 Microsoft Defender for Endpoint 日志",
    },
}


def get_queries_for_platform(platform: str) -> dict:
    """Get all query templates for a specific platform."""
    platform_queries = {
        "splunk": SPLUNK_QUERIES,
        "elastic_kql": ELASTIC_KQL_QUERIES,
        "sentinel_kql": SENTINEL_KQL_QUERIES,
    }
    return platform_queries.get(platform, {})
