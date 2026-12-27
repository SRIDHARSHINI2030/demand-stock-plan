import pathlib

import pytest

from planner.known import Sales
from planner.reading import read_sales, sort_rows
from tests.future import CLOSED

HERE = pathlib.Path(__file__).parent


def pytest_addoption(parser):
    parser.addoption("--file", default=str(HERE / "tests" / "sample" / "sample.xlsx"), help="sales file to test with, the sample if left out")


@pytest.fixture(scope="session")
def rows(request):
    """The open weeks only. The closed weeks are not even loaded into the tests."""
    rows = sort_rows(read_sales(request.config.getoption("--file")))
    return rows[rows["at"] < CLOSED]


@pytest.fixture(scope="session")
def sales(rows):
    return Sales(rows, CLOSED)
