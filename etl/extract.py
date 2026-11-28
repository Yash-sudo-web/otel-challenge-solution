"""Step 2: Extract. Scrape the data site with Playwright and save a raw JSON snapshot.

What it does:
  1. /verify    -> read the Raw JSON (targets + anchor date). Read again at the end
                   to make sure the anchor date did not roll over mid-scrape.
  2. /reference -> click each of the 5 tabs and read its table.
  3. /reservations -> click "Next" until "Page N of M" says N == M, collecting
                   every reservation id. Checks: no duplicates, count == header.
  4. /reservations/<id> -> open every detail page (a few in parallel), read the
                   field list and the per-night stay rows table.

Nothing here parses types or applies business rules; that is transform.py's job.
The output is a plain snapshot of what the site showed, so a load can be re-run
from the file without hitting the site again.

Usage:  python -m etl.extract            (writes etl/raw/<anchor_date>.json)
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import Page, async_playwright

BASE_URL = os.environ.get("DATA_SITE_URL", "https://otel-hackathon-data-site.vercel.app")
RAW_DIR = Path(__file__).parent / "raw"
DETAIL_CONCURRENCY = 6
REFERENCE_TABS = ["Room types", "Markets", "Channels", "Rate plans", "Macro history"]


async def launch(p):
    # In the cloud container Chromium lives here; on a Mac, plain launch() works
    # after `playwright install chromium`.
    exe = os.environ.get("CHROMIUM_PATH")
    if exe is None and Path("/opt/pw-browsers/chromium").exists():
        exe = "/opt/pw-browsers/chromium"
    return await p.chromium.launch(executable_path=exe) if exe else await p.chromium.launch()


async def read_table(page: Page, table) -> list[dict[str, str]]:
    """Read an HTML table into a list of {header: cell_text} dicts."""
    headers = [h.strip().lower() for h in await table.locator("thead th").all_inner_texts()]
    rows = []
    for tr in await table.locator("tbody tr").all():
        cells = [c.strip() for c in await tr.locator("td").all_inner_texts()]
        rows.append(dict(zip(headers, cells)))
    return rows


async def wait_for_stable_rows(page: Page, settle_ms: int = 300) -> None:
    """Wait until the table's row count stops changing between two reads."""
    previous = -1
    while True:
        count = await page.locator("tbody tr").count()
        if count == previous and count > 0:
            return
        previous = count
        await page.wait_for_timeout(settle_ms)


async def scrape_verify(page: Page) -> dict:
    await page.goto(f"{BASE_URL}/verify", wait_until="networkidle")
    await page.get_by_text("Raw JSON", exact=True).click()
    pre = page.locator("pre").first
    await pre.wait_for()
    return json.loads(await pre.inner_text())


async def scrape_reference(page: Page) -> dict[str, list[dict]]:
    await page.goto(f"{BASE_URL}/reference", wait_until="networkidle")
    out = {}
    for tab in REFERENCE_TABS:
        await page.get_by_role("tab", name=tab, exact=True).click()
        await page.wait_for_function(
            "name => document.querySelector('[role=tab][aria-selected=true]')?.innerText.trim() === name",
            arg=tab,
        )
        out[tab] = await read_table(page, page.locator("table").first)
    return out


