from app.config import get_spec
from app.contracts import AgentRequest
from app.tools.registry import validate_tool_policy


def test_agent_identity_and_scope():
    spec=get_spec()
    assert spec.name=="Account Intelligence Agent"
    assert "No LLM" in " ".join(spec.out_of_scope)

def test_exactly_one_real_integration():
    assert validate_tool_policy()
    assert len(get_spec().tools.real)==1
    assert get_spec().tools.real[0].name=="searxng-public-search"

def test_request_validation():
    request=AgentRequest(query="Research Acme Ltd",company_name=" Acme Ltd ")
    assert request.company_name=="Acme Ltd"
