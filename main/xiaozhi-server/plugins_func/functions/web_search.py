import re
from urllib.parse import urlsplit

import httpx
from config.logger import setup_logging
from plugins_func.register import (
    register_function,
    ToolType,
    ActionResponse,
    Action,
)
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.connection import ConnectionHandler

TAG = __name__
logger = setup_logging()

_DEFAULT_DESCRIPTION = (
    "联网搜索工具。当用户明确需要联网搜索问题时使用此工具。"
)

WEB_SEARCH_FUNCTION_DESC = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": _DEFAULT_DESCRIPTION,
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "搜索关键词或问题",
                }
            },
            "required": ["query"],
        },
    },
}


async def _search_metaso(api_key: str, query: str, max_results: int) -> str:
    """调用秘塔搜索API"""
    url = "https://metaso.cn/api/v1/search"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "q": query,
        "size": max_results,
        "stream": False,
        "scope": "webpage",
        "includeSummary": True,
        "includeRawContent": False,
        "conciseSnippet": False,
    }
    logger.bind(tag=TAG).debug(f"秘塔搜索请求 | URL: {url} | payload: {payload}")
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        response = await client.post(url, json=payload, headers=headers)
    data = response.json()
    logger.bind(tag=TAG).debug(f"秘塔搜索响应 | status: {response.status_code}")

    webpages = data.get("webpages", [])
    if not webpages:
        return "未找到相关搜索结果。"

    lines = ["【联网搜索结果】"]
    for i, item in enumerate(webpages, 1):
        title = item.get("title", "无标题")
        snippet = item.get("summary", "")
        date = item.get("date", "")
        lines.append(f"{i}. 标题：{title}")
        if date:
            lines.append(f"   日期：{date}")
        if snippet:
            lines.append(f"   摘要：{snippet}")

    return "\n".join(lines)


async def _search_tavily(api_key: str, query: str, max_results: int) -> str:
    """调用Tavily搜索API"""
    url = "https://api.tavily.com/search"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "query": query,
        "max_results": max_results,
        "search_depth": "advanced",
        "include_answer": "advanced",
    }
    logger.bind(tag=TAG).debug(f"Tavily搜索请求 | URL: {url} | payload: {payload}")
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        response = await client.post(url, json=payload, headers=headers)
    data = response.json()
    logger.bind(tag=TAG).debug(f"Tavily搜索响应 | status: {response.status_code} | data: {data}")

    results = data.get("results", [])
    if not results:
        return "未找到相关搜索结果。"

    answer = data.get("answer", "")
    lines = [f"【联网搜索结果】\n总结：{answer}"]
    # for i, item in enumerate(results, 1):
    #     title = item.get("title", "无标题")
    #     summary = item.get("content", "")
    #     lines.append(f"{i}. 标题：{title}")
    #     if summary:
    #         lines.append(f"   摘要：{summary}")

    return "\n".join(lines)


async def _search_serply(api_key: str, query: str, max_results: int) -> str:
    """调用Serply搜索API"""
    url = "https://api.serply.io/v1/search"
    headers = {
        "X-Api-Key": api_key,
        "User-Agent": "xiaozhi-esp32-server",
    }
    # Serply单页最多返回10条，且返回条数可能略多于num，需要本地再截断一次
    params = {"q": query, "num": min(max_results, 10)}
    logger.bind(tag=TAG).debug(f"Serply搜索请求 | URL: {url} | params: {params}")
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        response = await client.get(url, params=params, headers=headers)
    data = response.json()
    logger.bind(tag=TAG).debug(f"Serply搜索响应 | status: {response.status_code}")

    if response.status_code != 200:
        detail = data.get("detail", "") if isinstance(data, dict) else ""
        logger.bind(tag=TAG).error(
            f"Serply搜索失败 | status: {response.status_code} | detail: {detail}"
        )
        return "联网搜索请求失败，请检查API Key是否正确。"

    results = data.get("results", [])
    if not results:
        return "未找到相关搜索结果。"

    lines = ["【联网搜索结果】"]
    for i, item in enumerate(results[:max_results], 1):
        title = item.get("title", "无标题")
        snippet = item.get("description", "")
        lines.append(f"{i}. 标题：{title}")
        if snippet:
            lines.append(f"   摘要：{snippet}")

    return "\n".join(lines)


