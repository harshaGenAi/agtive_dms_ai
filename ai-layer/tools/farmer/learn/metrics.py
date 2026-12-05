"""What the farmer learn tools return, and the figures worked out for them (content, FAQs, events, the farmer's own activities).

Content and FAQs are reader-facing text, so the text is turned into plain readable text (tags removed, entities decoded,
phone numbers and ids masked) and cut to a fixed length. Left out on purpose: SEO fields (slug, meta title, meta description),
image, preview, video and document storage links, user ids, the farmer's own liked and saved flags, counters the farmer cannot
act on (shares, downloads, comments), and the CMS-only fields. The full lists, per tool, are in
tasks/2026-12-04/farmer-learn-frmlearn/.

Activities and events use the dealer helper (dealer_activity_metrics.py): the farmer calls the same routes
(/activities/dealer/...), scoped to the farmer's own user id. Only the detail field lists differ (no contact details).
Every helper tolerates a missing or odd shape: it leaves the record alone rather than raising.
"""
from __future__ import annotations

import html
import re
from collections import Counter
from typing import Any

from tools.dealer.activities import metrics as dam
from tools.partner.orders import metrics as om
from tools.partner.support.metrics import clean_text

LIST_TEXT = 300
ARTICLE_TEXT = 6000
FAQ_LIST_TEXT = 400
FAQ_TEXT = 1500
FAQ_CATEGORIES = {"ORDERS": "Orders", "PRODUCTS": "Products", "PAYMENTS": "Payments", "REWARDS": "Rewards"}

_BREAKS = re.compile(r"(?i)<\s*(br|/p|/div|/li|/h[1-6]|/tr)\b[^>]*>")
_LIST_ITEM = re.compile(r"(?i)<\s*li\b[^>]*>")
_TAGS = re.compile(r"<[^>]+>")
_SCRIPT = re.compile(r"(?is)<\s*(script|style)\b.*?<\s*/\s*\1\s*>")


def _rows(value: Any) -> list[dict[str, Any]]:
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        value = value.get("name")
    text = str(value).strip() if value not in (None, "") else ""
    return text or None


def _day_text(value: Any) -> str | None:
    day = om._day(value)
    return str(day) if day else None


def plain_text(value: Any, limit: int) -> tuple[str | None, bool]:
    """Readable text out of what the CMS stores (often HTML): (text, was_cut). Paragraph and list breaks are kept as new lines,
    phone numbers, emails and ID numbers are masked, and the whole is cut to `limit` characters."""
    if not value:
        return None, False
    raw = _SCRIPT.sub(" ", str(value))
    raw = _BREAKS.sub("\n", _LIST_ITEM.sub("\n- ", raw))
    raw = html.unescape(_TAGS.sub(" ", raw))
    lines = [" ".join(line.split()) for line in raw.splitlines()]
    lines = [clean_text(line, 100000)[0] or "" for line in lines if line.strip("- ").strip()]
    text = "\n".join(lines)
    return (text[: limit - 1].rstrip() + "…", True) if len(text) > limit else (text or None, False)


def _names(items: Any, key: str = "name") -> list[str]:
    return [str(i[key]) for i in items if isinstance(i, dict) and i.get(key)] if isinstance(items, list) else []


def _block(row: dict[str, Any], *keys: str) -> dict[str, Any]:
    for k in keys:
        if isinstance(row.get(k), dict):
            return row[k]
    return {}


# --- content ------------------------------------------------------------------------------------------------------
CONTENT_LIST_FIELDS: list[Any] = [
    "content_id", "content_type_id", "article_type", "title", "sub_title", "description", "author_name", "language_name",
    "published_on", "days_since_published", "view_count", "like_count", "category_name", "tag_names", "crop_names",
    "key_takeaway", "reading_time_minutes", "duration_minutes", "has_video", "text_shortened",
]
CONTENT_DETAIL_FIELDS: list[Any] = [
    *[f for f in CONTENT_LIST_FIELDS if f not in ("description", "text_shortened")],
    "text", "text_shortened", "overview", "faq_list", "faq_count", "documents", "document_count",
]


def _content_core(row: dict[str, Any], text_limit: int, today) -> dict[str, Any]:
    detail = _block(row, "blog_detail", "knowledge_detail")
    video = _block(row, "video_detail")
    seconds = video.get("duration_seconds")
    text, cut = plain_text(row.get("description"), text_limit)
    published = om._day(row.get("published_at"))
    return {
        "content_id": _text(row.get("content_id")), "content_type_id": _text(row.get("content_type_id")),
        "article_type": _text(row.get("article_type")), "title": _text(row.get("title")), "sub_title": _text(row.get("sub_title")),
        "_text": text, "text_shortened": cut, "author_name": om._person(row.get("author_name")),
        "language_name": _text(row.get("language_name")), "published_on": str(published) if published else None,
        "days_since_published": (today - published).days if published else None,
        "view_count": row.get("view_count"), "like_count": row.get("like_count"),
        "category_name": _text(row.get("category")), "tag_names": _names(row.get("tags")), "crop_names": _names(row.get("crops")),
        "key_takeaway": clean_text(detail.get("key_takeaway"), 400)[0], "reading_time_minutes": detail.get("reading_time_minutes"),
        "duration_minutes": round(seconds / 60, 1) if isinstance(seconds, (int, float)) and not isinstance(seconds, bool) else None,
        "has_video": bool(video.get("video_url")),
        "_overview": row.get("overview_items"), "_faqs": row.get("faqs"), "_documents": row.get("documents"),
    }


