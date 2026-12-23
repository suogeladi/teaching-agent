import pytest
from langchain_core.exceptions import OutputParserException
from pydantic import ValidationError

from examples.day2 import calculate_grade, parser


def test_grade_tool():
    assert calculate_grade.invoke({"usual": 85, "final": 90}) == 88.5
    with pytest.raises(ValidationError):
        calculate_grade.invoke({"usual": 101, "final": 90})


def test_report_parser():
    assert parser.parse('{"total":88.5,"explanation":"加权平均"}').total == 88.5
    with pytest.raises(OutputParserException):
        parser.parse('{"total":88.5}')
