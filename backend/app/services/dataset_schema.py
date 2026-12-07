from dataclasses import dataclass, field

from app.models import DatasetColumn, DatasetVersion
from app.models.annotation import VALUE_TYPES
from app.repositories.dataset_versions import DatasetVersionRepository
from app.services.actor import Actor
from app.services.dataset_access import EDITORS, DatasetAccess
from app.services.errors import InvalidSchema, VersionNotFound

MAX_FORMATS = 20
MAX_NULL_TOKENS = 50
MAX_TEXT = 500


@dataclass(frozen=True)
class ColumnEdit:
    """What a person says of a column. The name finds it; its position and its physical type are the files' to say."""

    name: str
    value_type: str = "text"
    formats: tuple[str, ...] = ()
    unit: str | None = None
    description: str = ""
    role: str | None = None
    is_row_key: bool = False


@dataclass(frozen=True)
class Schema:
    version: DatasetVersion
    columns: list[DatasetColumn]
    can_edit: bool
    null_tokens: list[str] = field(default_factory=list)


def _line(value: str | None) -> str | None:
    cleaned = " ".join((value or "").split())
    return cleaned or None


class DatasetSchemaService:
    """The schema of reference of a tabular dataset: what each column of its latest version should hold.

    The files give the names and the physical types. The rest is said by the people who can edit the dataset, and it is
    what tells an annotator what to expect in a column."""

    def __init__(self, access: DatasetAccess, versions: DatasetVersionRepository) -> None:
        self._access = access
        self._versions = versions

    async def _latest(self, dataset_id) -> DatasetVersion:
        version = await self._versions.latest(dataset_id)
        if version is None:
            raise VersionNotFound
        return version

    async def get(self, actor: Actor, owner: str, name: str) -> Schema:
        dataset, role = await self._access.get_readable(actor, owner, name)
        version = await self._latest(dataset.id)
        return Schema(version, await self._versions.columns(version.id), role in EDITORS, list(version.null_tokens))

    async def put(
        self, actor: Actor, owner: str, name: str, edits: list[ColumnEdit], null_tokens: list[str] | None
    ) -> Schema:
        """Says what the columns hold. Only the columns named change; a name the files do not have is refused."""
        dataset = await self._access.get_editable(actor, owner, name)
        version = await self._latest(dataset.id)
        columns = {c.name: c for c in await self._versions.columns(version.id)}
        if len({e.name for e in edits}) != len(edits):
            raise InvalidSchema("A column is described once")
        unknown = [e.name for e in edits if e.name not in columns]
        if unknown:
            raise InvalidSchema(f"The dataset has no column {unknown[0]!r}")
        for edit in edits:
            if edit.value_type not in VALUE_TYPES:
                raise InvalidSchema(f"The type of a value is one of: {', '.join(VALUE_TYPES)}")
            formats = [" ".join(f.split()) for f in edit.formats]
            formats = [f for f in dict.fromkeys(formats) if f]
            if len(formats) > MAX_FORMATS or any(len(f) > MAX_TEXT for f in formats):
                raise InvalidSchema(f"A column has at most {MAX_FORMATS} formats, of {MAX_TEXT} characters at most")
            column = columns[edit.name]
            column.value_type = edit.value_type
            column.formats = formats
            column.unit = _line(edit.unit)
            column.description = edit.description.strip()
            column.role = _line(edit.role)
            column.is_row_key = edit.is_row_key
        keys = [c for c in columns.values() if c.is_row_key]
        if len(keys) > 1:
            raise InvalidSchema("At most one column is the key of the rows")
        if null_tokens is not None:
            tokens = list(dict.fromkeys(null_tokens))
            if len(tokens) > MAX_NULL_TOKENS or any(len(t) > MAX_TEXT for t in tokens):
                raise InvalidSchema(f"At most {MAX_NULL_TOKENS} values count as missing")
            version.null_tokens = tokens
        await self._versions.commit()
        return Schema(version, await self._versions.columns(version.id), True, list(version.null_tokens))
