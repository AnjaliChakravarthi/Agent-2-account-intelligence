"""Single real integration policy: SearXNG is invoked through the MCP adapter in graph/nodes.py."""
from ..config import get_spec


def validate_tool_policy(spec=None):
    spec=spec or get_spec()
    if len(spec.tools.real)>1: raise ValueError("GrowthOS policy allows exactly one real integration")
    if spec.tools.real and spec.tools.real[0].name!="searxng-public-search":
        raise ValueError("Agent 2's sole real integration must be SearXNG public search")
    return True
