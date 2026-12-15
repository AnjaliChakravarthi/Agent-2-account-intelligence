"""MCP server exposing SearXNG public search as the project's one real integration."""
import os

import httpx
from mcp.server.fastmcp import FastMCP

mcp=FastMCP("alphahelion-searxng-public-search")
@mcp.tool()
def search_web(query: str, max_results: int = 8) -> list[dict]:
    """Search public webpages through SearXNG; returns title, URL and snippet."""
    base=os.getenv("SEARXNG_BASE_URL","http://localhost:8080").rstrip("/")
    timeout=float(os.getenv("SEARXNG_TIMEOUT_SECONDS","20"))
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        response=client.get(f"{base}/search",params={"q":query,"format":"json","language":"en"})
        response.raise_for_status(); data=response.json()
    rows=[]
    for item in data.get("results",[])[:max(1,min(max_results,20))]:
        url=item.get("url","")
        if url.startswith(("http://","https://")):
            rows.append({"title":item.get("title") or url,"url":url,"snippet":item.get("content","")})
    return rows
if __name__ == "__main__": mcp.run()
