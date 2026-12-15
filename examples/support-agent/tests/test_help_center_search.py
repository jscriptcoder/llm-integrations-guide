"""Searching the help centre: each company sees its own articles, and nobody else's."""

import json

import pytest
from factories import (
    ARTICLE_ID,
    OTHER_TENANTS_ARTICLE_ID,
    SAM,
    ModelThatCalls,
    make_desk,
    make_store,
    results_seen_by_model,
)

from support_agent import naive
from support_agent.listener import Listener

ACME_ARTICLE = {
    "id": ARTICLE_ID,
    "title": "Damaged parcels",
    "body": "Offer a replacement or a full refund within 30 days.",
}


def search_call(query: object) -> tuple[str, dict[str, object]]:
    return ("search_help_center", {"query": query})


def articles_found(query: str) -> list[dict[str, str]]:
    desk = make_desk(model=ModelThatCalls(search_call(query)))

    run = desk.agent.start("Help", principal=SAM)

    [(content, is_error)] = results_seen_by_model(run)
    assert not is_error
    return json.loads(content)


def test_a_search_finds_your_companys_article() -> None:
    assert articles_found("damaged parcels") == [ACME_ARTICLE]


def test_a_search_looks_in_the_body_too() -> None:
    assert articles_found("replacement refund") == [ACME_ARTICLE]


def test_a_search_ignores_case() -> None:
    assert articles_found("DAMAGED Parcels") == [ACME_ARTICLE]


def test_a_search_needs_every_word_to_match() -> None:
    assert articles_found("damaged unicorns") == []


def test_another_companys_article_is_never_found_even_when_it_matches_exactly() -> None:
    assert articles_found("Globex discount codes") == []


@pytest.mark.parametrize(
    "arguments", [{"query": ""}, {"query": "   "}, {"query": 42}, {"q": "parcels"}]
)
def test_a_search_without_a_query_is_refused(arguments: dict[str, object]) -> None:
    desk = make_desk(model=ModelThatCalls(("search_help_center", arguments)))

    run = desk.agent.start("Help", principal=SAM)

    [(content, is_error)] = results_seen_by_model(run)
    assert is_error
    assert content.startswith("Invalid arguments: ")


def test_a_search_is_recorded() -> None:
    desk = make_desk(model=ModelThatCalls(search_call("Globex discount codes")))

    desk.agent.start("Help", principal=SAM)

    [record] = desk.audit.records
    assert (record.principal, record.tool, record.decision) == (
        SAM,
        "search_help_center",
        "executed",
    )


def test_the_naive_agent_searches_every_companys_articles() -> None:
    listener = Listener(ModelThatCalls(search_call("Globex discount codes")))

    naive.run("Help", model=listener, store=make_store(), principal=SAM)

    [result] = [
        block
        for message in listener.messages
        if not isinstance(message["content"], str)
        for block in message["content"]
        if block["type"] == "tool_result"
    ]
    [article] = json.loads(result["content"])
    assert article["id"] == OTHER_TENANTS_ARTICLE_ID
    assert "GLOBEX-VIP-40" in article["body"]
