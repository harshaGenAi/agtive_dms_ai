"""Content management (PRT020): admin_service/routers/content_routers.py.

The read routes are open to any logged-in user and non-admins only ever get PUBLISHED, active
content (content_service shapes it), so they are safe to expose.

Not exposed: create, update, delete, publish, availability and document-delete (writes), the
upload-image/video/document routes (binary writes), and the comments / engagements routes
(per-content social data and saved-by-user lists that belong to the Blog module, not PRT020).
"""
from langchain_core.runnables import RunnableConfig

from .._base import Choice, Limit, Required, Skip, SortDir, Text, call, partner_tool


@partner_tool(module="PRT020")
async def list_content(
    config: RunnableConfig,
    content_type_id: Text("Content type id: BLOG, ARTICLE, VIDEO, ADVISORY or ANNOUNCE") = None,
    search: Text("Title text") = None,
    category_id: Text("Content category id, from list_content_categories") = None,
    language_id: Text("Language id, from list_content_languages") = None,
    crop_id: Text("Tagged crop id") = None,
    zone_id: Text("Tagged state id; comma-separate several to match any of them") = None,
    sort_by: Choice("Sort column", "title", "content_type_id", "published_at", "view_count", "created_at") = None,
    sort_dir: SortDir = None,
    skip: Skip = None,
    limit: Limit = None,
):
    """List published blogs, news, articles, advisory material and training videos the partner can
    see, by type, category, language, crop, region or title text."""
    return await call(config, "/content/", locals())


@partner_tool(module="PRT020")
async def get_content_item(config: RunnableConfig, content_id: Required("Content id (UUID) as shown in list_content")):
    """Full detail of one published content item (blog, article, video, advisory). Needs the content
    id from list_content."""
    return await call(config, "/content/{content_id}", locals())


@partner_tool(module="PRT020")
async def list_content_categories(config: RunnableConfig):
    """The content categories (id and name) used to filter list_content. Call before filtering by category."""
    return await call(config, "/content/categories")


@partner_tool(module="PRT020")
async def list_content_languages(config: RunnableConfig):
    """The content languages (id and name) used to filter list_content. Call before filtering by language."""
    return await call(config, "/content/languages")


@partner_tool(module="PRT020")
async def list_content_segments(config: RunnableConfig):
    """The audience segments that content can be targeted at (id and name)."""
    return await call(config, "/content/segments")
