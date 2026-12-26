import re

from fastapi import HTTPException

from ..schemas.orders import Price


def parse_pages(value: str, count: int) -> list[int]:
    if not 1 <= count <= 20 or len(value) > 160:
        raise HTTPException(422, "Invalid page selection")
    if value.strip() == "all":
        return list(range(1, count + 1))
    pages = set()
    for part in value.split(","):
        match = re.fullmatch(r"[ \t]*([1-9][0-9]?)(?:[ \t]*-[ \t]*([1-9][0-9]?))?[ \t]*", part)
        if not match:
            raise HTTPException(422, "Use page numbers or ranges such as 1-3,5")
        start = int(match[1])
        end = int(match[2] or match[1])
        if not 1 <= start <= end <= count:
            raise HTTPException(422, f"Choose ascending ranges between 1 and {count}")
        pages.update(range(start, end + 1))
    return sorted(pages)


def price(settings, rates, count, prefs):
    if prefs.copies > settings.max_copies or count > settings.max_pages:
        raise HTTPException(422, "Page or copy limit exceeded")
    pages = parse_pages(prefs.pages, count)
    rate = rates.mono_paise if prefs.print_mode == "mono" else rates.colour_paise
    impressions = len(pages) * prefs.copies
    return Price(
        source_page_count=count,
        selected_pages=pages,
        selected_page_count=len(pages),
        copies=prefs.copies,
        print_mode=prefs.print_mode,
        unit_price_paise=rate,
        impressions=impressions,
        total_amount_paise=rate * impressions,
    )