async def scrape_list(page: Page) -> dict:
    """Walk every list page by clicking Next. Returns ids in site order + checks."""
    await page.goto(f"{BASE_URL}/reservations", wait_until="networkidle")
    header = await page.get_by_text(re.compile(r"\d+ reservations · book as of")).inner_text()
    header_total = int(re.match(r"(\d+)", header).group(1))

    ids: list[str] = []
    rows: list[dict] = []
    pages_seen = 0
    await wait_for_stable_rows(page)
    while True:
        indicator = await page.get_by_text(re.compile(r"Page \d+ of \d+")).inner_text()
        current, total_pages = map(int, re.findall(r"\d+", indicator))
        page_rows = await read_table(page, page.locator("table").first)
        pages_seen += 1
        rows.extend(page_rows)
        ids.extend(r["reservation"] for r in page_rows)

        next_btn = page.get_by_test_id("next-page")
        if current == total_pages:
            # Last page: Next must be disabled, otherwise we can't trust the count.
            assert await next_btn.is_disabled(), "Next is still enabled on the last page"
            break
        await next_btn.click()
        # Client-side render and the URL stays the same, so wait for the page
        # indicator to move on, then for the row count to settle. (A first
        # version only waited for the first row to change and read a half-
        # rendered table: 155 ids instead of 254. The count check caught it.)
        await page.wait_for_function(
            "n => document.body.innerText.includes(`Page ${n} of`)", arg=current + 1
        )
        await wait_for_stable_rows(page)

    assert len(ids) == len(set(ids)), "duplicate reservation ids across pages"
    assert len(ids) == header_total, f"scraped {len(ids)} ids but header says {header_total}"
    return {"header_total": header_total, "pages_scraped": pages_seen,
            "total_pages": total_pages, "ids": ids, "list_rows": rows}


async def scrape_detail(page: Page, rid: str) -> dict:
    await page.goto(f"{BASE_URL}/reservations/{rid}", wait_until="networkidle")
    await page.get_by_text("STAY ROWS").wait_for()
    # The field list is a run of <dt>/<dd>-style label/value pairs; read them by label.
    fields = await page.evaluate(
        """() => {
            const out = {};
            document.querySelectorAll('dt').forEach(dt => {
                const dd = dt.nextElementSibling;
                if (dd) out[dt.innerText.trim()] = dd.innerText.trim();
            });
            return out;
        }"""
    )
    stay_header = await page.get_by_text(re.compile(r"stay rows.*\(\d+\)", re.I)).inner_text()
    stay_count = int(re.search(r"\((\d+)\)", stay_header).group(1))
    stay_rows = await read_table(page, page.locator("table").first)
    return {"reservation_id": rid, "fields": fields,
            "stay_rows_header_count": stay_count, "stay_rows": stay_rows}


async def scrape_details(browser, ids: list[str]) -> list[dict]:
    queue: asyncio.Queue[str] = asyncio.Queue()
    for rid in ids:
        queue.put_nowait(rid)
    results: dict[str, dict] = {}

    async def worker():
        page = await browser.new_page()
        while not queue.empty():
            rid = queue.get_nowait()
            for attempt in range(3):  # retry flaky loads
                try:
                    results[rid] = await scrape_detail(page, rid)
                    break
                except Exception:
                    if attempt == 2:
                        raise
        await page.close()

    await asyncio.gather(*(worker() for _ in range(DETAIL_CONCURRENCY)))
    return [results[rid] for rid in ids]


async def extract() -> Path:
    scraped_at = datetime.now(timezone.utc).isoformat()
    async with async_playwright() as p:
        browser = await launch(p)
        page = await browser.new_page()
        verify_before = await scrape_verify(page)
        reference = await scrape_reference(page)
        listing = await scrape_list(page)
        details = await scrape_details(browser, listing["ids"])
        verify_after = await scrape_verify(page)
        await browser.close()

    if verify_before["anchor_date"] != verify_after["anchor_date"]:
        raise RuntimeError("anchor date rolled over during the scrape; run again")

    snapshot = {
        "source_url": BASE_URL,
        "scraped_at": scraped_at,
        "anchor_date": verify_before["anchor_date"],
        "verify": verify_before,
        "reference": reference,
        "list": listing,
        "details": details,
    }
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = RAW_DIR / f"{snapshot['anchor_date']}.json"
    out.write_text(json.dumps(snapshot, indent=1))
    print(f"pages={listing['pages_scraped']} ids={len(listing['ids'])} "
          f"details={len(details)} -> {out}")
    return out


if __name__ == "__main__":
    asyncio.run(extract())
