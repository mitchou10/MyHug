from importlib.metadata import version

from app.main import app
from app.version import VERSION


def test_the_version_is_the_one_of_the_package():
    assert VERSION == version("app-backend")


def test_the_api_documentation_carries_it():
    assert app.version == VERSION
