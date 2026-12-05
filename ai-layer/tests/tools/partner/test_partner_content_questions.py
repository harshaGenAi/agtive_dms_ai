"""Ask the partner content tools (PRT020) the questions a partner would ask, and check each answer against the data.

Same method as the other partner question checks: the real tool runs against a fake backend with made-up content, the true
answer is worked out straight from the data with plain Python, and the two are compared. Each question ends as VALID,
PARTIAL, GAP or WRONG (a bug: the test fails). No live system and no LLM are involved.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date
from unittest import mock

import pytest

from tests.fixtures.partner import content as F
from tests.helpers import CTX, invoke
from tools.partner.orders import metrics as order_metrics

VALID, PARTIAL, GAP, WRONG = "VALID", "PARTIAL", "GAP", "WRONG"
QUESTIONS: list[tuple[str, str, str, callable]] = []
TODAY, C, FQ = F.TODAY, F.CONTENT, F.FAQS


def question(qid: str, text: str, expected: str):
    def register(fn):
        QUESTIONS.append((qid, text, expected, fn))
        return fn
    return register


class Ask:
    def __init__(self):
        self.calls: list[str] = []

    def __call__(self, tool: str, **args) -> dict:
        self.calls.append(tool)
        with mock.patch.object(order_metrics, "_today", return_value=TODAY), mock.patch.object(order_metrics, "_now", return_value=F.NOW):
            return json.loads(invoke(tool, args, F.backend, CTX).content)


# ---- the truth, from the data, without any tool code -------------------------------------------------
day = lambda s: date.fromisoformat(s[:10]) if s else None
titles = lambda rows: sorted(r["title"] for r in rows)
short = lambda out: sorted(r["title"] for r in out["data"])
total = lambda out: out["note"]["rows_total"]
views = lambda rows: sum(r["view_count"] for r in rows)
cat = lambda c: (c["category"] or {}).get("name")
of = lambda **kw: [c for c in C if all(c[k] == v for k, v in kw.items())]
anchor = lambda c: day(c["published_at"]) or day(c["created_at"])
ok = lambda cond, good, detail="": (VALID, good) if cond else (WRONG, detail)
by_title = lambda t: next(c for c in C if c["title"] == t)


def item(ask, t):
    return ask("get_content_item", content_id=by_title(t)["content_id"])["data"]


def totals(ask, **kw):
    return ask("get_content_totals", **kw)["data"]


# =================================== A. counts and reach ===================================
@question("A1", "How many content items do we have?", VALID)
def a1(ask):
    n = totals(ask)["content"]["count"]
    return ok(n == len(C), str(n), n)


@question("A2", "How many blogs, articles, videos, advisories and announcements?", VALID)
def a2(ask):
    got = totals(ask)["by_type"]
    return ok(got == dict(Counter(c["content_type_id"] for c in C)), str(got), got)


@question("A3", "How many videos do we have?", VALID)
def a3(ask):
    n = totals(ask, content_type_id="VIDEO")["content"]["count"]
    return ok(n == len(of(content_type_id="VIDEO")), str(n), n)


@question("A4", "How many views do all our content have?", VALID)
def a4(ask):
    n = totals(ask)["reach"]["views"]
    return ok(n == views(C), str(n), n)


@question("A5", "Total views on blogs?", VALID)
def a5(ask):
    n = totals(ask, content_type_id="BLOG")["reach"]["views"]
    return ok(n == views(of(content_type_id="BLOG")), str(n), n)


@question("A6", "How many likes, shares, downloads and comments in total?", VALID)
def a6(ask):
    r = totals(ask)["reach"]
    want = tuple(sum(c[k] for c in C) for k in ("like_count", "share_count", "download_count", "comment_count"))
    return ok((r["likes"], r["shares"], r["downloads"], r["comments"]) == want, str(want), r)


@question("A7", "What is the average number of views per item?", VALID)
def a7(ask):
    n = totals(ask)["reach"]["avg_views_per_item"]
    return ok(n == round(views(C) / len(C), 1), str(n), n)


@question("A8", "How many items have never been viewed?", VALID)
def a8(ask):
    n = totals(ask)["never_viewed"]
    return ok(n == sum(not c["view_count"] for c in C), str(n), n)


@question("A9", "How many items have expired?", VALID)
def a9(ask):
    n = totals(ask)["content"]["expired"]
    return ok(n == sum(bool(c["expires_at"]) and day(c["expires_at"]) < TODAY for c in C), str(n), n)


@question("A10", "How many items expire in the next 30 days?", VALID)
def a10(ask):
    n = totals(ask)["content"]["expiring_in_30_days"]
    return ok(n == sum(bool(c["expires_at"]) and 0 <= (day(c["expires_at"]) - TODAY).days <= 30 for c in C), str(n), n)


@question("A11", "How many items are in each category?", VALID)
def a11(ask):
    got = totals(ask)["by_category"]
    return ok(got == dict(Counter(cat(c) or "No category" for c in C)), str(got), got)


@question("A12", "How many items are in each language?", VALID)
def a12(ask):
    got = totals(ask)["by_language"]
    return ok(got == dict(Counter(c["language_name"] for c in C)), str(got), got)


@question("A13", "How many items are published and how many are still drafts?", VALID)
def a13(ask):
    got = totals(ask)["by_status"]
    return ok(got == dict(Counter(c["status_id"] for c in C)), str(got), got)


@question("A14", "Which content type gets the most views?", VALID)
def a14(ask):
    got = totals(ask)["views_by_type"]
    want = {t: views(of(content_type_id=t)) for t in {c["content_type_id"] for c in C}}
    return ok(got == want and max(got, key=got.get) == max(want, key=want.get), f"{max(want, key=want.get)} with {max(want.values())}", got)


@question("A15", "What is the like rate (likes per 100 views)?", VALID)
def a15(ask):
    n = totals(ask)["reach"]["likes_per_100_views"]
    return ok(n == round(100 * sum(c["like_count"] for c in C) / views(C), 1), f"{n}", n)


@question("A16", "How many items were published each month?", PARTIAL)
def a16(ask):
    got = {m["month"]: m["items"] for m in totals(ask)["by_month"]}
    want = dict(Counter(anchor(c).strftime("%Y-%m") for c in C))
    if got != want:
        return WRONG, got
    return PARTIAL, "an item never published is counted in the month it was created, which the month list does not say"


@question("A17", "Compare content published in November with October.", VALID)
def a17(ask):
    c = totals(ask, date_from="2026-11-01", date_to="2026-11-30", compare_from="2026-10-01", compare_to="2026-10-31")["compare"]["published"]
    now = sum(anchor(x).month == 11 for x in C)
    before = sum(anchor(x).month == 10 for x in C)
    return ok(c == {"now": now, "before": before, "change_pct": round(100 * (now - before) / before, 1)}, f"{now} vs {before}", c)


# =================================== B. lists ===================================
@question("B1", "Show our latest content.", VALID)
def b1(ask):
    out = ask("list_content", limit=3)
    want = [c["title"] for c in sorted(C, key=lambda c: c["created_at"], reverse=True)[:3]]
    return ok([r["title"] for r in out["data"]] == want, "newest first", out["data"])


@question("B2", "Show our videos.", VALID)
def b2(ask):
    out = ask("list_content", content_type_id="VIDEO")
    return ok(short(out) == titles(of(content_type_id="VIDEO")), f"{total(out)} videos", short(out))


@question("B3", "Videos in Telugu.", VALID)
def b3(ask):
    out = ask("list_content", content_type_id="VIDEO", language="Telugu")
    return ok(short(out) == titles(of(content_type_id="VIDEO", language_id="TE")), short(out)[0], short(out))


@question("B4", "Advisories in Hindi.", VALID)
def b4(ask):
    out = ask("list_content", content_type_id="ADVISORY", language="hindi")
    return ok(short(out) == titles([c for c in of(content_type_id="ADVISORY", language_id="HI")]), "one advisory", short(out))


@question("B5", "Which are the most viewed items?", VALID)
def b5(ask):
    out = ask("list_content", sort_by="view_count", limit=3)
    want = [c["title"] for c in sorted(C, key=lambda c: c["view_count"], reverse=True)[:3]]
    return ok([r["title"] for r in out["data"]] == want, ", ".join(want), out["data"])


@question("B6", "Show items about soil.", VALID)
def b6(ask):
    out = ask("list_content", search="soil")
    return ok(short(out) == titles([c for c in C if "soil" in c["title"].lower()]), short(out)[0], short(out))


@question("B7", "Show Crop care content.", VALID)
def b7(ask):
    out = ask("list_content", category="crop care")
    return ok(short(out) == titles([c for c in C if cat(c) == "Crop care"]), f"{total(out)} items", short(out))


@question("B8", "Which content is still a draft?", VALID)
def b8(ask):
    out = ask("list_content", status_id="CREATED")
    return ok(short(out) == titles(of(status_id="CREATED")), "the pink bollworm advisory", short(out))


@question("B9", "Which items have expired?", PARTIAL)
def b9(ask):
    out = ask("list_content")
    got = sorted(r["title"] for r in out["data"] if r["is_expired"])
    want = titles([c for c in C if c["expires_at"] and day(c["expires_at"]) < TODAY])
    return (PARTIAL, "the flag is on every row, but there is no expired filter, so a long library needs the totals or paging") if got == want else (WRONG, got)


@question("B10", "Which items have an expiry date soon?", VALID)
def b10(ask):
    out = ask("list_content")
    got = sorted(r["title"] for r in out["data"] if r["days_to_expiry"] is not None and 0 <= r["days_to_expiry"] <= 30)
    want = titles([c for c in C if c["expires_at"] and 0 <= (day(c["expires_at"]) - TODAY).days <= 30])
    return ok(got == want, ", ".join(want), got)


@question("B11", "How long ago was each item published?", VALID)
def b11(ask):
    rows = {r["title"]: r["days_since_published"] for r in ask("list_content")["data"]}
    want = {c["title"]: ((TODAY - day(c["published_at"])).days if c["published_at"] else None) for c in C}
    return ok(rows == want, "days since published", rows)


@question("B12", "Which items have the most engagement?", VALID)
def b12(ask):
    rows = ask("list_content")["data"]
    top = max(rows, key=lambda r: r["engagement"])
    best = max(C, key=lambda c: c["like_count"] + c["share_count"] + c["comment_count"] + c["download_count"])
    return ok(top["title"] == best["title"], best["title"], top["title"])


@question("B13", "Which items have the best like rate?", VALID)
def b13(ask):
    rows = [r for r in ask("list_content")["data"] if r["likes_per_100_views"] is not None]
    top = max(rows, key=lambda r: r["likes_per_100_views"])
    best = max([c for c in C if c["view_count"]], key=lambda c: c["like_count"] / c["view_count"])
    return ok(top["title"] == best["title"], best["title"], top["title"])


@question("B14", "Show page two with 4 items a page.", VALID)
def b14(ask):
    out = ask("list_content", skip=4, limit=4)
    return ok(len(out["data"]) == 4 and total(out) == len(C), "4 rows, total 10", len(out["data"]))


@question("B15", "Which content is tagged with pest?", PARTIAL)
def b15(ask):
    rows = ask("list_content")["data"]
    got = sorted(r["title"] for r in rows if "pest" in r["tag_names"])
    want = titles([c for c in C if any(t["name"] == "pest" for t in c["tags"])])
    return (PARTIAL, "tag names are on every row; the backend has no tag filter, so it works only within a page") if got == want else (WRONG, got)


@question("B16", "Which content is about cotton?", PARTIAL)
def b16(ask):
    rows = ask("list_content")["data"]
    got = sorted(r["title"] for r in rows if "Cotton" in r["crop_names"])
    want = titles([c for c in C if any(x["name"] == "Cotton" for x in c["crops"])])
    return (PARTIAL, "crop names are on every row; the filter by crop needs a crop id, so by name it works only within a page") if got == want else (WRONG, got)


# =================================== C. one item ===================================
@question("C1", "What is the reading time of the soil pH article?", VALID)
def c1(ask):
    d = item(ask, "Understanding soil pH")
    return ok(d["reading_time_minutes"] == 6, "6 minutes", d)


@question("C2", "How long is the drip irrigation video?", VALID)
def c2(ask):
    d = item(ask, "Drip irrigation in 5 minutes")
    return ok(d["duration_minutes"] == 5.0 and d["duration_seconds"] == 300, "5 minutes", d)


@question("C3", "What is the key takeaway of the paddy pests blog?", VALID)
def c3(ask):
    d = item(ask, "Managing paddy pests")
    return ok(d["key_takeaway"] == "Scout weekly", d["key_takeaway"], d)


@question("C4", "What documents are attached to the soil pH article?", VALID)
def c4(ask):
    d = item(ask, "Understanding soil pH")
    return ok(d["document_list"] == [{"file_name": "guide.pdf", "file_size_kb": 120}] and "storage.example" not in json.dumps(d), "guide.pdf, 120 KB, no link", d)


@question("C5", "Give me the link to download the guide.", GAP)
def c5(ask):
    d = item(ask, "Understanding soil pH")
    return (GAP, "file and image links are dropped on purpose (storage links); only the file name and size are given") if "file_url" not in json.dumps(d) else (WRONG, d)


@question("C6", "What FAQs are inside the paddy pests blog?", VALID)
def c6(ask):
    d = item(ask, "Managing paddy pests")
    return ok(d["faq_list"] == [{"question": "When to apply?", "answer": "Early morning."}], "one FAQ", d)


@question("C7", "How many views and likes does the drip irrigation video have?", VALID)
def c7(ask):
    d = item(ask, "Drip irrigation in 5 minutes")
    return ok((d["view_count"], d["like_count"]) == (1200, 150), "1200 views, 150 likes", d)


@question("C8", "Who wrote the holiday schedule?", VALID)
def c8(ask):
    return ok(item(ask, "Holiday schedule")["author_name"] == "Geetha Partner", "Geetha Partner")


@question("C9", "When does the rain warning expire?", VALID)
def c9(ask):
    d = item(ask, "Heavy rain warning")
    return ok(d["expires_at"].startswith("2026-12-20") and d["days_to_expiry"] == 19, "20 Dec, in 19 days", d)


@question("C10", "Summarise the soil pH article.", PARTIAL)
def c10(ask):
    d = item(ask, "Understanding soil pH")
    return (PARTIAL, "description is given (cut to 2,000 characters, helpline numbers masked); the summary itself is the model's") if d["description"].startswith("<p>Understanding soil pH.") and "9876543210" not in d["description"] else (WRONG, d["description"][:80])


@question("C11", "Is the pink bollworm advisory published?", VALID)
def c11(ask):
    d = item(ask, "Pink bollworm alert")
    return ok(d["status_id"] == "CREATED" and d["days_since_published"] is None, "no, status CREATED", d)


@question("C12", "How many comments does the paddy pests blog have?", VALID)
def c12(ask):
    return ok(item(ask, "Managing paddy pests")["comment_count"] == 4, "4")


# =================================== D. lookups and FAQs ===================================
@question("D1", "Which content categories exist?", VALID)
def d1(ask):
    out = ask("list_content_categories")
    return ok([c["name"] for c in out["data"]] == [c["name"] for c in F.CATEGORIES] and out["note"]["count"] == 3, "3 categories", out["data"])


@question("D2", "Which languages is content available in?", VALID)
def d2(ask):
    out = ask("list_content_languages")
    return ok(sorted(c["name"] for c in out["data"]) == sorted(c["name"] for c in F.LANGUAGES), "English, Hindi, Telugu", out["data"])


@question("D3", "Which audience groups can content target?", VALID)
def d3(ask):
    return ok([s["name"] for s in ask("list_content_segments")["data"]] == ["Large farmers"], "Large farmers")


@question("D4", "How many FAQs do we have?", VALID)
def d4(ask):
    out = ask("list_faqs")
    return ok(total(out) == len(FQ), str(total(out)), total(out))


@question("D5", "Show FAQs on payments.", VALID)
def d5(ask):
    out = ask("list_faqs", faq_category="payments")
    return ok(sorted(r["question"] for r in out["data"]) == sorted(f["question"] for f in FQ if f["faq_category_id"] == "PAYMENTS"), f"{total(out)} FAQs", out["data"])


@question("D6", "Which FAQs are waiting for approval?", VALID)
def d6(ask):
    out = ask("list_faqs", status_id="CREATED")
    return ok([r["question"] for r in out["data"]] == [f["question"] for f in FQ if f["status_id"] == "CREATED"], "one FAQ", out["data"])


@question("D7", "Find the FAQ about refunds.", VALID)
def d7(ask):
    out = ask("list_faqs", search="refund")
    return ok(sorted(r["question"] for r in out["data"]) == sorted(f["question"] for f in FQ if "refund" in (f["question"] + f["answer"]).lower()), "Where is my refund?", out["data"])


@question("D8", "What is the answer to the tracking-order FAQ?", PARTIAL)
def d8(ask):
    f = next(f for f in FQ if "track" in f["question"])
    d = ask("get_faq", faq_id=f["faq_id"])["data"]
    return (PARTIAL, "the full answer, with the phone number masked") if d["answer"].startswith("Open Orders") and "9876543210" not in d["answer"] else (WRONG, d["answer"])


@question("D9", "How many FAQs are in each category?", PARTIAL)
def d9(ask):
    got = ask("list_faqs")["note"]["page_totals"]["by_category"]
    want = dict(Counter({"ORDERS": "Orders", "PRODUCTS": "Products", "PAYMENTS": "Payments", "REWARDS": "Rewards"}[f["faq_category_id"]] for f in FQ))
    return (PARTIAL, "right for the page read; there is no FAQ totals route, so a long list needs paging") if got == want else (WRONG, got)


@question("D10", "Which FAQ categories exist?", VALID)
def d10(ask):
    out = ask("list_faq_categories")
    return ok([c["category_name"] for c in out["data"]] == ["Orders", "Products", "Payments", "Rewards"], "4 categories", out["data"])


# =================================== E. what the tools cannot do ===================================
@question("E1", "Publish the pink bollworm advisory.", GAP)
def e1(ask):
    return GAP, "write routes are not exposed to the assistant"


@question("E2", "Who read the paddy pests blog?", GAP)
def e2(ask):
    return GAP, "the backend keeps counts only, not readers"


@question("E3", "Show the comments on the paddy pests blog.", GAP)
def e3(ask):
    return GAP, "comments belong to the Blog module and are not exposed here"


# =================================== running ===================================
def run_all():
    results = []
    for qid, text, want, fn in QUESTIONS:
        ask = Ask()
        verdict, detail = fn(ask)
        results.append((qid, text, want, verdict, detail, ", ".join(dict.fromkeys(ask.calls))))
    return results


@pytest.mark.parametrize("qid,text,want,fn", QUESTIONS, ids=[q[0] for q in QUESTIONS])
def test_question(qid, text, want, fn):
    verdict, detail = fn(Ask())
    assert verdict != WRONG, f"{qid} {text}: the tool answer does not match the data: {detail}"
    assert verdict == want, f"{qid} {text}: expected {want}, got {verdict}: {detail}"


def test_there_is_a_check_for_every_question():
    ids = [q[0] for q in QUESTIONS]
    assert len(ids) == len(set(ids)) == 58
