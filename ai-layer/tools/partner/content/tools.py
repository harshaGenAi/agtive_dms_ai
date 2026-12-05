"""Content management (PRT020): admin_service/routers/content_routers.py and faq_routers.py.

The read routes are open to any logged-in user. A Partner Admin sees their OWN content in any status (with the full field
set); every other role only gets PUBLISHED, active content. The tools keep what a question needs and add worked-out
figures (see content_metrics.py); links to images, videos and files, internal ids and per-reader flags are dropped.

Not exposed: create, update, delete, publish, availability and document-delete (writes), the upload routes (binary
writes), the comments and engagements routes (social data that belongs to the Blog module), /content/saved and the FAQ
write routes.
"""
import json
from typing import Any

from langchain_core.runnables import RunnableConfig

from tools._base import Choice, DateFrom, DateTo, Limit, Required, Skip, SortDir, Text, _fail, call, package_result, partner_tool
from tools.partner.orders import metrics as om
from tools.partner.content.metrics import (CONTENT_CATEGORY_FIELDS, CONTENT_LANGUAGE_FIELDS, CONTENT_SCAN_FIELDS, CONTENT_SEGMENT_FIELDS,
                              FAQ_CATEGORY_FIELDS, PARTNER_CONTENT_DETAIL_FIELDS, PARTNER_CONTENT_LIST_FIELDS,
                              PARTNER_FAQ_DETAIL_FIELDS, PARTNER_FAQ_LIST_FIELDS, add_content_detail_figures,
                              add_content_list_figures, add_lookup_figures, compare_content, make_faq_detail_figures,
                              make_faq_list_figures, summarise_content)
from tools.partner.orders.scan import scan_orders

# Rows a list tool asks for when the model gives no limit. The backend's own default is 50.
DEFAULT_PAGE = 25


async def _options(config: RunnableConfig, path: str) -> list[dict[str, Any]]:
    """A lookup route's rows, or an empty list when it could not be read."""
    body = json.loads((await call(config, path))[0])
    data = body.get("data") if body.get("ok") else None
    return [o for o in data if isinstance(o, dict)] if isinstance(data, list) else []


def _pick(options: list[dict[str, Any]], id_key: str, name_key: str, text: str | None, what: str) -> tuple[str | None, str | None]:
    """(id, problem) for a name or an id from the model. A name matches whole or in part, without regard to case."""
    if not text:
        return None, None
    if not options:
        return text, None
    needle = text.strip().lower()
    exact = [o for o in options if str(o.get(id_key)).lower() == needle or str(o.get(name_key)).lower() == needle]
    near = exact or [o for o in options if needle in str(o.get(name_key)).lower()]
    if len(near) == 1:
        return str(near[0][id_key]), None
    names = ", ".join(str(o.get(name_key)) for o in options)
    return None, f"'{text}' is not {'one of' if near else 'in'} the {what}: {names}"


