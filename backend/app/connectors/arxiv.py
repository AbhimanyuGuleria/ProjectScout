"""arXiv Atom API connector: paper search, fetching, and normalization."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import unquote, urlsplit

from app.connectors.base import (
    MAX_TITLE_LENGTH,
    ConnectorError,
    ConnectorHttpClient,
    NormalizedSourceRecord,
    clean_text,
    clip_text,
    input_error,
    normalize_search_query,
    parse_datetime_value,
    payload_error,
    validate_http_url,
    validate_limit,
)
from app.models.enums import SourceName

API_URL = "https://export.arxiv.org/api/query"
SOURCE_HOSTS = frozenset({"arxiv.org", "www.arxiv.org"})

_ARXIV_ID_PATTERN = re.compile(r"^(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(?:v\d+)?$")


def normalize_paper_ids(ids: object) -> list[str]:
    if isinstance(ids, (str, bytes)) or not isinstance(ids, Sequence):
        raise input_error("arXiv ids must be a list of strings.")
    if not ids:
        raise input_error("At least one arXiv ID is required.")
    if len(ids) > 50:
        raise input_error("At most 50 arXiv IDs may be requested at once.")
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_id in ids:
        if not isinstance(raw_id, str):
            raise input_error("arXiv ids must contain only strings.")
        cleaned = raw_id.strip()
        if not _ARXIV_ID_PATTERN.fullmatch(cleaned):
            raise input_error(f"Invalid arXiv ID: {cleaned!r}.")
        if cleaned not in seen:
            seen.add(cleaned)
            normalized.append(cleaned)
    return normalized


def _local_tag(tag: object) -> str:
    if not isinstance(tag, str):
        return ""
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _direct_child(element: ET.Element, local_name: str) -> ET.Element | None:
    for child in element:
        if _local_tag(child.tag) == local_name:
            return child
    return None


def _direct_children(element: ET.Element, local_name: str) -> list[ET.Element]:
    return [child for child in element if _local_tag(child.tag) == local_name]


def _element_text(element: ET.Element | None) -> str | None:
    if element is None:
        return None
    text = "".join(element.itertext())
    return text if text.strip() else None


def _child_text(element: ET.Element, local_name: str) -> str | None:
    return _element_text(_direct_child(element, local_name))


def _parse_optional_timestamp(value: str | None, *, context: str) -> Any:
    if value is None:
        return None
    return parse_datetime_value(value.strip(), context=context)


def _extract_links(entry: ET.Element) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    for raw_link in _direct_children(entry, "link"):
        href = raw_link.get("href")
        if href is None:
            continue
        try:
            safe_href = validate_http_url(
                href,
                field_name="arXiv link href",
                allowed_hosts=SOURCE_HOSTS,
            )
        except ConnectorError:
            continue
        link = {
            "href": safe_href,
            "rel": (raw_link.get("rel") or "").strip(),
            "title": (raw_link.get("title") or "").strip(),
            "type": (raw_link.get("type") or "").strip(),
        }
        links.append({key: value for key, value in link.items() if value})
    return links


def _parse_entry(entry: ET.Element) -> NormalizedSourceRecord:
    id_url = _child_text(entry, "id")
    if id_url is None:
        raise payload_error("arXiv entry is missing an identifier URL.")
    safe_id_url = validate_http_url(
        id_url.strip(),
        field_name="arXiv entry id",
        allowed_hosts=SOURCE_HOSTS,
    )
    parts = urlsplit(safe_id_url)
    marker = "/abs/"
    if marker not in parts.path:
        raise payload_error("arXiv entry identifier URL must contain '/abs/'.")
    raw_id = unquote(parts.path.split(marker, 1)[1]).strip("/")
    if not raw_id or not _ARXIV_ID_PATTERN.fullmatch(raw_id):
        raise payload_error("arXiv entry has an invalid identifier.")
    base_id = re.sub(r"v\d+$", "", raw_id)
    if not base_id or not _ARXIV_ID_PATTERN.fullmatch(base_id):
        raise payload_error("arXiv entry has an invalid identifier.")

    raw_title = _child_text(entry, "title")
    if raw_title is None:
        raise payload_error("arXiv entry is missing a title.")
    title = clean_text(raw_title, collapse=True)
    if not title:
        raise payload_error("arXiv entry has an empty title.")

    raw_summary = _child_text(entry, "summary")
    summary = clean_text(raw_summary, collapse=True) if raw_summary is not None else None
    if summary == "":
        summary = None

    published_raw = _child_text(entry, "published")
    updated_raw = _child_text(entry, "updated")
    published = _parse_optional_timestamp(published_raw, context="arXiv entry 'published'")
    updated = _parse_optional_timestamp(updated_raw, context="arXiv entry 'updated'")

    authors: list[str] = []
    for author in _direct_children(entry, "author"):
        name = _child_text(author, "name")
        if name is not None:
            cleaned_name = clean_text(name, collapse=True)
            if cleaned_name:
                authors.append(cleaned_name)

    categories: list[str] = []
    for category in _direct_children(entry, "category"):
        term = category.get("term")
        if term is not None:
            cleaned_term = term.strip()
            if cleaned_term and cleaned_term not in categories:
                categories.append(cleaned_term)
    primary_element = _direct_child(entry, "primary_category")
    primary_category = (
        primary_element.get("term").strip()  # type: ignore[union-attr]
        if primary_element is not None
        and primary_element.get("term") is not None
        and primary_element.get("term", "").strip()
        else None
    )

    doi_raw = _child_text(entry, "doi")
    journal_ref_raw = _child_text(entry, "journal_ref")
    comment_raw = _child_text(entry, "comment")
    doi = clean_text(doi_raw, collapse=True) if doi_raw is not None else None
    journal_ref = (
        clean_text(journal_ref_raw, collapse=True) if journal_ref_raw is not None else None
    )
    comment = clean_text(comment_raw, collapse=True) if comment_raw is not None else None
    doi = doi or None
    journal_ref = journal_ref or None
    comment = comment or None

    links = _extract_links(entry)
    pdf_url = next(
        (
            link["href"]
            for link in links
            if link.get("title", "").lower() == "pdf" or link.get("type") == "application/pdf"
        ),
        None,
    )
    license_url = next(
        (
            link["href"]
            for link in links
            if link.get("rel", "").lower() == "license"
            or link.get("title", "").lower() == "license"
        ),
        None,
    )

    entry_xml = ET.tostring(entry, encoding="unicode")
    raw_payload: dict[str, Any] = {
        "xml": entry_xml,
        "id": safe_id_url,
        "arxiv_id": raw_id,
        "base_id": base_id,
        "title": raw_title,
        "summary": raw_summary,
        "published": published_raw,
        "updated": updated_raw,
        "authors": authors,
        "primary_category": primary_category,
        "categories": categories,
        "links": links,
        "doi": doi,
        "journal_ref": journal_ref,
        "comment": comment,
    }
    attribution: dict[str, Any] = {
        "provider": "arXiv Atom API",
        "arxiv_id": raw_id,
        "base_id": base_id,
        "authors": authors,
        "primary_category": primary_category,
        "categories": categories,
        "pdf_url": pdf_url,
        "license_url": license_url,
        "doi": doi,
        "journal_ref": journal_ref,
        "comment": comment,
    }
    return NormalizedSourceRecord(
        source=SourceName.ARXIV,
        external_id=base_id,
        source_url=safe_id_url,
        title=clip_text(title, MAX_TITLE_LENGTH),
        summary=summary,
        source_created_at=published,
        source_updated_at=updated,
        published_at=published,
        attribution=attribution,
        raw_payload=raw_payload,
    )


def parse_feed(xml_text: object) -> list[NormalizedSourceRecord]:
    if not isinstance(xml_text, str) or not xml_text.strip():
        raise payload_error("arXiv feed must be a non-empty XML string.")
    try:
        root = ET.fromstring(xml_text)
    except (ET.ParseError, ValueError) as exc:
        raise ConnectorError(
            "CONNECTOR_INVALID_XML",
            "arXiv returned malformed XML.",
        ) from exc
    if _local_tag(root.tag) != "feed":
        raise payload_error("arXiv response is not an Atom feed.")
    entries = _direct_children(root, "entry")
    return [_parse_entry(entry) for entry in entries]


async def request_feed(
    http: ConnectorHttpClient,
    *,
    params: Mapping[str, str | int],
) -> str:
    return await http.get_text(
        API_URL,
        params=params,
        headers={"Accept": "application/atom+xml"},
    )


async def request_papers(http: ConnectorHttpClient, ids: object) -> str:
    clean_ids = normalize_paper_ids(ids)
    return await request_feed(
        http,
        params={"id_list": ",".join(clean_ids), "max_results": len(clean_ids)},
    )


async def fetch_papers(http: ConnectorHttpClient, ids: object) -> list[NormalizedSourceRecord]:
    return parse_feed(await request_papers(http, ids))


_ARXIV_FILLER_WORDS = frozenset(
    {
        "a", "am", "an", "and", "are", "as", "at", "based", "beginner", "best",
        "build", "can", "class", "cool", "course", "create", "cse", "ece",
        "engineering", "final", "find", "first", "for", "fourth", "from", "good",
        "great", "help", "how", "i", "idea", "ideas", "in", "intermediate", "into",
        "is", "it", "just", "like", "looking", "make", "me", "my", "need", "new",
        "of", "on", "or", "our", "please", "project", "projects", "related",
        "second", "sem", "semester", "show", "simple", "some", "something",
        "student", "students", "study", "subject", "suggest", "that", "the",
        "third", "this", "to", "topic", "unique", "uniques", "using", "want",
        "with", "would", "year",
    }
)

_ARXIV_TERM_EXPANSIONS: dict[str, str] = {
    "ai": "artificial intelligence",
    "ml": "machine learning",
    "aiml": "machine learning",
    "dl": "deep learning",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "mahine": "machine",
}


def build_arxiv_search_query(query: str) -> str:
    """Build a clean, high-recall arXiv Atom search_query expression."""
    cleaned = query.replace("/", " ").replace("-", " ")
    raw_tokens = re.findall(r"[A-Za-z0-9]{2,}", cleaned.casefold())
    terms: list[str] = []
    seen: set[str] = set()
    for token in raw_tokens:
        if token in _ARXIV_FILLER_WORDS:
            continue
        expanded = _ARXIV_TERM_EXPANSIONS.get(token, token)
        if expanded in seen:
            continue
        seen.add(expanded)
        terms.append(expanded)
    if not terms:
        return f"all:{normalize_search_query(query)}"
    selected = terms[:4]
    clauses = [f'all:"{term}"' if " " in term else f"all:{term}" for term in selected]
    joiner = " AND " if len(clauses) <= 2 else " OR "
    return joiner.join(clauses)


async def request_search(
    http: ConnectorHttpClient,
    query: str,
    *,
    limit: int = 10,
    smart_query: bool = False,
) -> str:
    normalized_query = (
        build_arxiv_search_query(query)
        if smart_query
        else f"all:{normalize_search_query(query)}"
    )
    clean_limit = validate_limit(limit)
    return await request_feed(
        http,
        params={
            "search_query": normalized_query,
            "start": 0,
            "max_results": clean_limit,
            "sortBy": "relevance",
            "sortOrder": "descending",
        },
    )


async def search_papers(
    http: ConnectorHttpClient,
    query: str,
    *,
    limit: int = 10,
) -> list[NormalizedSourceRecord]:
    clean_limit = validate_limit(limit)
    feed = await request_search(http, query, limit=clean_limit)
    return parse_feed(feed)[:clean_limit]