async def _search_outcrawl(api_key: str, query: str, max_results: int) -> str:
    """调用Outcrawl搜索API"""
    url = "https://api.outcrawl.ai/v1/search"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "xiaozhi-esp32-server",
    }
    # Outcrawl单次最多返回20条
    payload = {"query": query, "limit": max(1, min(max_results, 20))}
    logger.bind(tag=TAG).debug(f"Outcrawl搜索请求 | URL: {url} | payload: {payload}")
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        response = await client.post(url, json=payload, headers=headers)
    data = response.json()
    logger.bind(tag=TAG).debug(f"Outcrawl搜索响应 | status: {response.status_code}")

    if response.status_code != 200:
        # 错误信封为 {"code": "...", "message": "...", "details": {}}，
        # code 是官方承诺的封闭枚举
        code = data.get("code", "") if isinstance(data, dict) else ""
        detail = data.get("message", "") if isinstance(data, dict) else ""
        logger.bind(tag=TAG).error(
            f"Outcrawl搜索失败 | status: {response.status_code} | code: {code} | detail: {detail}"
        )
        if code == "quota_exceeded":
            # 该code覆盖两种情况：每分钟请求数限流，或月度credits用尽
            return "联网搜索被限流或额度已用完，请稍后重试或检查Outcrawl账户余额。"
        if code == "unauthorized":
            return "联网搜索请求失败，请检查API Key是否正确。"
        # 其余code（bad_request、no_capacity、search_refused、internal等）
        # 多为输入问题或服务端暂时性故障，统一引导重试
        return "联网搜索请求失败，请稍后重试。"

    hits = data.get("hits", [])
    if not hits:
        return "未找到相关搜索结果。"

    lines = ["【联网搜索结果】"]
    for i, item in enumerate(hits[:max_results], 1):
        title = item.get("title") or "无标题"
        snippet = item.get("snippet", "")
        lines.append(f"{i}. 标题：{title}")
        if snippet:
            lines.append(f"   摘要：{snippet}")

    return "\n".join(lines)


async def _search_specstream(api_key: str, query: str, max_results: int) -> str:
    """调用SpecStream搜索API"""
    url = "https://api.specstream.ai/v1/web-search"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "xiaozhi-esp32-server",
    }
    # 单次10条以内按基础价计费，所以num按1到10截取
    params = {"q": query, "num": max(1, min(max_results, 10))}
    logger.bind(tag=TAG).debug(f"SpecStream搜索请求 | URL: {url} | params: {params}")
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        response = await client.get(url, params=params, headers=headers)
    data = response.json()
    logger.bind(tag=TAG).debug(f"SpecStream搜索响应 | status: {response.status_code}")

    if response.status_code != 200:
        # 错误信封为 {"error": {"code": "...", "message": "...", "details": {}}}
        error = data.get("error", {}) if isinstance(data, dict) else {}
        code = error.get("code", "") if isinstance(error, dict) else ""
        detail = error.get("message", "") if isinstance(error, dict) else ""
        logger.bind(tag=TAG).error(
            f"SpecStream搜索失败 | status: {response.status_code} | code: {code} | detail: {detail}"
        )
        if code in ("missing_api_key", "invalid_token"):
            return "联网搜索请求失败，请检查API Key是否正确。"
        if code in ("insufficient_balance", "payment_required"):
            return "联网搜索额度已用完，请检查SpecStream账户余额。"
        # 其余code（rate_limited、capacity、bad_request等）统一引导重试
        return "联网搜索请求失败，请稍后重试。"

    page = data.get("data") or {}
    sources = page.get("sources", [])
    if not sources:
        return "未找到相关搜索结果。"

    lines = ["【联网搜索结果】"]
    answer = (page.get("answer") or {}).get("value", "")
    if answer:
        lines.append(f"总结：{answer}")
    for i, item in enumerate(sources[:max_results], 1):
        title = item.get("title") or "无标题"
        snippet = item.get("snippet", "")
        date = item.get("published") or ""
        lines.append(f"{i}. 标题：{title}")
        if date:
            lines.append(f"   日期：{date}")
        if snippet:
            lines.append(f"   摘要：{snippet}")

    return "\n".join(lines)


