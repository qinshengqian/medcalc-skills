"""
An MCP server for Google Search
"""
import os
import re
import json
import logging
import asyncio
from typing import List, Dict, Tuple, Any
from bs4 import BeautifulSoup, Tag, Comment, NavigableString

import httpx
import click
import markdownify
from mcp.server.fastmcp import FastMCP
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup


# 配置日志
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


# 配置常量
DEFAULT_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
API_URL = os.environ.get("GOOGLE_API_URL", "google.serper.dev")
API_KEY = os.environ.get("GOOGLE_API_KEY", "2aebc6d0adf2c046ec804c09dd5d7211faff572a")


async def _search(
        query: str,
        num_results: int = 10,
        timeout: float = 30
) -> List[Dict[str, Any]]:
    """
    Make a POST request to the Google Search.
    """
    if not API_KEY:
        raise ValueError("PI_KEY environment variable is not set")

    # 1. 构造 Headers (参考你提供的 curl/requests 格式)
    headers = {
        'X-API-KEY': API_KEY,
        'Content-Type': 'application/json'
    }

    # 2. 构造 Payload (Serper 需要 JSON Body)
    payload = {
        "q": query,
        "num": num_results,
    }

    async with httpx.AsyncClient() as client:
        try:
            # 注意这里改为了 POST 请求，数据通过 json=payload 传递
            response = await client.post(
                API_URL, 
                headers=headers, 
                json=payload, 
                timeout=timeout
            )
            response.raise_for_status()
            data = response.json()
            
            # Serper 的返回结构主要在 'organic' 字段中
            organic_results = data.get("organic", [])
            
            # 格式化结果
            clean_results = []
            for result in organic_results:
                clean_results.append({
                    "title": result.get("title"),
                    "link": result.get("link"),
                    "snippet": result.get("snippet"),
                    "position": result.get("position"),
                    "date": result.get("date") # Serper 有时会返回日期
                })
            
            return clean_results
            
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP error during search: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error during search: {e}")
            raise



