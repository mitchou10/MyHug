import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import ColumnElement, String, case, cast, delete, exists, func, or_, select, true, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.models import (
    Dataset,
    DatasetMember,
    Model,
    ModelEndpoint,
    ModelEvaluation,
    ModelFile,
    ModelLike,
    ModelMember,
    ModelRuntime,
    ModelVersion,
    ModelVersionDataset,
)
from app.repositories.base import Repository

Sort = Literal["downloads", "likes", "updated"]


@dataclass(frozen=True)
class ModelRow:
    """A model as the list shows it, with whether the person who asks likes it."""

    model: Model
    liked: bool
    # The datasets it was trained on that the person may know of (worked out from its versions).
    trained_on: list[str] = field(default_factory=list)
    # Whether a runtime of it is there, and the numbers of the versions the runtimes that are there serve.
    online: bool = False
    served: list[int] = field(default_factory=list)
    # Whether it has any runtime, there or not: a model with none says nothing of being offline.
    has_runtimes: bool = False


def runtime_online(seconds: int) -> ColumnElement[bool]:
    """A runtime of the model is there: it did not leave, and gave a sign of life not longer ago than `seconds`."""
    return exists().where(
        ModelRuntime.model_id == Model.id,
        ModelRuntime.left_at.is_(None),
        ModelRuntime.last_seen_at >= func.now() - func.make_interval(0, 0, 0, 0, 0, 0, seconds),
    )


