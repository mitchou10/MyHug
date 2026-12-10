from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.auth.audit import TokenCallLog
from app.auth.router import router as auth_router
from app.config import settings
from app.routers import (
    access_tokens,
    admin_feedback,
    admin_feedback_references,
    annotations,
    collections,
    column_annotations,
    dataset_members,
    dataset_models,
    dataset_schema,
    dataset_uploads,
    datasets,
    emit,
    feedback,
    feedback_attachments,
    feedback_messages,
    feedback_references,
    health,
    internal,
    metrics,
    model_aliases,
    model_evaluations,
    model_runtimes,
    model_serving,
    model_uploads,
    model_versions,
    models,
    notifications,
    preannotations,
    preannotators,
    profile,
    trainers,
    trainings,
)
from app.routers.errors import register_error_handlers
from app.version import VERSION

app = FastAPI(title=settings.APP_NAME, version=VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json")

# Only carries state/PKCE during the login redirect (short-lived, signed).
# The real session lives server-side, in app.auth.deps.store.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.LOGIN_STATE_SECRET,
    session_cookie="login_state",
    max_age=600,
    same_site="lax",
    https_only=settings.SESSION_COOKIE_SECURE,
)

app.add_middleware(TokenCallLog)

app.include_router(auth_router)
register_error_handlers(app)

app.include_router(health.router)
app.include_router(profile.router)
app.include_router(access_tokens.router)
app.include_router(feedback_references.router)
app.include_router(admin_feedback_references.router)
app.include_router(feedback.router)
app.include_router(feedback_messages.router)
app.include_router(feedback_attachments.router)
app.include_router(admin_feedback.router)
app.include_router(notifications.router)
app.include_router(emit.router)
app.include_router(datasets.router)
app.include_router(dataset_members.router)
app.include_router(dataset_uploads.router)
app.include_router(collections.router)
app.include_router(models.router)
app.include_router(dataset_models.router)
app.include_router(model_versions.router)
app.include_router(model_uploads.router)
app.include_router(model_serving.router)
app.include_router(annotations.router)
app.include_router(column_annotations.router)
app.include_router(preannotations.router)
app.include_router(preannotators.router)
app.include_router(trainers.router)
app.include_router(trainings.router)
app.include_router(dataset_schema.router)
app.include_router(model_aliases.router)
app.include_router(model_runtimes.router)
app.include_router(model_evaluations.router)
app.include_router(model_evaluations.version_router)
app.include_router(metrics.router)
app.include_router(internal.router)