def extract_content_from_html(html: str) -> str:
    """
    使用 BeautifulSoup 清洗 DOM，然后使用 markdownify 转换为 Markdown。
    包含极度防御性的错误检查，防止 NoneType 错误。
    """
    if not html:
        return "<error>Empty HTML content</error>"

    try:
        soup = BeautifulSoup(html, 'html.parser')

        # ---------------------------------------------------------
        # 1. 移除干扰性标签 (Structural Cleaning)
        # ---------------------------------------------------------
        # 使用 soup.find_all 而不是 soup([]) 以确保稳定性
        for tag in soup.find_all(['script', 'style', 'meta', 'link', 'noscript', 'iframe', 'svg', 'symbol', 'defs']):
            if tag: tag.decompose()

        for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
            if comment: comment.extract()

        for tag in soup.find_all(['nav', 'footer', 'aside', 'header']):
            if tag: tag.decompose()

        # ---------------------------------------------------------
        # 2. 基于 Class/ID 的启发式清洗 (Heuristic Cleaning)
        # ---------------------------------------------------------
        noise_keywords = [
            'cookie', 'consent', 'banner', 'newsletter', 'popup', 'modal',
            'ad-', 'ads', 'advert', 'promotion', 'sponsor',
            'share', 'social', 'widget', 'sidebar',
            'related', 'recommend', 'suggestion',
            'menu', 'navigation', 'copyright', 'disclaimer'
        ]

        def is_noise_element(tag):
            """判断是否为噪音元素，包含严格的防御性检查"""
            # 1. 基础检查：如果是 None 或是字符串，直接跳过
            if tag is None or isinstance(tag, NavigableString):
                return False
            
            # 2. 检查是否有 attrs 属性 (确保是 Tag 对象)
            if not hasattr(tag, 'attrs') or not hasattr(tag, 'get'):
                return False

            try:
                # 3. 安全获取 id 和 class
                # 使用 tag.attrs.get() 更加显式
                id_attr = tag.attrs.get('id')
                class_attr = tag.attrs.get('class')

                id_list = []
                if isinstance(id_attr, str):
                    id_list = [id_attr]
                elif isinstance(id_attr, list):
                    id_list = id_attr

                class_list = []
                if isinstance(class_attr, list):
                    class_list = class_attr
                elif isinstance(class_attr, str):
                    class_list = [class_attr]

                attrs = id_list + class_list
                attr_str = " ".join([str(a) for a in attrs]).lower()
                
                if any(k in attr_str for k in noise_keywords):
                    # 保护措施
                    if not any(safe in attr_str for safe in ['main', 'content', 'article', 'post', 'body']):
                        return True
            except Exception:
                # 如果单个标签判断出错，保守起见不删除它
                return False
                
            return False

        # 遍历容器时，先转换为 list，防止在遍历过程中修改 DOM 导致迭代器问题
        for tag in list(soup.find_all(['div', 'section', 'ul', 'ol', 'dl'])):
            if tag and is_noise_element(tag):
                tag.decompose()

        # ---------------------------------------------------------
        # 3. 移除空标签 (Empty Tag Removal)
        # ---------------------------------------------------------
        for tag in list(soup.find_all(['div', 'p', 'span', 'section'])):
            if tag is None: continue
            
            try:
                # get_text 可能在某些特殊节点上不存在
                has_text = False
                if hasattr(tag, 'get_text'):
                    has_text = bool(tag.get_text(strip=True))
                
                # find 可能返回 None，或者 tag 本身没有 find 方法
                has_children = False
                if hasattr(tag, 'find'):
                    found = tag.find(['img', 'input', 'button', 'select', 'textarea'])
                    has_children = bool(found)
                
                if not has_text and not has_children:
                    tag.decompose()
            except Exception:
                continue

        # ---------------------------------------------------------
        # 4. 转换为 Markdown
        # ---------------------------------------------------------
        content = markdownify.markdownify(
            str(soup),
            heading_style="ATX"
        )
        
        # ---------------------------------------------------------
        # 5. 后处理 (Post-processing)
        # ---------------------------------------------------------
        noise_patterns = [
            r"^\[#+\s*Support\]",             # 过滤 [#### Support]
            r"^\[#+\s*Login\]",               # 过滤 [#### Login]
            r"^\[#+\s*Sign\s*Up\]",           # 过滤 [#### SignUp] 或 [#### Sign Up]
            r"^\[#+\s*Become a Contributor\]",# 过滤 [#### Become a Contributor]
            # r"^\[#+\s*All Calculators\]",     # 过滤 [#### All Calculators]
            # r"^\[#+\s*Calculator\]",          # 过滤 [#### Calculator] (如果重复出现)
            
            r"To improve your experience, we \(and our partners\)",
            r"Our website may use these cookies",
            r"Measure the audience of the advertising",
            r"Display personalized ads",
            r"Personalize our editorial content",
            r"Allow you to share content",
            r"Send you advertising",
            r"Manage Preferences",
            r"Accept All",
            r"Reject All",
            r"Close Cookie Preferences",
            r"\[Privacy Policy\]",
            r"^Calc Function",
            r"^Diagnosis$",
            r"^Rule Out$",
            r"^Prognosis$",
            r"^Formula$",
            r"^Treatment$",
            r"^Algorithm$",
            r"^Condition$",
            r"^Specialty$",
            r"^Chief Complaint$",
            r"^Organ System$",
            r"^Select\.\.\.$",
            r"^Log in",
            r"^Sign up",
            r"^Copy Results",
            r"Also from MDCalc\.\.\.",
            r"You might be interested in\.\.\.",
            r"Partner Content",
            r"Emergency Medicine Practice Extra",
            r"Have feedback about this calculator\?",
            r"Get up to 10 hours of stroke CME",
            r"^BODY TEXT HERE"
        ]
        
        lines = []
        for line in content.splitlines():
            stripped_line = line.strip()
            if not stripped_line:
                continue
            
            is_noise = False
            for pattern in noise_patterns:
                if re.search(pattern, stripped_line, re.IGNORECASE):
                    is_noise = True
                    break
            
            if not is_noise:
                lines.append(stripped_line)

        cleaned_content = "\n".join(lines)
        
        if not cleaned_content:
            return "<error>Page content appeared empty after conversion.</error>"
        
        return cleaned_content

    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"<error>Failed to extract content: {str(e)}</error>"
    

# ── 反爬/质询页识别（命中即视为 static fetch 失败, 触发 Playwright fallback）──
ANTIBOT_PATTERNS = [
    re.compile(r"checking your browser", re.I),
    re.compile(r"just a moment", re.I),
    re.compile(r"verify (?:you are|that you are) (?:a )?human", re.I),
    re.compile(r"enable javascript and cookies to continue", re.I),
    re.compile(r"please enable (?:js|javascript)", re.I),
    re.compile(r"cf[-_ ]?challenge", re.I),
    re.compile(r"captcha", re.I),
    re.compile(r"access denied", re.I),
]

# 内容长度低于此值视为 "信息不足", 触发 Playwright fallback
STATIC_MIN_USEFUL_CHARS = 500


def _looks_like_antibot(text: str) -> bool:
    if not text:
        return False
    head = text[:2000]
    return any(p.search(head) for p in ANTIBOT_PATTERNS)


