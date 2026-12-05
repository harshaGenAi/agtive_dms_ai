"""Worked-out figures for the partner content tools (PRT020): blogs, articles, videos, advisories, announcements, FAQs.

Content is reader-facing text, so a title and a description are kept (cut to a fixed length). What is dropped: image,
preview and document storage links, internal user ids, the per-reader liked/saved flags (they describe the logged-in
partner, not the content), and anything the content table keeps for the CMS only (tenant, soft-delete flag).

Rules used here:
  published   published_at is set and the status is PUBLISHED (a row with no status field, as readers get, counts as published)
  expired     expires_at is in the past
  today       the India calendar day
"""
from __future__ import annotations

from collections import Counter
from typing import Any

from tools.partner.orders import metrics as om
from tools.partner.orders.metrics import _day, _pct, _top

_LIST_TEXT = 300
_DETAIL_TEXT = 2000
_FAQ_LIST_ANSWER = 300
_FAQ_ANSWER = 1000


def _rows(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def cut(value: Any, limit: int) -> tuple[str | None, bool]:
    """Text with phone numbers, emails and ID numbers masked, white space collapsed, cut to `limit`: (text, was_cut)."""
    from tools.partner.support.metrics import clean_text
    return clean_text(value, limit)


def _names(items: Any, key: str) -> list[str]:
    return [str(i[key]) for i in items if isinstance(i, dict) and i.get(key)] if isinstance(items, list) else []


def add_content_flags(row: dict[str, Any], today, text_limit: int) -> None:
    """Names, dates and counts worked out on one content row (list or detail)."""
    cat = row.get("category")
    row["category_name"] = cat.get("name") if isinstance(cat, dict) else (cat if isinstance(cat, str) else None)
    row["tag_names"] = _names(row.get("tags"), "name")
    row["crop_names"] = _names(row.get("crops"), "name")
    row["document_count"] = len(row["documents"]) if isinstance(row.get("documents"), list) else None
    text, was_cut = cut(row.get("description"), text_limit)
    row["description_length"] = len(str(row.get("description") or ""))
    row["description"], row["text_shortened"] = text, was_cut
    published, expires = _day(row.get("published_at")), _day(row.get("expires_at"))
    row["days_since_published"] = (today - published).days if published else None
    row["days_to_expiry"] = (expires - today).days if expires else None
    row["is_expired"] = bool(expires and expires < today)
    views = row.get("view_count")
    likes = row.get("like_count")
    row["likes_per_100_views"] = round(100 * likes / views, 1) if isinstance(views, (int, float)) and views and isinstance(likes, (int, float)) else None
    row["engagement"] = sum(v for v in (row.get("like_count"), row.get("share_count"), row.get("comment_count"), row.get("download_count"))
                            if isinstance(v, (int, float)))


CONTENT_FLAG_FIELDS = ("category_name", "tag_names", "crop_names", "document_count", "description_length", "text_shortened",
                       "days_since_published", "days_to_expiry", "is_expired", "likes_per_100_views", "engagement")

PARTNER_CONTENT_LIST_FIELDS: list[Any] = [
    "content_id", "content_type_id", "article_type", "title", "sub_title", "description", "language_id", "language_name",
    "author_name", "visibility", "status_id", "is_active", "view_count", "like_count", "share_count", "download_count",
    "comment_count", "published_at", "created_at", "scheduled_at", "expires_at", *CONTENT_FLAG_FIELDS,
]


def add_content_list_figures(rows: list[Any]) -> dict[str, Any]:
    items = _rows(rows)
    today = om._today()
    for r in items:
        add_content_flags(r, today, _LIST_TEXT)
    if not items:
        return {}
    return {"page_totals": {
        "scope": "only this page, not all content",
        "items": len(items),
        "by_type": dict(Counter(str(r.get("content_type_id")) for r in items)),
        "views": sum(r.get("view_count") or 0 for r in items),
        "likes": sum(r.get("like_count") or 0 for r in items),
        "expired": sum(1 for r in items if r.get("is_expired")),
        "most_viewed": max(items, key=lambda r: r.get("view_count") or 0).get("title"),
    }}


def _detail_blocks(r: dict[str, Any]) -> None:
    """Flatten the type-specific blocks so one detail reads the same for a blog, an article and a video."""
    for block in ("blog_detail", "knowledge_detail"):
        d = r.get(block)
        if isinstance(d, dict):
            r.setdefault("key_takeaway", d.get("key_takeaway"))
            r.setdefault("reading_time_minutes", d.get("reading_time_minutes"))
            if d.get("crop_category"):
                r.setdefault("crop_category", d.get("crop_category"))
    v = r.get("video_detail")
    if isinstance(v, dict):
        r["duration_seconds"] = v.get("duration_seconds")
        r["duration_minutes"] = round(v["duration_seconds"] / 60, 1) if isinstance(v.get("duration_seconds"), (int, float)) else None
    r["overview"] = [{"name": i.get("property_name"), "value": i.get("property_value")}
                     for i in sorted(_rows(r.get("overview_items")), key=lambda i: i.get("sort_order") or 0)]
    r["faq_list"] = [{"question": i.get("question"), "answer": cut(i.get("answer"), _FAQ_ANSWER)[0]}
                     for i in sorted(_rows(r.get("faqs")), key=lambda i: i.get("sort_order") or 0)]
    r["document_list"] = [{"file_name": d.get("file_name"), "file_size_kb": d.get("file_size_kb")} for d in _rows(r.get("documents"))]
    r["faq_count"] = len(r["faq_list"])
    r["has_video"] = isinstance(v, dict) and bool(v.get("video_url"))


def add_content_detail_figures(records: list[Any]) -> dict[str, Any]:
    today = om._today()
    cut_any = False
    for r in _rows(records):
        add_content_flags(r, today, _DETAIL_TEXT)
        _detail_blocks(r)
        cut_any = cut_any or r.get("text_shortened")
    return {"text": f"description is cut to {_DETAIL_TEXT} characters; links to images, videos and files are not returned"} if cut_any else {}


PARTNER_CONTENT_DETAIL_FIELDS: list[Any] = [
    "content_id", "content_type_id", "article_type", "title", "sub_title", "description", "language_id", "language_name",
    "author_name", "visibility", "status_id", "is_active", "view_count", "like_count", "share_count", "download_count",
    "comment_count", "published_at", "created_at", "updated_at", "scheduled_at", "expires_at",
    "key_takeaway", "reading_time_minutes", "crop_category", "duration_seconds", "duration_minutes", "has_video",
    "overview", "faq_list", "faq_count", "document_list", *CONTENT_FLAG_FIELDS,
]


# ---- lookups ----------------------------------------------------------------------------------------
def add_lookup_figures(rows: list[Any]) -> dict[str, Any]:
    return {"count": len(_rows(rows))}


CONTENT_LANGUAGE_FIELDS = ["language_id", "name"]
CONTENT_CATEGORY_FIELDS = ["category_id", "name"]
CONTENT_SEGMENT_FIELDS = ["segment_id", "name"]


# ---- FAQs -------------------------------------------------------------------------------------------
def add_faq_flags(row: dict[str, Any], answer_limit: int, categories: dict[str, str] | None, today) -> None:
    row["category_name"] = (categories or {}).get(str(row.get("faq_category_id")))
    row["answer_length"] = len(str(row.get("answer") or ""))
    row["answer"], row["text_shortened"] = cut(row.get("answer"), answer_limit)
    row["question"] = cut(row.get("question"), 400)[0]
    published = _day(row.get("published_at"))
    row["days_since_published"] = (today - published).days if published else None


def make_faq_list_figures(categories: dict[str, str] | None):
    def enrich(rows: list[Any]) -> dict[str, Any]:
        items, today = _rows(rows), om._today()
        for r in items:
            add_faq_flags(r, _FAQ_LIST_ANSWER, categories, today)
        if not items:
            return {}
        return {"page_totals": {"scope": "only this page, not all FAQs", "faqs": len(items),
                                "by_status": dict(Counter(str(r.get("status_id")) for r in items)),
                                "by_category": dict(Counter(str(r.get("category_name")) for r in items))}}
    return enrich


def make_faq_detail_figures(categories: dict[str, str] | None):
    def enrich(records: list[Any]) -> dict[str, Any]:
        today = om._today()
        for r in _rows(records):
            add_faq_flags(r, _FAQ_ANSWER, categories, today)
        return {}
    return enrich


FAQ_FLAG_FIELDS = ("category_name", "answer_length", "text_shortened", "days_since_published")
PARTNER_FAQ_LIST_FIELDS: list[Any] = ["faq_id", "question", "answer", "faq_category_id", "language_id", "crop_id", "zone_id", "status_id",
                                      "created_by_name", "published_at", *FAQ_FLAG_FIELDS]
PARTNER_FAQ_DETAIL_FIELDS: list[Any] = ["faq_id", "question", "answer", "faq_category_id", "language_id", "crop_id", "zone_id", "status_id",
                                        "content_id", "created_by_name", "published_at", *FAQ_FLAG_FIELDS]
FAQ_CATEGORY_FIELDS = ["category_id", "category_name"]


# ---- totals -----------------------------------------------------------------------------------------
CONTENT_SCAN_FIELDS: list[Any] = ["content_id", "content_type_id", "title", "language_name", ("category", ["name"]), "status_id", "visibility",
                                  "is_active", "view_count", "like_count", "share_count", "download_count", "comment_count",
                                  "published_at", "created_at", "expires_at", ("tags", ["name"]), ("crops", ["name"])]


def _sum(rows: list[dict[str, Any]], key: str) -> int:
    return sum(r.get(key) for r in rows if isinstance(r.get(key), (int, float)))


def summarise_content(rows: list[dict[str, Any]], today) -> dict[str, Any]:
    """Totals over every content row read: counts by type, status, category and language; reach; best and worst; by month."""
    rows = _rows(rows)
    for r in rows:
        cat = r.get("category")
        r["_cat"] = cat.get("name") if isinstance(cat, dict) else None
        exp = _day(r.get("expires_at"))
        r["_expired"] = bool(exp and exp < today)
        r["_soon"] = bool(exp and 0 <= (exp - today).days <= 30)
    views = _sum(rows, "view_count")
    likes = _sum(rows, "like_count")
    by_month = Counter((_day(r.get("published_at")) or _day(r.get("created_at"))).strftime("%Y-%m") for r in rows
                       if _day(r.get("published_at")) or _day(r.get("created_at")))
    tagged = Counter(n for r in rows for n in _names(r.get("tags"), "name"))
    ranked = sorted(rows, key=lambda r: r.get("view_count") or 0, reverse=True)
    brief = lambda r: {"title": r.get("title"), "type": r.get("content_type_id"), "views": r.get("view_count") or 0, "likes": r.get("like_count") or 0}
    data = {
        "content": {"count": len(rows), "expired": sum(r["_expired"] for r in rows), "expiring_in_30_days": sum(r["_soon"] for r in rows),
                    "inactive": sum(1 for r in rows if r.get("is_active") is False)},
        "reach": {"views": views, "likes": likes, "shares": _sum(rows, "share_count"), "downloads": _sum(rows, "download_count"),
                  "comments": _sum(rows, "comment_count"), "avg_views_per_item": round(views / len(rows), 1) if rows else None,
                  "likes_per_100_views": _pct(likes, views)},
        "by_type": dict(Counter(str(r.get("content_type_id")) for r in rows)),
        "views_by_type": {t: sum(r.get("view_count") or 0 for r in rows if str(r.get("content_type_id")) == t)
                          for t in dict.fromkeys(str(r.get("content_type_id")) for r in rows)},
        "by_status": dict(Counter(str(r.get("status_id")) for r in rows if r.get("status_id"))),
        "by_category": dict(Counter(r["_cat"] or "No category" for r in rows)),
        "by_language": dict(Counter(str(r.get("language_name") or "Not set") for r in rows)),
        "by_month": [{"month": m, "items": n} for m, n in sorted(by_month.items())],
        "most_viewed": [brief(r) for r in ranked[:5]],
        "least_viewed": [brief(r) for r in ranked[::-1][:5]] if len(ranked) > 5 else [],
        "top_tags": _top(dict(tagged), 10),
        "never_viewed": sum(1 for r in rows if not r.get("view_count")),
    }
    for r in rows:
        for k in ("_cat", "_expired", "_soon"):
            r.pop(k, None)
    return data


def compare_content(current: dict[str, Any], earlier: dict[str, Any]) -> dict[str, Any]:
    def pair(now: Any, before: Any) -> dict[str, Any]:
        change = round(100 * (now - before) / before, 1) if isinstance(before, (int, float)) and before else None
        return {"now": now, "before": before, "change_pct": change}
    return {"published": pair(current["content"]["count"], earlier["content"]["count"]),
            "views": pair(current["reach"]["views"], earlier["reach"]["views"]),
            "likes": pair(current["reach"]["likes"], earlier["reach"]["likes"])}
