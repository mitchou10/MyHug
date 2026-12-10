"""What a client gives access to: `client.datasets`, `client.models`, `client.collections` and `client.tasks`."""

from myhug.acollections import AsyncCollections
from myhug.adatasets import AsyncDatasets
from myhug.amodels import AsyncModels
from myhug.atasks import AsyncTasks
from myhug.collections import Collections
from myhug.datasets import Datasets
from myhug.models import Models
from myhug.tasks import Tasks

__all__ = [
    "AsyncCollections",
    "AsyncDatasets",
    "AsyncModels",
    "AsyncTasks",
    "Collections",
    "Datasets",
    "Models",
    "Tasks",
]