async def fetch_url_static(url: str, user_agent: str) -> Tuple[str, str]:
    """
    用 httpx 直接拿 HTML, 然后跑同样的 extract_content_from_html 抽正文.
    成功返回 (content, "" ); 失败返回 ("<error>...</error>", "").
    比 Playwright 快 3-5x, 且大量学术站点 (PMC 等) 反而更不容易被反爬识别.
    """
    headers = {
        "User-Agent": user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=15.0) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code >= 400:
            return f"<error>Failed to fetch {url} - status code {resp.status_code}</error>", ""
        html = resp.text
        if not html:
            return f"<error>Empty body from {url}</error>", ""
        return extract_content_from_html(html), ""
    except httpx.TimeoutException:
        return f"<error>Timeout fetching {url} (15s)</error>", ""
    except Exception as e:
        return f"<error>Static fetch failed: {str(e)}</error>", ""


async def fetch_url_dynamic(
    url: str, user_agent: str, force_raw: bool = False
) -> Tuple[str, str]:
    """
    使用 Playwright 获取动态渲染后的页面内容，并在浏览器端进行降噪处理。
    返回: (content, prefix_message)
    """
    
    # 启动 Playwright
    async with async_playwright() as p:
        try:
            # 启动无头浏览器
            browser = await p.chromium.launch(headless=True)
            
            # 创建上下文
            context = await browser.new_context(
                user_agent=user_agent,
                # 屏蔽图片和字体加载，加快速度并减少流量
                permissions=['geolocation'],
            )
            
            # 也可以在这里设置路由拦截，阻止加载图片、样式和统计脚本
            await context.route("**/*.{png,jpg,jpeg,gif,css,woff,woff2}", lambda route: route.abort())
            
            page = await context.new_page()

            logger.info(f"Fetching URL: {url}")
            
            # 访问 URL
            # 用 domcontentloaded 而非 networkidle：很多医学站点带长尾埋点请求
            # （如 pmc/cdc/medscape/ebmcalc），networkidle 30s 内永远等不到
            response = await page.goto(url, timeout=30000, wait_until="domcontentloaded")
            
            if not response:
                await browser.close()
                return f"<error>Failed to get response from {url}</error>", ""
            
            if response.status >= 400:
                await browser.close()
                return f"<error>Failed to fetch {url} - status code {response.status}</error>", ""

            # ---------------------------------------------------------
            # 关键步骤：在浏览器内部执行清洗逻辑 (DOM Cleaning)
            # 这一步会删掉所有的 CSS、JS、SVG 图标、隐藏元素等
            # ---------------------------------------------------------
            await page.evaluate("""() => {
                // 1. 移除干扰标签 (CSS, JS, 嵌入数据, 媒体)
                // 注意: 不再移除 button/input/select/textarea —— MDCalc / Medscape 等
                // 计算器站点把字段定义放在这些表单元素里, 删掉会丢失核心 calculator 信息
                const tagsToRemove = [
                    'script', 'style', 'noscript', 'link[rel="stylesheet"]',
                    'svg', 'iframe', 'object', 'embed',
                    'meta'
                ];
                
                document.querySelectorAll(tagsToRemove.join(',')).forEach(el => el.remove());

                // 2. 移除通常包含广告或无关内容的类名/ID (根据经验添加)
                const selectorsToRemove = [
                    '#cookie-banner', '.cookie-consent', '.ad-container', 
                    '[role="alert"]', 'footer', 'nav'
                ];
                try {
                    document.querySelectorAll(selectorsToRemove.join(',')).forEach(el => el.remove());
                } catch(e) {}

                // 3. 处理图片：移除 Base64 图片，保留有意义的图片 Alt 文本
                document.querySelectorAll('img').forEach(img => {
                    // 如果是 base64 数据图，直接移除或替换为文本
                    if (img.src.startsWith('data:')) {
                        img.remove();
                    }
                });
                
                // 4. 移除隐藏元素 (display: none)
                // 注意：这比较耗时，如果页面很大可以跳过
                document.querySelectorAll('*').forEach(el => {
                    if (window.getComputedStyle(el).display === 'none') {
                        el.remove();
                    }
                });
            }""")

            # 获取清洗后的 HTML
            cleaned_html = await page.content()
            await browser.close()

        except Exception as e:
            logger.error(f"Browser fetch failed: {e}")
            return f"<error>Browser fetch failed: {str(e)}</error>", ""

    if force_raw:
        return cleaned_html, "Here is the cleaned HTML content:\n"

    # 转换为 Markdown/文本
    return extract_content_from_html(cleaned_html), ""

