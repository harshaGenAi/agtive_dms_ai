"""Made-up content and FAQ data for tests/test_farmer_learn.py. Activities and events reuse tests/dealer_activities_fixture.py
(the farmer calls the same /activities/dealer/... routes). Today is 2026-11-30 there, so the learn tests use that day."""
from __future__ import annotations

from typing import Any


def content(cid, title, ctype="ADVISORY", *, views=10, likes=2, published="2026-11-20T08:00:00+00:00", description="<p>Short text</p>", **extra):
    return {"content_id": cid, "content_type_id": ctype, "article_type": None, "title": title, "sub_title": "Sub " + title,
            "description": description, "image_url": "https://store/i.png", "slug": "slug-" + cid, "meta_title": "SEO title",
            "meta_description": "SEO description", "preview_url": "https://store/p", "author_id": "author-secret", "author_name": "Dr Rao",
            "language_id": "EN", "language_name": "English", "visibility": "PUBLIC", "view_count": views, "like_count": likes, "share_count": 1,
            "download_count": 0, "published_at": published, "tags": [{"tag_id": "t1", "name": "Pests", "created_at": "2026-01-01"}],
            "category": {"category_id": "cat-1", "name": "Crop care"}, "crops": [{"crop_id": "C1", "name": "Paddy"}],
            "blog_detail": {"content_id": cid, "key_takeaway": "Spray early. Call 98765 43210", "reading_time_minutes": 4, "crop_category": "Cereals"},
            "knowledge_detail": None, "video_detail": None, "overview_items": [], "faqs": [], "documents": [], "comment_count": 3,
            "is_liked_by_me": True, "is_saved_by_me": False, "created_at": "2026-11-19T08:00:00+00:00", **extra}


CONTENT: list[dict[str, Any]] = [
    content("c1", "Paddy pest control", views=120, likes=12),
    content("c2", "Wheat sowing guide", "BLOG", views=40, published="2026-11-25T08:00:00+00:00"),
    content("c3", "Drip irrigation video", "VIDEO", views=300, likes=40, published="2026-10-01T08:00:00+00:00",
            video_detail={"content_id": "c3", "video_url": "https://store/v.mp4", "thumbnail_url": "https://store/t.png", "duration_seconds": 270}),
]

ARTICLE = content(
    "c1", "Paddy pest control",
    description="<h2>Stem borer</h2><p>Spray <b>chlorantraniliprole</b> at 150 ml per acre.&nbsp;Call&nbsp;98765&nbsp;43210 or mail help@example.com.</p>"
                "<ul><li>Scout weekly</li><li>Keep bunds clean</li></ul><script>alert(1)</script>",
    overview_items=[{"item_id": "i2", "property_name": "Season", "property_value": "Kharif", "sort_order": 2},
                    {"item_id": "i1", "property_name": "Crop", "property_value": "Paddy", "sort_order": 1}],
    faqs=[{"faq_id": "f1", "question": "When to spray?", "answer": "<p>At 30 days.</p>", "sort_order": 1, "created_by": "u-secret"}],
    documents=[{"document_id": "d1", "file_name": "guide.pdf", "file_url": "https://store/guide.pdf", "file_size_kb": 120, "uploaded_at": "2026-01-01"}],
)

FAQS: list[dict[str, Any]] = [
    {"faq_id": "q1", "content_id": None, "crop_id": None, "zone_id": "Z1", "language_id": "EN", "faq_category_id": "REWARDS", "status_id": "PUBLISHED",
     "created_by": "u-secret", "created_by_name": "Admin", "updated_by": None, "published_at": "2026-10-10T00:00:00+00:00", "published_by": "u-secret",
     "question": "How do reward points work?", "answer": "<p>Earn 1 point per 100 rupees. Call 98765 43210.</p>", "sort_order": 1},
    {"faq_id": "q2", "content_id": None, "crop_id": "C1", "zone_id": None, "language_id": "EN", "faq_category_id": "ORDERS", "status_id": "PUBLISHED",
     "created_by": "u-secret", "created_by_name": "Admin", "updated_by": None, "published_at": "2026-10-11T00:00:00+00:00", "published_by": None,
     "question": "How do I track an order?", "answer": "Open My Orders.", "sort_order": 2},
]
