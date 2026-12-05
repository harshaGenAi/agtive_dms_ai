"""A small, made-up content library, FAQ list and a fake backend that serves them.

Rows have every field the real routes send for a Partner Admin (content_service._build_item, full set), including image and
document links, user ids and per-reader flags, so what the tools keep and drop is tested against the full shape.
"Today" is Tuesday 2026-12-01 (India).
"""
from __future__ import annotations

from datetime import date, datetime, timezone

import httpx

TODAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 5, 0, tzinfo=timezone.utc)

CATEGORIES = [{"category_id": "11111111-0000-0000-0000-000000000001", "name": "Crop care"},
              {"category_id": "11111111-0000-0000-0000-000000000002", "name": "Market news"},
              {"category_id": "11111111-0000-0000-0000-000000000003", "name": "Soil health"}]
LANGUAGES = [{"language_id": "EN", "name": "English"}, {"language_id": "HI", "name": "Hindi"}, {"language_id": "TE", "name": "Telugu"}]
SEGMENTS = [{"segment_id": "22222222-0000-0000-0000-000000000001", "name": "Large farmers", "created_at": "2026-01-01T00:00:00+00:00"}]
FAQ_CATEGORIES = [{"category_id": "ORDERS", "category_name": "Orders"}, {"category_id": "PRODUCTS", "category_name": "Products"},
                  {"category_id": "PAYMENTS", "category_name": "Payments"}, {"category_id": "REWARDS", "category_name": "Rewards"}]
CAT = {c["name"]: c for c in CATEGORIES}

# id no., type, title, status, language, category, published, expires, views, likes, shares, downloads, comments, tags, crops
SPECS = [
    (1, "BLOG", "Managing paddy pests", "PUBLISHED", "EN", "Crop care", "2026-11-25", None, 500, 50, 10, 0, 4, ["paddy", "pest"], ["Paddy"]),
    (2, "BLOG", "Fertiliser prices this month", "PUBLISHED", "HI", "Market news", "2026-11-10", "2026-12-15", 300, 12, 3, 0, 1, ["price"], []),
    (3, "ARTICLE", "Understanding soil pH", "PUBLISHED", "EN", "Soil health", "2026-10-05", None, 800, 90, 20, 5, 7, ["soil", "ph"], ["Wheat"]),
    (4, "VIDEO", "Drip irrigation in 5 minutes", "PUBLISHED", "TE", "Crop care", "2026-11-28", None, 1200, 150, 40, 0, 9, ["water"], ["Cotton"]),
    (5, "VIDEO", "Applying urea correctly", "PUBLISHED", "EN", "Crop care", "2026-09-15", "2026-11-20", 100, 4, 0, 0, 0, ["urea"], ["Paddy"]),
    (6, "ADVISORY", "Heavy rain warning", "PUBLISHED", "HI", "Market news", "2026-11-30", "2026-12-20", 60, 3, 1, 0, 0, [], []),
    (7, "ADVISORY", "Pink bollworm alert", "CREATED", "EN", "Crop care", None, None, 0, 0, 0, 0, 0, ["pest"], ["Cotton"]),
    (8, "ANNOUNCE", "Holiday schedule", "PUBLISHED", "EN", None, "2026-11-01", "2027-01-05", 220, 8, 2, 0, 0, [], []),
    (9, "ARTICLE", "Composting at home", "PUBLISHED", "HI", "Soil health", "2026-08-20", None, 0, 0, 0, 0, 0, ["soil"], []),
    (10, "BLOG", "Rabi planning", "PUBLISHED", "TE", "Crop care", "2026-11-18", None, 150, 15, 5, 0, 2, ["wheat"], ["Wheat"]),
]


