"""
JARVIS 2.0 — Web Search & Research
DuckDuckGo search with rich summaries for research tasks.
"""

from ddgs import DDGS


def web_search(query: str, max_results: int = 5, snippet_len: int = 300) -> str:
    """Search the web and return a formatted summary."""
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return "No results found."
        lines = []
        for i, r in enumerate(results, 1):
            lines.append(f"**{i}. {r['title']}**")
            lines.append(r['body'][:snippet_len])
            if r.get('href'):
                lines.append(f"Source: {r['href']}")
            lines.append("")
        return "\n".join(lines)
    except Exception as e:
        return f"Search failed: {e}"


def deep_research(topic: str) -> str:
    """
    Do a deeper research on a topic by running multiple searches
    and combining the results into a comprehensive report.
    """
    queries = [
        topic,
        f"{topic} overview",
        f"{topic} latest news 2025",
        f"{topic} key facts",
    ]
    all_results = []
    seen_titles = set()

    for q in queries:
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(q, max_results=3))
            for r in results:
                if r['title'] not in seen_titles:
                    seen_titles.add(r['title'])
                    all_results.append(r)
        except Exception:
            continue

    if not all_results:
        return "Could not find information on this topic."

    lines = [f"# Research Report: {topic.title()}", ""]
    for r in all_results[:8]:
        lines.append(f"## {r['title']}")
        lines.append(r['body'][:500])
        if r.get('href'):
            lines.append(f"*Source: {r['href']}*")
        lines.append("")

    return "\n".join(lines)


def get_news(category: str = "India") -> str:
    """Fetch latest news headlines."""
    query = f"latest news {category} today 2025"
    return web_search(query, max_results=5, snippet_len=200)