async def _search_contextdev(
    api_key: str, query: str, max_results: int, domains: list[str] | None
) -> str:
    """根据部署端配置限制搜索来源，不允许模型更改域名。"""
    if not isinstance(api_key, str) or not re.fullmatch(r"[!-~]+", api_key):
        return "请在联网搜索配置中填写有效的 contextdev_api_key。"
    if domains is not None and (
        not isinstance(domains, list)
        or not 1 <= len(domains) <= 100
        or any(
            not isinstance(domain, str)
            or not re.fullmatch(r"(?:[a-zA-Z0-9-]+\.)+[a-zA-Z0-9-]+", domain)
            for domain in domains
        )
    ):
        return "请检查联网搜索配置中的 include_domains 域名列表。"

    limit = max(1, min(max_results, 100))
    payload = {"query": query, "limit": limit, "index": {"id": "web"}}
    if domains:
        payload["index"]["includeDomains"] = domains
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(15.0, connect=3.0), follow_redirects=False
    ) as client:
        response = await client.post(
            "https://api.context.dev/v1/search",
            json=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "xiaozhi-esp32-server",
            },
        )

    logger.bind(tag=TAG).debug(f"Context.dev搜索响应 | status: {response.status_code}")
    if response.status_code in (401, 403):
        return "联网搜索请求失败，请检查API Key是否正确。"
    if response.status_code in (402, 429):
        return "联网搜索被限流或额度已用完，请稍后重试或检查账户余额。"
    if response.status_code != 200:
        return "联网搜索请求失败，请稍后重试。"

    data = response.json()
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        return "联网搜索请求失败，请稍后重试。"

    lines = ["【联网搜索结果】"]
    count = 0
    for item in results:
        if not isinstance(item, dict):
            continue
        if domains:
            url = item.get("url")
            try:
                host = urlsplit(url).hostname if isinstance(url, str) else None
            except ValueError:
                continue
            if not host or not any(
                host == domain.lower() or host.endswith("." + domain.lower())
                for domain in domains
            ):
                continue
        count += 1
        lines.append(f"{count}. 标题：{item.get('title') or '无标题'}")
        if item.get("published_at"):
            lines.append(f"   日期：{item['published_at']}")
        if item.get("description"):
            lines.append(f"   摘要：{item['description']}")
        if count == limit:
            break
    return "\n".join(lines).replace(api_key, "***") if count else "未找到相关搜索结果。"


@register_function("web_search", WEB_SEARCH_FUNCTION_DESC, ToolType.SYSTEM_CTL)
async def web_search(conn: "ConnectionHandler", query: str = None):
    logger.bind(tag=TAG).info(f"web_search 被调用 | query={query}")
    if not query:
        return ActionResponse(Action.REQLLM, "请提供搜索关键词。", None)

    web_search_config = conn.config.get("plugins", {}).get("web_search", {})
    provider = web_search_config.get("provider", "").lower()
    max_results = int(web_search_config.get("max_results", 3))
    logger.bind(tag=TAG).info(f"web_search 配置 | provider={provider} | max_results={max_results} | config_keys={list(web_search_config.keys())}")

    # 切换搜索源时不能把原搜索源的密钥发送给 Context.dev。
    key_name = "contextdev_api_key" if provider == "contextdev" else "api_key"
    api_key = web_search_config.get(key_name, "")
    if not api_key:
        return ActionResponse(
            Action.REQLLM,
            "联网搜索功能未配置API Key，请在配置文件中填写。",
            None,
        )

    try:
        if provider == "metaso":
            result_text = await _search_metaso(api_key, query, max_results)
        elif provider == "tavily":
            result_text = await _search_tavily(api_key, query, max_results)
        elif provider == "serply":
            result_text = await _search_serply(api_key, query, max_results)
        elif provider == "outcrawl":
            result_text = await _search_outcrawl(api_key, query, max_results)
        elif provider == "specstream":
            result_text = await _search_specstream(api_key, query, max_results)
        elif provider == "contextdev":
            result_text = await _search_contextdev(
                api_key, query, max_results, web_search_config.get("include_domains")
            )
        else:
            return ActionResponse(
                Action.REQLLM,
                f"联网搜索功能未配置或配置的搜索源无效（当前：{provider}），请检查配置。",
                None,
            )
        logger.bind(tag=TAG).info(f"搜索结果组装完成:\n{result_text}")
    except httpx.TimeoutException:
        logger.bind(tag=TAG).error("联网搜索请求超时")
        result_text = "联网搜索请求超时，请稍后重试。"
    except httpx.HTTPStatusError as e:
        logger.bind(tag=TAG).error(f"联网搜索请求失败: {e}")
        result_text = "联网搜索请求失败，请稍后重试。"
    except Exception as e:
        detail = type(e).__name__ if provider == "contextdev" else e
        logger.bind(tag=TAG).error(f"联网搜索异常: {detail}")
        result_text = "联网搜索出现异常，请稍后重试。"

    return ActionResponse(Action.REQLLM, result_text, None)