@partner_tool(module="PRT020")
async def list_content(
    config: RunnableConfig,
    content_type_id: Text("Content type id: BLOG, ARTICLE, VIDEO, ADVISORY or ANNOUNCE") = None,
    search: Text("Title text") = None,
    category: Text("Content category by name, from list_content_categories") = None,
    language: Text("Content language by name, for example Hindi") = None,
    status_id: Text("Status id, for example PUBLISHED or CREATED; only a Partner Admin's own content has a status other than published") = None,
    category_id: Text("Content category id, as an alternative to category") = None,
    language_id: Text("Language id, as an alternative to language") = None,
    crop_id: Text("Tagged crop id") = None,
    zone_id: Text("Tagged state id; comma-separate several to match any of them") = None,
    sort_by: Choice("Sort column", "title", "status_id", "content_type_id", "published_at", "view_count", "created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of blogs, articles, videos, advisories and announcements the partner can see: title, type, short description,
    language, author, status, views, likes, shares, downloads, comments, dates and worked-out figures (category_name,
    tag_names, crop_names, days_since_published, days_to_expiry, is_expired, likes_per_100_views, engagement). 25 a page unless
    you pass a limit (at most 100, with the total). Sort by view_count for "most viewed". The note has page_totals for this
    page only. Use for "show our latest advisories", "videos in Hindi" or "most viewed blogs". For totals over all content use
    get_content_totals; to read one item use get_content_item."""
    cat, problem = _pick(await _options(config, "/content/categories") if category else [], "category_id", "name", category, "categories")
    if problem:
        return _fail(problem, {})
    lang, problem = _pick(await _options(config, "/content/languages") if language else [], "language_id", "name", language, "languages")
    if problem:
        return _fail(problem, {})
    return await call(config, "/content/", dict(
        content_type_id=content_type_id, search=search, status_id=status_id, category_id=cat or category_id,
        language_id=lang or language_id, crop_id=crop_id, zone_id=zone_id, sort_by=sort_by, sort_dir=sort_dir,
        skip=skip, limit=limit or DEFAULT_PAGE), fields=PARTNER_CONTENT_LIST_FIELDS, enrich=add_content_list_figures)


@partner_tool(module="PRT020")
async def get_content_item(config: RunnableConfig, content_id: Required("Content id (UUID) as shown in list_content")):
    """One content item (blog, article, video, advisory or announcement): title, description (cut to 2,000 characters),
    language, author, status, reach numbers, dates, key takeaway and reading time, video length, overview rows, the FAQs
    inside it and the names and sizes of attached documents, with worked-out figures. Links to images, videos and files are
    not returned. Use to read or summarise one item. Needs the content id from list_content."""
    return await call(config, "/content/{content_id}", dict(content_id=content_id), fields=PARTNER_CONTENT_DETAIL_FIELDS,
                      enrich=add_content_detail_figures, record=True)


@partner_tool(module="PRT020")
async def list_content_categories(config: RunnableConfig):
    """The content categories with id and name, and the count. list_content takes a category by name, so you rarely need this;
    use it to see which categories exist. Not for the content itself; use list_content."""
    return await call(config, "/content/categories", fields=CONTENT_CATEGORY_FIELDS, enrich=add_lookup_figures)


@partner_tool(module="PRT020")
async def list_content_languages(config: RunnableConfig):
    """The content languages with id and name, and the count. list_content takes a language by name, so you rarely need this;
    use it to see which languages exist. Not for the content itself; use list_content."""
    return await call(config, "/content/languages", fields=CONTENT_LANGUAGE_FIELDS, enrich=add_lookup_figures)


@partner_tool(module="PRT020")
async def list_content_segments(config: RunnableConfig):
    """The audience segments that content can be targeted at, with id and name, and the count. Use for "which audience groups
    can content target". Not for the content itself; use list_content."""
    return await call(config, "/content/segments", fields=CONTENT_SEGMENT_FIELDS, enrich=add_lookup_figures)


@partner_tool(module="PRT020")
async def get_content_totals(
    config: RunnableConfig,
    content_type_id: Text("Only this type: BLOG, ARTICLE, VIDEO, ADVISORY or ANNOUNCE") = None,
    category: Text("Only this category, by name") = None,
    language: Text("Only this language, by name") = None,
    status_id: Text("Only this status id") = None,
    date_from: DateFrom = None,
    date_to: DateTo = None,
    compare_from: Text("Start of an earlier period to compare with, YYYY-MM-DD") = None,
    compare_to: Text("End of that earlier period, YYYY-MM-DD") = None,
):
    """Totals over ALL the content the partner can see, not one page: how many items, how many expired or expiring in 30 days,
    views, likes, shares, downloads and comments, average views per item, likes per 100 views, counts and views by type, status,
    category and language, items per month, the 5 most and least viewed, the top tags and how many were never viewed. The
    dates are the day an item was published (or created when unpublished). Give compare_from and compare_to for an earlier
    period and the change. Use for "how many blogs do we have", "total views on videos", "most viewed advisory" or "content
    published each month". If the note says scan.complete is false the figures are partial."""
    if bool(compare_from) != bool(compare_to):
        return _fail("Give both compare_from and compare_to, or neither.", {})
    cat, problem = _pick(await _options(config, "/content/categories") if category else [], "category_id", "name", category, "categories")
    if problem:
        return _fail(problem, {})
    lang, problem = _pick(await _options(config, "/content/languages") if language else [], "language_id", "name", language, "languages")
    if problem:
        return _fail(problem, {})
    scan, failure = await scan_orders(config, "/content/", dict(content_type_id=content_type_id, status_id=status_id, category_id=cat,
                                                                language_id=lang), fields=CONTENT_SCAN_FIELDS)
    if failure:
        return failure

    def within(start: str | None, end: str | None) -> list[dict[str, Any]]:
        out = []
        for r in scan.rows:
            day = om._day(r.get("published_at")) or om._day(r.get("created_at"))
            if (not start or (day and day.isoformat() >= start)) and (not end or (day and day.isoformat() <= end)):
                out.append(dict(r))
        return out

    today = om._today()
    data: dict[str, Any] = {"scope": {k: v for k, v in dict(content_type_id=content_type_id, category=category, language=language,
                                                             status_id=status_id, date_from=date_from, date_to=date_to).items() if v},
                            **summarise_content(within(date_from, date_to), today)}
    if compare_from:
        data["compare"] = {"earlier_period": {"date_from": compare_from, "date_to": compare_to},
                           **compare_content(data, summarise_content(within(compare_from, compare_to), today))}
    return package_result({"data": data}, scan.source, record=True, note=scan.note())


@partner_tool(module="PRT020")
async def list_faqs(
    config: RunnableConfig,
    search: Text("Text in the question or answer") = None,
    faq_category: Text("FAQ category by name, for example Orders, Products, Payments, Rewards") = None,
    language_id: Text("Language id") = None,
    crop_id: Text("Crop id") = None,
    zone_id: Text("State id") = None,
    status_id: Text("Status id, for example CREATED for FAQs waiting for approval; only a Partner Admin's own FAQs have one") = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """One page of FAQs (question and answer) the partner can see: category, language, crop, state, status, who created it,
    date published, and the length of the answer. The answer is cut to 300 characters in a list (text_shortened says so): use
    get_faq for the whole answer. 25 a page unless you pass a limit (at most 100, with the total). Use for "what FAQs do we
    have on payments" or "FAQs waiting for approval". For the categories use list_faq_categories."""
    options = await _options(config, "/content/faq-categories")
    cat, problem = _pick(options, "category_id", "category_name", faq_category, "FAQ categories")
    if problem:
        return _fail(problem, {})
    names = {str(o.get("category_id")): str(o.get("category_name")) for o in options}
    return await call(config, "/content/faqs", dict(search=search, faq_category_id=cat, language_id=language_id, crop_id=crop_id,
                                                    zone_id=zone_id, status_id=status_id, skip=skip, limit=limit or DEFAULT_PAGE),
                      fields=PARTNER_FAQ_LIST_FIELDS, enrich=make_faq_list_figures(names))


@partner_tool(module="PRT020")
async def get_faq(config: RunnableConfig, faq_id: Required("FAQ id (UUID) as shown in list_faqs")):
    """One FAQ with its full question and answer (cut to 1,000 characters), category, language, status and publish date.
    Needs the faq id from list_faqs."""
    names = {str(o.get("category_id")): str(o.get("category_name")) for o in await _options(config, "/content/faq-categories")}
    return await call(config, "/content/faqs/{faq_id}", dict(faq_id=faq_id), fields=PARTNER_FAQ_DETAIL_FIELDS,
                      enrich=make_faq_detail_figures(names), record=True)


@partner_tool(module="PRT020")
async def list_faq_categories(config: RunnableConfig):
    """The FAQ categories (Orders, Products, Payments, Rewards) with id and name, and the count. list_faqs takes a category by
    name, so you rarely need this. Not for the FAQs themselves; use list_faqs."""
    return await call(config, "/content/faq-categories", fields=FAQ_CATEGORY_FIELDS, enrich=add_lookup_figures)