def build_content() -> list[dict]:
    rows = []
    for n, kind, title, status, lang, cat, pub, exp, views, likes, shares, dl, comments, tags, crops in SPECS:
        rows.append({
            "content_id": f"cccccccc-0000-0000-0000-{n:012d}", "content_type_id": kind, "article_type": "GENERAL" if kind == "ARTICLE" else None,
            "title": title, "sub_title": f"About {title.lower()}", "description": f"<p>{title}. Call the helpline 9876543210.</p>" + " Long text." * (60 if n == 3 else 2),
            "image_url": f"https://storage.example.com/img/{n}.png", "slug": f"item-{n}", "meta_title": title, "meta_description": "meta",
            "preview_url": f"https://storage.example.com/prev/{n}", "author_id": "u-author", "author_name": "Geetha Partner",
            "language_id": lang, "language_name": next(l["name"] for l in LANGUAGES if l["language_id"] == lang),
            "visibility": "PUBLIC", "view_count": views, "like_count": likes, "share_count": shares, "download_count": dl,
            "published_at": f"{pub}T08:00:00+00:00" if pub else None, "tags": [{"tag_id": f"t{i}", "name": t, "created_at": "2026-01-01T00:00:00+00:00"} for i, t in enumerate(tags)],
            "category": CAT[cat] if cat else None,
            "crops": [{"crop_id": f"CR{i}", "name": c} for i, c in enumerate(crops)],
            "blog_detail": {"content_id": n, "key_takeaway": "Scout weekly", "reading_time_minutes": 4, "crop_category": "Cereal"} if kind == "BLOG" else None,
            "knowledge_detail": {"content_id": n, "key_takeaway": "Test the soil", "reading_time_minutes": 6} if kind == "ARTICLE" else None,
            "video_detail": {"content_id": n, "video_url": f"https://storage.example.com/v/{n}.mp4", "thumbnail_url": "https://storage.example.com/t.png",
                             "duration_seconds": 300} if kind == "VIDEO" else None,
            "overview_items": [{"item_id": "i1", "property_name": "Season", "property_value": "Kharif", "sort_order": 1}] if kind == "ARTICLE" else [],
            "faqs": [{"faq_id": "f1", "question": "When to apply?", "answer": "Early morning.", "sort_order": 1}] if n == 1 else [],
            "documents": [{"document_id": "d1", "file_name": "guide.pdf", "file_url": "https://storage.example.com/guide.pdf", "file_size_kb": 120,
                           "uploaded_at": "2026-11-01T00:00:00+00:00"}] if n in (3, 6) else [],
            "comment_count": comments, "is_liked_by_me": False, "is_saved_by_me": False, "status_id": status, "tenant_id": "tenant-1",
            "published_by": "u-admin" if pub else None, "scheduled_at": None, "expires_at": f"{exp}T08:00:00+00:00" if exp else None,
            "is_active": n != 9, "is_deleted": False, "created_by": "u-author", "updated_by": "u-author",
            "created_at": f"{pub or '2026-11-29'}T07:00:00+00:00", "updated_at": f"{pub or '2026-11-29'}T07:30:00+00:00", "targets": [], "regions": [],
        })
    return rows


CONTENT = build_content()
BY_ID = {c["content_id"]: c for c in CONTENT}

FAQS = [
    {"faq_id": f"ffffffff-0000-0000-0000-{i:012d}", "content_id": None, "question": q, "answer": a, "sort_order": 0, "crop_id": None, "zone_id": None,
     "language_id": "EN", "faq_category_id": cat, "status_id": st, "created_by": "u1", "created_by_name": "Geetha Partner", "updated_by": None,
     "published_at": pub, "published_by": "u2"}
    for i, (q, a, cat, st, pub) in enumerate([
        ("How do I track my order?", "Open Orders and tap the order. Call 9876543210 for help.", "ORDERS", "PUBLISHED", "2026-11-20T00:00:00+00:00"),
        ("When is payment due?", "Within 30 days of the invoice. " * 15, "PAYMENTS", "PUBLISHED", "2026-10-01T00:00:00+00:00"),
        ("How are reward points earned?", "On every paid invoice.", "REWARDS", "PUBLISHED", "2026-11-28T00:00:00+00:00"),
        ("Can I return a product?", "Yes within 7 days.", "PRODUCTS", "CREATED", None),
        ("Where is my refund?", "Refunds take 5 days.", "PAYMENTS", "PUBLISHED", "2026-11-05T00:00:00+00:00"),
    ], 1)
]
FAQ_BY_ID = {f["faq_id"]: f for f in FAQS}


def backend(request: httpx.Request) -> httpx.Response:
    path, q = request.url.path, dict(request.url.params)

    def ok(data, total=None):
        body = {"data": data}
        if total is not None:
            body["total"] = total
        return httpx.Response(200, json=body)

    route = path.split("/content", 1)[1].strip("/")
    if route == "categories":
        return ok(CATEGORIES)
    if route == "languages":
        return ok(LANGUAGES)
    if route == "segments":
        return ok(SEGMENTS)
    if route == "faq-categories":
        return ok(FAQ_CATEGORIES)
    if route == "faqs":
        rows = [f for f in FAQS if (not q.get("faq_category_id") or f["faq_category_id"] == q["faq_category_id"])
                and (not q.get("status_id") or f["status_id"] == q["status_id"])
                and (not q.get("search") or q["search"].lower() in (f["question"] + f["answer"]).lower())]
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 50))
        return ok(rows[skip:skip + limit], len(rows))
    if route.startswith("faqs/"):
        f = FAQ_BY_ID.get(route.split("/", 1)[1])
        return ok(f) if f else httpx.Response(404, json={"detail": "not found"})
    if route == "":
        rows = [c for c in CONTENT if all(not q.get(k) or str(c.get(k)) == q[k] for k in ("content_type_id", "language_id", "status_id"))
                and (not q.get("category_id") or (c["category"] or {}).get("category_id") == q["category_id"])
                and (not q.get("search") or q["search"].lower() in c["title"].lower())]
        sort = q.get("sort_by", "created_at")
        rows = sorted(rows, key=lambda c: (c.get(sort) is None, c.get(sort) or 0), reverse=q.get("sort_dir", "desc") == "desc")
        skip, limit = int(q.get("skip", 0)), int(q.get("limit", 50))
        return ok(rows[skip:skip + limit], len(rows))
    c = BY_ID.get(route)
    return ok(c) if c else httpx.Response(404, json={"detail": "not found"})
