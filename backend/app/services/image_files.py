import asyncio
from collections import OrderedDict
from dataclasses import dataclass
from urllib.parse import quote

from app.models import Dataset, DatasetFile, DatasetVersion
from app.repositories.dataset_versions import DatasetVersionRepository
from app.services import tables
from app.services.image_size import HEADER_BYTES, size_of
from app.storage import ObjectStore

IMAGE = "image/"
CACHE_SIZE = 20_000
# What a file of the storage measures never changes (its key is made of its content): kept for every request.
_SIZES: OrderedDict[str, tuple[int, int] | None] = OrderedDict()


@dataclass(frozen=True)
class ImageRef:
    """An image of a dataset as a row of a task: where to fetch it (the API answers with a signed address) and its size
    in pixels, so that a screen can lay it out before it is loaded. The size is None for a file that is not readable."""

    path: str
    url: str
    width: int | None
    height: int | None


@dataclass(frozen=True)
class SignedImage:
    """An image as a preannotator reads it: a signed address of the storage that stops working after a while (it opens
    this file and no other), the path in the dataset, and its size in pixels when it is readable."""

    path: str
    url: str
    content_type: str
    width: int | None
    height: int | None


class ImageFiles:
    """The images of a dataset as the rows of an annotation task: one row per image file of the latest version, in the
    order of their path, in the split their path says (`train` when it says none). The row of an image is its place
    in that list, so the rows keep their place as long as the images do not change."""

    def __init__(self, versions: DatasetVersionRepository, store: ObjectStore) -> None:
        self._versions = versions
        self._store = store

    async def latest(self, dataset: Dataset) -> tuple[DatasetVersion | None, dict[str, list[DatasetFile]]]:
        version = await self._versions.latest(dataset.id)
        if version is None:
            return None, {}
        found: dict[str, list[DatasetFile]] = {}
        for file in sorted(await self._versions.files(version.id), key=lambda f: f.path):
            if file.content_type.startswith(IMAGE):
                found.setdefault(tables.split_of(file.path), []).append(file)
        order = ("train", "validation", "test")
        return version, dict(sorted(found.items(), key=lambda kv: (order.index(kv[0]) if kv[0] in order else 3, kv[0])))

    async def _size(self, file: DatasetFile) -> tuple[int, int] | None:
        if file.storage_key in _SIZES:
            _SIZES.move_to_end(file.storage_key)
            return _SIZES[file.storage_key]
        head = await self._store.get_range(file.storage_key, 0, min(HEADER_BYTES, file.size_bytes))
        size = size_of(head)
        _SIZES[file.storage_key] = size
        if len(_SIZES) > CACHE_SIZE:
            _SIZES.popitem(last=False)
        return size

    async def refs(self, dataset: Dataset, version: DatasetVersion, files: list[DatasetFile]) -> list[ImageRef]:
        sizes = await asyncio.gather(*(self._size(f) for f in files))
        base = f"/api/datasets/{quote(dataset.owner)}/{quote(dataset.name)}/files"
        return [
            ImageRef(f.path, f"{base}/{quote(f.path)}?version={version.number}", *(size or (None, None)))
            for f, size in zip(files, sizes, strict=True)
        ]

    async def signed(self, files: list[DatasetFile], expires_in: int) -> list[SignedImage]:
        """The files, each with an address that opens it for `expires_in` seconds, reached as the browser does."""
        sizes = await asyncio.gather(*(self._size(f) for f in files))
        urls = await asyncio.gather(
            *(self._store.presign_get(f.storage_key, expires_in, f.path.rsplit("/", 1)[-1]) for f in files)
        )
        return [
            SignedImage(f.path, url, f.content_type, *(size or (None, None)))
            for f, url, size in zip(files, urls, sizes, strict=True)
        ]
