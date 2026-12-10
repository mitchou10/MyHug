"""Access tokens: how they look, how they are kept, and what one may do.

A token is `mh_` and 43 random characters. Only its SHA-256 is stored. A token acts as its owner with the rights the
owner has on the data (looked up at every call, so taking someone off a model takes it off their tokens at once), but
it is never an administrator, a `read` token cannot change anything, and no token can manage tokens or the profile."""

import hashlib
import re
import secrets

from fastapi import HTTPException, Request, status

PREFIX = "mh_"
SHOWN = len(PREFIX) + 8  # the first characters kept to recognise a token in a list
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
# What needs a login, not a token: a stolen token must not be able to make others, nor change who the person is.
LOGIN_ONLY = ("/api/tokens", "/api/me", "/api/auth")
# POST routes that read: trying a model changes nothing.
READS_BY_POST = ("/predict",)
# All a `preannotator` token reaches: the routes of the preannotators (and those check that they are its owner's).
PREANNOTATOR_ROUTES = "/api/preannotators"
# All a `trainer` token reaches: the routes of the trainers (and those check that they are its owner's).
TRAINER_ROUTES = "/api/trainers"


# All a `model` token reaches: the runtimes of a model (and those check that they are its owner's), and, to read, the
# versions of a model with their files, which a runtime downloads to load the weights. Not its calls, nor a dataset.
MODEL_RUNTIME_ROUTES = re.compile(r"^/api/models/[^/]+/[^/]+/runtimes(/|$)")
MODEL_VERSION_ROUTES = re.compile(r"^/api/models/[^/]+/[^/]+/(versions|files)(/|$)")


def generate() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def hash_of(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def looks_like_token(value: str) -> bool:
    return value.startswith(PREFIX)


def check_use(request: Request, scope: str) -> None:
    """Raises 403 when a token may not make this call."""
    path = request.url.path
    if any(path == prefix or path.startswith(prefix + "/") for prefix in LOGIN_ONLY):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This needs a login: an access token cannot do it")
    if scope == "preannotator" and not (path == PREANNOTATOR_ROUTES or path.startswith(PREANNOTATOR_ROUTES + "/")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This token is only for preannotators")
    if scope == "trainer":
        if not (path == TRAINER_ROUTES or path.startswith(TRAINER_ROUTES + "/")):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This token is only for trainers")
        if "dataset" in request.query_params:  # listing what others share on a dataset reads that dataset
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This token cannot look at a dataset")
    if scope == "model" and not (
        MODEL_RUNTIME_ROUTES.match(path) or (request.method in SAFE_METHODS and MODEL_VERSION_ROUTES.match(path))
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This token is only for the programs that serve a model")
    if scope == "read" and request.method not in SAFE_METHODS and not path.endswith(READS_BY_POST):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This token is read only")
