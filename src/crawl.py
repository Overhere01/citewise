"""Save a web page as Markdown, using Crawl4AI.

Usage:
    uv run python src/crawl.py https://example.com/some-article
    uv run python src/crawl.py https://example.com/some-article -o notes/article.md
    uv run python src/crawl.py https://example.com/some-article --full

The page loads in a headless Chromium, so pages built with JavaScript work too.
By default it keeps the main text and drops menus, headers, footers, sidebars
and cookie-consent banners; --full keeps everything Crawl4AI found. The file
starts with a short front-matter block giving the source URL, the page title and
the crawl date. With no -o it goes to data/raw/<page-name>.md, which git ignores.
"""

import argparse
import asyncio
import datetime
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

os.environ.setdefault("CRAWL4AI_NO_CLOUD_NOTICE", "1")  # skip Crawl4AI's hosted-service banner

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
from crawl4ai.content_filter_strategy import PruningContentFilterLXML
from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"

# Elements that hold cookie and consent banners on common sites (OneTrust, Cookiebot, Didomi, ...).
CONSENT_SELECTORS = ", ".join([
    "#onetrust-consent-sdk", "#CybotCookiebotDialog", "#didomi-host", "#usercentrics-root",
    ".cc-window", ".qc-cmp2-container",
    "[id*='cookie' i]", "[class*='cookie' i]", "[id*='consent' i]", "[class*='consent' i]",
    "[aria-label*='cookie' i]",
])

# Lines a banner can still leave behind when it isn't in one of those elements.
BANNER_LINE = re.compile(
    r"""^\s*(
        .*\b(we|this\ site|this\ website)\b.*\buse[s]?\ cookies\b.*   # "We use cookies ..."
      | .*\bcookie\ (preferences|settings|policy)\b.{0,40}            # short cookie-settings links
      | (accept|reject|decline|allow)(\ all)?(\s+(accept|reject|decline|allow)(\ all)?)*   # bare buttons
      | (manage\ )?preferences
      | close
      | opens\ in\ a\ new\ window.*                                    # screen-reader link hints
    )\s*$""",
    re.IGNORECASE | re.VERBOSE,
)


def clean(markdown: str) -> str:
    """Drop leftover consent-banner lines and empty Vue/Angular comment markers."""
    markdown = markdown.replace("<!---->", "")
    lines = [line for line in markdown.splitlines() if not BANNER_LINE.match(line)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def default_path(url: str) -> Path:
    parts = urlparse(url)
    name = Path(parts.path.rstrip("/")).stem or parts.netloc
    return RAW_DIR / (re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") + ".md")


async def crawl(url: str, full: bool = False) -> tuple[str, str]:
    """Return the page's title and Markdown."""
    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        remove_overlay_elements=True,
        remove_consent_popups=True,
    )
    if not full:
        config.excluded_tags = ["nav", "header", "footer", "aside", "form"]
        config.excluded_selector = CONSENT_SELECTORS
        config.markdown_generator = DefaultMarkdownGenerator(
            content_filter=PruningContentFilterLXML(threshold=0.45, threshold_type="dynamic"),
        )
    async with AsyncWebCrawler(config=BrowserConfig(headless=True, verbose=False)) as crawler:
        result = await crawler.arun(url=url, config=config)
    if not result.success:
        raise RuntimeError(result.error_message or "the crawl failed")
    markdown = result.markdown.raw_markdown if full else (
        result.markdown.fit_markdown or result.markdown.raw_markdown)
    title = ((result.metadata or {}).get("title") or url).strip()
    return title, (markdown if full else clean(markdown))


def main() -> None:
    parser = argparse.ArgumentParser(description="Save a web page as Markdown.")
    parser.add_argument("url")
    parser.add_argument("-o", "--output", type=Path, help="file to write (default: data/raw/<page-name>.md)")
    parser.add_argument("--full", action="store_true", help="keep the whole page, banners and menus included")
    args = parser.parse_args()

    if urlparse(args.url).scheme not in ("http", "https"):
        sys.exit("Give a full http:// or https:// address.")
    try:
        title, markdown = asyncio.run(crawl(args.url, full=args.full))
    except RuntimeError as err:
        sys.exit(f"Couldn't crawl {args.url}: {err}")
    if not markdown.strip():
        sys.exit(f"{args.url} gave no text. Try --full.")

    out = args.output or default_path(args.url)
    out.parent.mkdir(parents=True, exist_ok=True)
    front = (f"---\nsource: {args.url}\ntitle: \"{title.replace('\"', '\\\"')}\"\n"
             f"crawled: {datetime.date.today().isoformat()}\n---\n\n")
    if not re.search(r"^# ", markdown, re.MULTILINE):  # the filter often drops the page's own <h1>
        markdown = f"# {title}\n\n{markdown}"
    out.write_text(front + markdown, encoding="utf-8")
    print(f"Saved {out} ({len(markdown):,} characters)")


if __name__ == "__main__":
    main()
