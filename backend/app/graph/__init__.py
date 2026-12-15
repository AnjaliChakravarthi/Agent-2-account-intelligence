from ..contracts import AgentRequest, AgentResponse, Citation, ResultTable
from .build import build_graph


def run_agent(request: AgentRequest, spec=None) -> AgentResponse:
    final=build_graph().invoke({"query":request.query,"company_name":request.company_name,"company_website":request.company_website})
    citations=[Citation.model_validate(c) for c in final.get("citations",[])]
    docs=final.get("documents",[])
    rows=[[d.get("title",""),d.get("url",""),"Fetched" if d.get("text") else "Fetch failed"] for d in docs]
    table=ResultTable(columns=["Source","URL","Status"],rows=rows) if rows else None
    return AgentResponse(answer_text=final.get("draft",""),citations=citations,confidence=final.get("confidence",0.0),needs_human=final.get("needs_human",False),unresolved_reason=final.get("unresolved_reason"),suggested_next_action="Review the cited source pages and confirm important claims.",table=table,raw={"search_results":final.get("search_results",[]),"documents_fetched":len([d for d in docs if d.get("text")]),"documents_attempted":len(docs)})
