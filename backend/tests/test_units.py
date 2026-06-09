"""Offline tests for ingestion cleaning, config validation, and agent helpers.

No API key required. Verifies the glue logic around the LLM, which is where bugs
hide, without spending tokens.
"""

import os

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent import extract_tools_used, format_context
from ingest import clean_text


# --- ingestion cleaning ----------------------------------------------------
def test_clean_text_collapses_blank_lines_and_spaces():
    raw = "Hello   world\n\n\n\nnext   line"
    assert clean_text(raw) == "Hello world\n\nnext line"


def test_clean_text_dehyphenates_pdf_linewraps():
    raw = "regis-\ntration is required"
    assert clean_text(raw) == "registration is required"


# --- agent helpers ---------------------------------------------------------
def test_format_context_handles_empty():
    assert "no relevant" in format_context([]).lower()


def test_format_context_tags_sources():
    docs = [{"source": "housing_market.md", "content": "rents are high", "topic": "housing"}]
    out = format_context(docs)
    assert "[housing_market.md]" in out and "rents are high" in out


def test_extract_tools_used_dedupes_and_sorts():
    msgs = [
        HumanMessage(content="hi"),
        AIMessage(content="", tool_calls=[
            {"name": "calculate_net_salary", "args": {}, "id": "1"},
            {"name": "estimate_monthly_budget", "args": {}, "id": "2"},
        ]),
        AIMessage(content="", tool_calls=[
            {"name": "calculate_net_salary", "args": {}, "id": "3"},
        ]),
    ]
    assert extract_tools_used(msgs) == ["calculate_net_salary", "estimate_monthly_budget"]


def test_extract_tools_used_empty_when_no_calls():
    assert extract_tools_used([AIMessage(content="just text")]) == []


# --- config validation -----------------------------------------------------
def test_settings_requires_api_key(monkeypatch):
    from config import Settings

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    # Point at a non-existent env file so a real .env can't satisfy the field.
    with pytest.raises(Exception):
        Settings(_env_file=None)


def test_settings_rejects_out_of_range_temperature(monkeypatch):
    from config import Settings

    with pytest.raises(Exception):
        Settings(openrouter_api_key="x", temperature=5.0, _env_file=None)


def test_voice_enabled_follows_openai_key():
    from config import Settings

    no_voice = Settings(openrouter_api_key="x", openai_api_key="", _env_file=None)
    voice = Settings(openrouter_api_key="x", openai_api_key="sk-test", _env_file=None)
    assert no_voice.voice_enabled is False
    assert voice.voice_enabled is True


# --- tool wrapper output (LangChain @tool .invoke) -------------------------
def test_calculate_net_salary_tool_renders_string():
    from tools import calculate_net_salary

    out = calculate_net_salary.invoke({"gross_annual": 60000, "has_30_ruling": True})
    assert "Net" in out and "month" in out


def test_estimate_budget_tool_renders_total():
    from tools import estimate_monthly_budget

    out = estimate_monthly_budget.invoke(
        {"rent": 1500, "household_size": 1, "lifestyle": "comfortable"}
    )
    assert "Total" in out
