from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import AgentState


def build_graph():
    graph=StateGraph(AgentState)
    graph.add_node("guard",nodes.guard_input)
    graph.add_node("search",nodes.search_public_sources)
    graph.add_node("fetch",nodes.fetch_sources)
    graph.add_node("report",nodes.compile_report)
    graph.add_edge(START,"guard")
    graph.add_conditional_edges("guard",lambda s: END if s.get("needs_human") else "search")
    graph.add_edge("search","fetch"); graph.add_edge("fetch","report"); graph.add_edge("report",END)
    return graph.compile()
