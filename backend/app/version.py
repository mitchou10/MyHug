from importlib.metadata import PackageNotFoundError, version


def _installed_version() -> str:
    # The version of pyproject.toml (release-please bumps it). Not installed as a package (local dev stage): unknown.
    try:
        return version("app-backend")
    except PackageNotFoundError:
        return "unknown"


VERSION = _installed_version()
