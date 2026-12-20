"""Tavily web search tool with fallback handling for the Content Agent.

Tool Purpose & Justification (Assignment 2 - Task C2):
- Searches the web for up-to-date educational articles, tutorials, and revision notes
  matching the topics in the student's study plan.
- Required because the LLM's static training data may lack recent references or specific
  resource links, and students need curated external reading material.
- Includes a graceful fallback when search results are empty or the API fails.
"""

from typing import Any
from tavily import TavilyClient
from backend.config import config


def search_study_resources(query: str, max_results: int = 3) -> dict[str, Any]:
    """Search for educational articles using Tavily, with a structured fallback on failure."""
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        return {
            "ok": False,
            "used_fallback": True,
            "results": [],
            "error": "Empty search query provided.",
        }

    if not config.tavily_api_key:
        return {
            "ok": False,
            "used_fallback": True,
            "results": [
                {
                    "title": f"Fallback Study Guide: {cleaned_query}",
                    "url": "",
                    "content": (
                        f"Tavily API key is not configured. Using local/LLM knowledge "
                        f"for '{cleaned_query}'."
                    ),
                }
            ],
            "error": "TAVILY_API_KEY is missing.",
        }

    try:
        client = TavilyClient(api_key=config.tavily_api_key)
        response = client.search(
            query=f"{cleaned_query} tutorial study notes",
            search_depth="basic",
            max_results=max_results,
        )
        raw_results = response.get("results", [])
        if not raw_results:
            return {
                "ok": False,
                "used_fallback": True,
                "results": [
                    {
                        "title": f"Fallback Summary: {cleaned_query}",
                        "url": "",
                        "content": f"No external web results found for '{cleaned_query}'.",
                    }
                ],
                "error": "Empty search results returned by Tavily.",
            }

        formatted = [
            {
                "title": item.get("title", "Untitled Resource"),
                "url": item.get("url", ""),
                "content": item.get("content", "")[:600],
            }
            for item in raw_results
        ]
        return {
            "ok": True,
            "used_fallback": False,
            "results": formatted,
            "error": "",
        }
    except Exception as exc:
        return {
            "ok": False,
            "used_fallback": True,
            "results": [
                {
                    "title": f"Fallback Study Guide: {cleaned_query}",
                    "url": "",
                    "content": (
                        f"Web search temporarily unavailable ({exc}). "
                        f"Falling back to stored notes and LLM synthesis."
                    ),
                }
            ],
            "error": str(exc),
        }