def add_content_list_figures(rows: list[Any]) -> dict[str, Any]:
    items, today = _rows(rows), om._today()
    fresh = []
    for r in items:
        c = _content_core(r, LIST_TEXT, today)
        c["description"] = c.pop("_text")
        for k in ("_overview", "_faqs", "_documents"):
            c.pop(k)
        fresh.append(c)
    rows[:] = fresh
    if not fresh:
        return {}
    return {"page_totals": {
        "scope": "only this page, not all content; use rows_total for the full count", "items": len(fresh),
        "by_type": dict(Counter(str(r["content_type_id"]) for r in fresh)),
        "newest": max((r["published_on"] for r in fresh if r["published_on"]), default=None),
        "most_viewed": max(fresh, key=lambda r: r["view_count"] or 0)["title"],
    }}


def add_content_detail_figures(records: list[Any]) -> dict[str, Any]:
    rec = next((r for r in records if isinstance(r, dict)), None)
    if rec is None:
        return {}
    c = _content_core(rec, ARTICLE_TEXT, om._today())
    c["text"] = c.pop("_text")
    overview = sorted(_rows(c.pop("_overview")), key=lambda i: i.get("sort_order") or 0)
    c["overview"] = [{"name": _text(i.get("property_name")), "value": _text(i.get("property_value"))} for i in overview]
    faqs = sorted(_rows(c.pop("_faqs")), key=lambda i: i.get("sort_order") or 0)
    c["faq_list"] = [{"question": clean_text(i.get("question"), 300)[0], "answer": plain_text(i.get("answer"), FAQ_TEXT)[0]} for i in faqs]
    c["faq_count"] = len(c["faq_list"])
    docs = _rows(c.pop("_documents"))
    c["documents"] = [{"file_name": _text(d.get("file_name")), "file_size_kb": d.get("file_size_kb")} for d in docs]
    c["document_count"] = len(docs)
    rec.clear()
    rec.update(c)
    return {"text": f"the article text is plain text cut to {ARTICLE_TEXT} characters; images, videos and files are not returned"} if c["text_shortened"] else {}


CONTENT_CATEGORY_FIELDS: list[Any] = ["category_id", "name"]


def add_content_category_figures(rows: list[Any]) -> dict[str, Any]:
    fresh = [{"category_id": _text(r.get("category_id")), "name": _text(r.get("name"))} for r in _rows(rows)]
    rows[:] = fresh
    return {}


# --- FAQs ---------------------------------------------------------------------------------------------------------
FAQ_FIELDS: list[Any] = ["question", "answer", "category", "faq_category_id", "crop_id", "published_on", "answer_shortened"]


def add_faq_figures(rows: list[Any]) -> dict[str, Any]:
    items = _rows(rows)
    fresh = []
    for r in items:
        answer, cut = plain_text(r.get("answer"), FAQ_LIST_TEXT)
        cat = _text(r.get("faq_category_id"))
        fresh.append({"question": clean_text(r.get("question"), 300)[0], "answer": answer, "category": FAQ_CATEGORIES.get((cat or "").upper(), cat),
                      "faq_category_id": cat, "crop_id": _text(r.get("crop_id")), "published_on": _day_text(r.get("published_at")),
                      "answer_shortened": cut})
    rows[:] = fresh
    if not fresh:
        return {}
    return {"page_totals": {"scope": "only this page, not all FAQs; use rows_total for the full count", "faqs": len(fresh),
                            "by_category": dict(Counter(str(r["category"]) for r in fresh))}}


# --- events and the farmer's own activities (dealer helper, farmer field lists) --------------------------------------------
FARMER_EVENT_FIELDS = dam.DEALER_EVENT_FIELDS
FARMER_EVENT_DETAIL_FIELDS = dam.DEALER_EVENT_DETAIL_FIELDS
FARMER_ACTIVITY_LIST_FIELDS = dam.DEALER_ACTIVITY_LIST_FIELDS
FARMER_ACTIVITY_DETAIL_FIELDS: list[Any] = [
    f for f in dam.DEALER_ACTIVITY_DETAIL_FIELDS if f not in ("products_to_promote", "product_count")
] + ["products_shown", "products_shown_count"]


def add_farmer_activity_detail_figures(records: list[Any]) -> dict[str, Any]:
    """The dealer detail figures, then the participant_* contact fields removed and the products named for the farmer."""
    note = dam.add_activity_detail_figures(records)
    rec = next((r for r in records if isinstance(r, dict)), None)
    if rec is not None:
        for key in [k for k in rec if k.startswith("participant_")]:
            rec.pop(key)
        shown = rec.pop("products_to_promote", None) or []
        rec["products_shown"] = [{"product_name": p.get("product_name"), "brand_name": p.get("brand_name")} for p in shown if isinstance(p, dict)]
        rec["products_shown_count"] = len(rec["products_shown"])
        rec.pop("product_count", None)
    return note
