"""Turns the errors of the services into HTTP answers. The services know nothing about status codes."""

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.services import errors

STATUS_CODES: dict[type[errors.ServiceError], int] = {
    errors.FeedbackNotFound: status.HTTP_404_NOT_FOUND,
    errors.AttachmentNotFound: status.HTTP_404_NOT_FOUND,
    errors.ReferenceNotFound: status.HTTP_404_NOT_FOUND,
    errors.AvatarNotFound: status.HTTP_404_NOT_FOUND,
    errors.NotificationNotFound: status.HTTP_404_NOT_FOUND,
    errors.TokenNotFound: status.HTTP_404_NOT_FOUND,
    errors.EvaluationNotFound: status.HTTP_404_NOT_FOUND,
    errors.TaskNotFound: status.HTTP_404_NOT_FOUND,
    errors.TaskNameTaken: status.HTTP_409_CONFLICT,
    errors.InvalidTask: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidSchema: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TaskClosed: status.HTTP_409_CONFLICT,
    errors.LabelNotFound: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.RowNotFound: status.HTTP_404_NOT_FOUND,
    errors.RunNotFound: status.HTTP_404_NOT_FOUND,
    errors.RunNotRunning: status.HTTP_409_CONFLICT,
    errors.PreannotatorNotFound: status.HTTP_404_NOT_FOUND,
    errors.InvalidPreannotator: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.PreannotatorLeft: status.HTTP_409_CONFLICT,
    errors.TooManyPreannotators: status.HTTP_409_CONFLICT,
    errors.PreannotatorOffline: status.HTTP_409_CONFLICT,
    errors.RuntimeNotFound: status.HTTP_404_NOT_FOUND,
    errors.InvalidRuntime: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.RuntimeLeft: status.HTTP_409_CONFLICT,
    errors.TooManyRuntimes: status.HTTP_409_CONFLICT,
    errors.TrainerNotFound: status.HTTP_404_NOT_FOUND,
    errors.InvalidTrainer: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TrainerLeft: status.HTTP_409_CONFLICT,
    errors.TooManyTrainers: status.HTTP_409_CONFLICT,
    errors.TrainerOffline: status.HTTP_409_CONFLICT,
    errors.InvalidTraining: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidTrainingResult: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TrainingNotFound: status.HTTP_404_NOT_FOUND,
    errors.TrainingInProgress: status.HTTP_409_CONFLICT,
    errors.TrainingLimitReached: status.HTTP_429_TOO_MANY_REQUESTS,
    errors.TrainingTooLarge: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TrainingNotAllowedForData: status.HTTP_403_FORBIDDEN,
    errors.ModelTrainedOnPrivateData: status.HTTP_409_CONFLICT,
    errors.TrainingNotRunning: status.HTTP_409_CONFLICT,
    errors.TrainingLeaseLost: status.HTTP_409_CONFLICT,
    errors.RunInProgress: status.HTTP_409_CONFLICT,
    errors.ExternalPreannotatorRefused: status.HTTP_403_FORBIDDEN,
    errors.RunLimitReached: status.HTTP_429_TOO_MANY_REQUESTS,
    errors.NoInteractivePreannotator: status.HTTP_409_CONFLICT,
    errors.InteractiveLimitReached: status.HTTP_429_TOO_MANY_REQUESTS,
    errors.InteractiveTimeout: status.HTTP_504_GATEWAY_TIMEOUT,
    errors.InteractiveFailed: status.HTTP_502_BAD_GATEWAY,
    errors.CallNotFound: status.HTTP_409_CONFLICT,
    errors.LeaseNotFound: status.HTTP_409_CONFLICT,
    errors.InvalidRun: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.ProposalNotFound: status.HTTP_404_NOT_FOUND,
    errors.ProposalDecided: status.HTTP_409_CONFLICT,
    errors.InvalidEvaluation: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TooManyEvaluations: status.HTTP_409_CONFLICT,
    errors.TooManyTokens: status.HTTP_409_CONFLICT,
    errors.InvalidToken: status.HTTP_401_UNAUTHORIZED,
    errors.DatasetNotFound: status.HTTP_404_NOT_FOUND,
    errors.DatasetNameTaken: status.HTTP_409_CONFLICT,
    errors.VersionNotFound: status.HTTP_404_NOT_FOUND,
    errors.DatasetFileNotFound: status.HTTP_404_NOT_FOUND,
    errors.NoParquetCopy: status.HTTP_404_NOT_FOUND,
    errors.NoPreparedCopy: status.HTTP_404_NOT_FOUND,
    errors.VersionNotReady: status.HTTP_409_CONFLICT,
    errors.NotBeingProcessed: status.HTTP_409_CONFLICT,
    errors.DerivativeNotFound: status.HTTP_404_NOT_FOUND,
    errors.ModelNotFound: status.HTTP_404_NOT_FOUND,
    errors.CollectionNotFound: status.HTTP_404_NOT_FOUND,
    errors.CollectionItemNotFound: status.HTTP_404_NOT_FOUND,
    errors.CollectionItemTaken: status.HTTP_409_CONFLICT,
    errors.InvalidCollectionItem: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.ModelNameTaken: status.HTTP_409_CONFLICT,
    errors.VersionLabelTaken: status.HTTP_409_CONFLICT,
    errors.InvalidContract: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidTrainedOn: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidCodeUrl: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidMember: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.MemberNotFound: status.HTTP_404_NOT_FOUND,
    errors.ModelVersionNotFound: status.HTTP_404_NOT_FOUND,
    errors.InvalidAlias: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.AliasNotFound: status.HTTP_404_NOT_FOUND,
    errors.VersionHasAlias: status.HTTP_409_CONFLICT,
    errors.ModelFileNotFound: status.HTTP_404_NOT_FOUND,
    errors.EmptyVersion: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidCodeReference: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidSha: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.VersionFailed: status.HTTP_409_CONFLICT,
    errors.NoEndpoint: status.HTTP_409_CONFLICT,
    errors.ModelOffline: status.HTTP_409_CONFLICT,
    errors.InvalidAnswer: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.ModelCallFailed: status.HTTP_502_BAD_GATEWAY,
    errors.ModelCallNotFound: status.HTTP_404_NOT_FOUND,
    errors.InvalidEndpoint: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.EndpointUnavailable: status.HTTP_503_SERVICE_UNAVAILABLE,
    errors.EndpointTimeout: status.HTTP_504_GATEWAY_TIMEOUT,
    errors.BadEndpointAnswer: status.HTTP_502_BAD_GATEWAY,
    errors.InputRejected: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InputTooLarge: status.HTTP_413_CONTENT_TOO_LARGE,
    errors.TooManyRequests: status.HTTP_429_TOO_MANY_REQUESTS,
    errors.UploadNotFound: status.HTTP_404_NOT_FOUND,
    errors.UploadClosed: status.HTTP_409_CONFLICT,
    errors.UploadIncomplete: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.EmptyFile: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.SplitNotFound: status.HTTP_404_NOT_FOUND,
    errors.FileTooLarge: status.HTTP_413_CONTENT_TOO_LARGE,
    errors.InvalidFilePath: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TooManyFiles: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.NothingToCommit: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.UnreadableDataFile: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.NotAllowed: status.HTTP_403_FORBIDDEN,
    errors.DuplicateName: status.HTTP_409_CONFLICT,
    errors.ProtectedStatus: status.HTTP_409_CONFLICT,
    errors.ImageTooLarge: status.HTTP_413_CONTENT_TOO_LARGE,
    errors.UnsupportedImage: status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    errors.InvalidReference: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.ReferenceArchived: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.TooManyAttachments: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidCursor: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidPage: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.EmptyMessage: status.HTTP_422_UNPROCESSABLE_CONTENT,
    errors.InvalidUrl: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def status_code_of(error: errors.ServiceError) -> int:
    """The code of the error; one nobody mapped is a bad request."""
    return next((code for cls, code in STATUS_CODES.items() if isinstance(error, cls)), status.HTTP_400_BAD_REQUEST)


def register_error_handlers(app: FastAPI) -> None:
    async def handle(request: Request, error: Exception) -> JSONResponse:
        assert isinstance(error, errors.ServiceError)
        retry = getattr(error, "retry_after", None)
        headers = {"Retry-After": str(retry)} if retry else None
        return JSONResponse({"detail": str(error)}, status_code=status_code_of(error), headers=headers)

    app.add_exception_handler(errors.ServiceError, handle)

    async def invalid(request: Request, error: Exception) -> JSONResponse:
        """A request that is not valid: what is wrong and where, **without the value that was sent**. Echoing it back
        helps nobody who has it already, and some cannot even be written (`nan` is not JSON): that was a 500."""
        assert isinstance(error, RequestValidationError)
        problems = [{"type": e["type"], "loc": list(e["loc"]), "msg": e["msg"]} for e in error.errors()]
        return JSONResponse({"detail": problems}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)

    app.add_exception_handler(RequestValidationError, invalid)
