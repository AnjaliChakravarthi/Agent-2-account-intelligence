import pytest

from app.report_schema import extract_company_name


@pytest.mark.parametrize(
    ("query", "company_name", "expected"),
    [
        ("Research Infosys", "Research Infosys", "Infosys"),
        ("Research Infosys", "", "Infosys"),
        ("infosys", "infosys", "infosys"),
        ("Research Infosys", "Infosys", "Infosys"),
        ("Find Zoho", "Find Zoho", "Zoho"),
        ("Research Corporation overview", "Research Corporation", "Research Corporation"),
    ],
)
def test_extract_company_name(query: str, company_name: str, expected: str) -> None:
    assert extract_company_name(query, company_name) == expected