def _like_pattern(text: str) -> str:
    """What to look for in a search, with the characters that mean something to LIKE taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def visible_to(user_id: str, is_admin: bool) -> ColumnElement[bool]:
    """The models a person may see: the public ones, their own, those they were given access to. Admins see all."""
    if is_admin:
        return true()
    member = exists().where(ModelMember.model_id == Model.id, ModelMember.user_id == user_id)
    return or_(Model.visibility == "public", Model.created_by == user_id, member)


def link_readable(user_id: str, is_admin: bool) -> ColumnElement[bool]:
    """Whether a person may know of the dataset a version was trained on: they can read it now, or it is gone and was
    not private. A private dataset is only ever a "private dataset" to anybody else."""
    if is_admin:
        return true()
    member = exists().where(DatasetMember.dataset_id == Dataset.id, DatasetMember.user_id == user_id)
    readable = or_(Dataset.visibility == "public", Dataset.created_by == user_id, member)
    return case((ModelVersionDataset.dataset_id.is_(None), ModelVersionDataset.private.is_(False)), else_=readable)


@dataclass(frozen=True)
class LinkRow:
    """A dataset a version was trained on, and whether the person who asks may know which one."""

    link: ModelVersionDataset
    visible: bool


class ModelRepository(Repository):
    async def with_runtimes(self, model_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        """The models, among these, that have a runtime (one that left stays listed, offline)."""
        if not model_ids:
            return set()
        found = await self._db.execute(select(ModelRuntime.model_id).where(ModelRuntime.model_id.in_(model_ids)))
        return set(found.scalars())

    async def presence(self, model_ids: list[uuid.UUID], seconds: int) -> dict[uuid.UUID, list[int]]:
        """For each model that has a runtime that is there, the numbers of the versions those runtimes serve (`latest`
        worked out, a version that is gone left out). A model with none is not in the answer."""
        if not model_ids:
            return {}
        runtimes = await self._db.execute(
            select(ModelRuntime.model_id, ModelRuntime.versions).where(
                ModelRuntime.model_id.in_(model_ids),
                ModelRuntime.left_at.is_(None),
                ModelRuntime.last_seen_at >= func.now() - func.make_interval(0, 0, 0, 0, 0, 0, seconds),
            )
        )
        found = runtimes.all()
        if not found:
            return {}
        numbers: dict[uuid.UUID, set[int]] = {}
        listed = await self._db.execute(
            select(ModelVersion.model_id, ModelVersion.number).where(ModelVersion.model_id.in_({m for m, _ in found}))
        )
        for model_id, number in listed.all():
            numbers.setdefault(model_id, set()).add(number)
        out: dict[uuid.UUID, set[int]] = {}
        for model_id, refs in found:
            have = numbers.get(model_id, set())
            serves = {max(have, default=None) if ref == "latest" else ref for ref in refs}
            out.setdefault(model_id, set()).update(n for n in serves if isinstance(n, int) and n in have)
        return {model_id: sorted(served) for model_id, served in out.items()}

    async def headlines_of(self, version_ids: list[uuid.UUID]) -> dict[uuid.UUID, ModelEvaluation]:
        """The evaluation that holds the headline of each version that has one."""
        if not version_ids:
            return {}
        result = await self._db.execute(
            select(ModelEvaluation).where(
                ModelEvaluation.version_id.in_(version_ids), ModelEvaluation.headline.is_not(None)
            )
        )
        return {e.version_id: e for e in result.scalars()}

    async def links_of(
        self, version_ids: list[uuid.UUID], user_id: str, is_admin: bool
    ) -> dict[uuid.UUID, list[LinkRow]]:
        """The datasets of each version, in the order they were linked."""
        if not version_ids:
            return {}
        rows = await self._db.execute(
            select(ModelVersionDataset, link_readable(user_id, is_admin))
            .outerjoin(Dataset, Dataset.id == ModelVersionDataset.dataset_id)
            .where(ModelVersionDataset.version_id.in_(version_ids))
            .order_by(ModelVersionDataset.created_at, ModelVersionDataset.address)
        )
        out: dict[uuid.UUID, list[LinkRow]] = {}
        for link, visible in rows.all():
            out.setdefault(link.version_id, []).append(LinkRow(link, bool(visible)))
        return out

    async def trained_on(self, model_ids: list[uuid.UUID], user_id: str, is_admin: bool) -> dict[uuid.UUID, list[str]]:
        """The datasets that the person may know of, that any version of each model was trained on."""
        if not model_ids:
            return {}
        rows = await self._db.execute(
            select(ModelVersion.model_id, ModelVersionDataset.address)
            .join(ModelVersionDataset, ModelVersionDataset.version_id == ModelVersion.id)
            .outerjoin(Dataset, Dataset.id == ModelVersionDataset.dataset_id)
            .where(ModelVersion.model_id.in_(model_ids), link_readable(user_id, is_admin))
            .distinct()
            .order_by(ModelVersion.model_id, ModelVersionDataset.address)
        )
        out: dict[uuid.UUID, list[str]] = {}
        for model_id, address in rows.all():
            out.setdefault(model_id, []).append(address)
        return out

    def add_links(self, version_id: uuid.UUID, links: list[dict]) -> None:
        for link in links:
            self._db.add(
                ModelVersionDataset(
                    version_id=version_id,
                    dataset_id=uuid.UUID(link["dataset_id"]) if link.get("dataset_id") else None,
                    address=link["address"],
                    dataset_version=link.get("dataset_version"),
                    split=link.get("split"),
                    task=link.get("task"),
                    annotation_id=uuid.UUID(link["annotation_id"]) if link.get("annotation_id") else None,
                    annotation=link.get("annotation"),
                    rows=link.get("rows"),
                    role=link.get("role", "train"),
                    private=link.get("private", False),
                )
            )

    async def models_trained_on(
        self, dataset_id: uuid.UUID, user_id: str, is_admin: bool, annotation: str | None = None
    ) -> list[tuple]:
        """The versions that list this dataset, of the models the person may see; with `annotation`, those trained on
        the answers of that annotation (a task of the dataset)."""
        conditions = [ModelVersionDataset.dataset_id == dataset_id, visible_to(user_id, is_admin)]
        if annotation is not None:
            conditions.append(ModelVersionDataset.annotation == annotation)
        rows = await self._db.execute(
            select(Model, ModelVersion, ModelVersionDataset)
            .join(ModelVersion, ModelVersion.model_id == Model.id)
            .join(ModelVersionDataset, ModelVersionDataset.version_id == ModelVersion.id)
            .where(*conditions)
            .order_by(ModelVersion.created_at.desc())
        )
        return list(rows.all())

    def add(self, model: Model) -> None:
        self._db.add(model)

    async def get(self, model_id: uuid.UUID) -> Model | None:
        return await self._db.get(Model, model_id)

    async def get_by_name(self, owner: str, name: str) -> Model | None:
        result = await self._db.execute(select(Model).where(Model.owner == owner, Model.name == name))
        return result.scalar_one_or_none()

    async def lock(self, model_id: uuid.UUID) -> None:
        """Waits for any other request that is changing the versions of this model, until the end of the transaction."""
        await self._db.execute(select(Model.id).where(Model.id == model_id).with_for_update())

    async def delete(self, model: Model) -> None:
        """The members, the likes, the versions and their files go with it (the database cascades)."""
        await self._db.execute(delete(Model).where(Model.id == model.id))

    async def storage_keys(self, model_id: uuid.UUID) -> set[str]:
        """Where the content of every file of every version is: what is to be removed with the model."""
        result = await self._db.execute(
            select(ModelFile.storage_key).join(ModelVersion).where(ModelVersion.model_id == model_id).distinct()
        )
        return set(result.scalars())

    async def private_training_sets(self, model_id: uuid.UUID) -> list[str]:
        """The datasets, private now, that a version of this model says it was trained on."""
        address = func.lower(Dataset.owner) + "/" + func.lower(Dataset.name)
        said = func.lower(ModelVersion.provenance["dataset"].astext)
        result = await self._db.execute(
            select(address)
            .join(ModelVersion, said == address)
            .where(ModelVersion.model_id == model_id, Dataset.visibility == "private")
            .distinct()
        )
        return sorted(result.scalars())

    # ---- the endpoint where it is tried

    async def get_endpoint(self, model_id: uuid.UUID) -> ModelEndpoint | None:
        return await self._db.get(ModelEndpoint, model_id, populate_existing=True)  # never a stale copy

    async def set_endpoint(self, model_id: uuid.UUID, created_by: str, **values: object) -> None:
        """Makes the endpoint of the model, or replaces it."""
        await self._db.execute(
            pg_insert(ModelEndpoint)
            .values(model_id=model_id, created_by=created_by, **values)
            .on_conflict_do_update(index_elements=["model_id"], set_={**values, "updated_at": func.now()})
        )

    async def delete_endpoint(self, model_id: uuid.UUID) -> bool:
        removed = await self._db.execute(
            delete(ModelEndpoint).where(ModelEndpoint.model_id == model_id).returning(ModelEndpoint.model_id)
        )
        return removed.first() is not None

    # ---- members

    async def member_role(self, model_id: uuid.UUID, user_id: str) -> str | None:
        result = await self._db.execute(
            select(ModelMember.role).where(ModelMember.model_id == model_id, ModelMember.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def members(self, model_id: uuid.UUID) -> list[ModelMember]:
        result = await self._db.execute(
            select(ModelMember)
            .where(ModelMember.model_id == model_id)
            .order_by(ModelMember.created_at, ModelMember.user_id)
        )
        return list(result.scalars())

    async def set_member(self, model_id: uuid.UUID, user_id: str, role: str, added_by: str) -> None:
        """Adds the person, or changes their role if they already are a member."""
        await self._db.execute(
            pg_insert(ModelMember)
            .values(model_id=model_id, user_id=user_id, role=role, added_by=added_by)
            .on_conflict_do_update(index_elements=["model_id", "user_id"], set_={"role": role})
        )

    async def remove_member(self, model_id: uuid.UUID, user_id: str) -> bool:
        """Whether the person was a member."""
        removed = await self._db.execute(
            delete(ModelMember)
            .where(ModelMember.model_id == model_id, ModelMember.user_id == user_id)
            .returning(ModelMember.user_id)
        )
        return removed.first() is not None

    # ---- likes

    async def is_liked(self, model_id: uuid.UUID, user_id: str) -> bool:
        result = await self._db.execute(
            select(exists().where(ModelLike.model_id == model_id, ModelLike.user_id == user_id))
        )
        return result.scalar_one()

    async def like(self, model_id: uuid.UUID, user_id: str) -> None:
        """Does nothing if the person already likes it: the count goes up only when a like is really added."""
        added = await self._db.execute(
            pg_insert(ModelLike)
            .values(model_id=model_id, user_id=user_id)
            .on_conflict_do_nothing()
            .returning(ModelLike.model_id)
        )
        if added.first() is not None:
            await self._db.execute(update(Model).where(Model.id == model_id).values(likes_count=Model.likes_count + 1))

    async def unlike(self, model_id: uuid.UUID, user_id: str) -> None:
        removed = await self._db.execute(
            delete(ModelLike)
            .where(ModelLike.model_id == model_id, ModelLike.user_id == user_id)
            .returning(ModelLike.model_id)
        )
        if removed.first() is not None:
            await self._db.execute(update(Model).where(Model.id == model_id).values(likes_count=Model.likes_count - 1))

    async def likes_count(self, model_id: uuid.UUID) -> int:
        result = await self._db.execute(select(Model.likes_count).where(Model.id == model_id))
        return result.scalar_one()

    # ---- the list

    async def page(
        self,
        *,
        user_id: str,
        is_admin: bool,
        query: str | None,
        owner: str | None,
        task: str | None,
        modality: str | None,
        library: str | None,
        language: str | None,
        license: str | None,
        tags: list[str],
        sort: Sort,
        limit: int,
        offset: int,
        online: bool | None = None,
        online_seconds: int = 90,
        output: str | None = None,
    ) -> tuple[list[ModelRow], int]:
        """One page of the models the person may see, and how many there are in all.

        `query` is looked for in the address, the description and the tags. `tags` must all be on the model."""
        conditions = [visible_to(user_id, is_admin)]
        if owner:
            conditions.append(Model.owner == owner.lower())
        if task:
            conditions.append(Model.tasks.contains([task]))
        if modality:
            conditions.append(Model.inputs.contains([modality]))
        if output:
            conditions.append(exists().where(ModelEndpoint.model_id == Model.id, ModelEndpoint.output_kind == output))
        if library:
            conditions.append(func.lower(Model.library) == library.lower())
        if language:
            conditions.append(Model.languages.contains([language]))
        if license:
            conditions.append(func.lower(Model.license) == license.lower())
        if tags:
            conditions.append(Model.tags.contains(tags))
        if online is not None:
            there = runtime_online(online_seconds)
            conditions.append(there if online else ~there)
        if query:
            pattern = _like_pattern(query.strip())
            address = Model.owner + "/" + Model.name
            tag_text = func.array_to_string(Model.tags, " ")
            conditions.append(
                or_(
                    *(
                        column.ilike(pattern, escape="\\")
                        for column in (address, Model.description, cast(tag_text, String))
                    )
                )
            )

        order = {
            "downloads": (Model.downloads.desc(), Model.id.desc()),
            "likes": (Model.likes_count.desc(), Model.id.desc()),
            "updated": (Model.updated_at.desc(), Model.id.desc()),
        }[sort]
        liked = exists().where(ModelLike.model_id == Model.id, ModelLike.user_id == user_id)
        rows = await self._db.execute(
            select(Model, liked).where(*conditions).order_by(*order).limit(limit).offset(offset)
        )
        total = await self._db.execute(select(func.count()).select_from(Model).where(*conditions))
        found = rows.all()
        ids = [m.id for m, _ in found]
        trained = await self.trained_on(ids, user_id, is_admin)
        served = await self.presence(ids, online_seconds)
        having = await self.with_runtimes(ids)
        return [
            ModelRow(
                model,
                was_liked,
                trained.get(model.id, []),
                model.id in served,
                served.get(model.id, []),
                model.id in having,
            )
            for model, was_liked in found
        ], total.scalar_one()