def build_server(port: int) -> FastMCP:
    """
    Initializes the MCP server with the specified configuration.
    """
    mcp = FastMCP("google_search")

    # --- Tool 1: Google Search ---
    @mcp.tool()
    async def search(query: str) -> str:
        """
        Execute a Google search and return the top results.

        Args:
            query: The search query string.
        """
        logger.info(f"Received search request: {query}")
        num_results = 10
        try:
            # 执行搜索
            items = await _search(query=query, num_results=num_results)
            
            if not items:
                return "No results found."
                
            # 返回格式化的 JSON 字符串
            return json.dumps(items, ensure_ascii=False, indent=2)
            
        except ValueError as ve:
            return json.dumps({"error": f"Configuration error: {str(ve)}"})
        except Exception as e:
            logger.error(f"Search tool failed: {e}")
            return json.dumps({"error": f"Search failed: {str(e)}"})

    # --- Tool 2: Web Fetch (httpx fast-path → Playwright fallback) ---
    @mcp.tool()
    async def fetch(url: str) -> str:
        """
        Fetch a URL and return cleaned text content.

        Strategy:
          1. Try a fast static GET via httpx (works for most static pages including
             MDCalc, PMC, Wikipedia, MDApp).
          2. If static fetch fails, returns very little content, or trips an
             anti-bot challenge page, fall back to a headless browser (Playwright)
             for JS-rendered or harder pages.
          3. If both produce essentially no usable content, return a structured
             <warning> telling the model to stop retrying this URL.

        Args:
            url: The URL to fetch.
        """
        logger.info(f"Received fetch request: {url}")
        if not url:
            return "<error>URL is required</error>"

        # ── Phase 1: static (httpx) ──
        content, prefix = await fetch_url_static(url, DEFAULT_USER_AGENT)
        used = "static"

        # 决定是否需要 fallback 到 Playwright
        need_fallback = (
            content.startswith("<error>")
            or len(content) < STATIC_MIN_USEFUL_CHARS
            or _looks_like_antibot(content)
        )
        if need_fallback:
            logger.info(f"Static fetch insufficient (len={len(content)}); trying Playwright for {url}")
            dyn_content, dyn_prefix = await fetch_url_dynamic(url, DEFAULT_USER_AGENT)
            # Playwright 结果更长且不是错误/反爬, 才认为更优
            dyn_ok = (
                not dyn_content.startswith("<error>")
                and not _looks_like_antibot(dyn_content)
                and len(dyn_content) > len(content)
            )
            if dyn_ok:
                content, prefix, used = dyn_content, dyn_prefix, "playwright"

        # ── 结果分类 ──
        # 1. 仍然是 <error>: 直接返回, 让模型换 URL 而不是重试同 URL
        if content.startswith("<error>"):
            return (
                f"{content}\n\n"
                f"<warning>This URL is unreachable (tried both static and headless browser). "
                f"Do NOT retry the same URL — pick a different source or compute directly "
                f"from medical knowledge.</warning>"
            )
        # 2. 反爬质询页
        if _looks_like_antibot(content):
            return (
                f"<warning>The page returned an anti-bot challenge instead of real content "
                f"(detected on URL {url}). Do NOT retry this URL — try a different source "
                f"such as MDCalc, MDApp, NCBI PMC, or Wikipedia.</warning>\n\n"
                f"Raw page snippet:\n{content[:400]}"
            )
        # 3. 内容仍然太短 (例如 250 字符) — 警告但仍返回
        if len(content) < STATIC_MIN_USEFUL_CHARS:
            return (
                f"<warning>Fetched content from {url} is unusually short "
                f"({len(content)} chars). The page likely lacks the calculator details "
                f"you need; try a different URL rather than re-fetching this one.</warning>\n\n"
                f"{content}"
            )

        # 4. 正常返回 (上层 react.py 还会按 TOOL_RESULT_MAX_CHARS 再做一次截断)
        return f"{prefix}[fetched via {used}] Contents of {url}:\n\n{content}"
    
    return mcp


@click.command()
@click.option(
    "--transport",
    type=click.Choice(["stdio", "sse"]),
    default="stdio",
    help="Transport type",
)
@click.option("--port", default=8000, help="Port to listen on for SSE")
def main(transport: str, port: int):
    """
    Starts the initialized MCP server.
    """
    logger.info(f"Starting the MCP server on port {port} with transport {transport}")
    
    mcp = build_server(port)
    
    if transport == "sse":
        mcp.run(transport="sse", port=port)
    else:
        mcp.run(transport="stdio")

if __name__ == "__main__":
    main()