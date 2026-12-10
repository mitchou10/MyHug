"""The errors services raise. They know nothing about HTTP: `app/routers/errors.py` turns them into answers."""


class ServiceError(Exception):
    """Base of every error a service raises on purpose."""

    message = "Something went wrong"

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)


# ---- images (profile photo, screenshots)
class ImageTooLarge(ServiceError):
    message = "The image is too large"


class UnsupportedImage(ServiceError):
    message = "The image must be a PNG, JPEG or WebP"


# ---- profile
class ProfileError(ServiceError):
    pass


class AvatarNotFound(ProfileError):
    message = "No profile photo"


# ---- feedback
class FeedbackNotFound(ServiceError):
    """Also used when the feedback exists but the user may not see it: it must look like it does not exist."""

    message = "This feedback does not exist"


class AttachmentNotFound(ServiceError):
    message = "This screenshot does not exist"


class ReferenceNotFound(ServiceError):
    message = "This type or status does not exist"


class InvalidReference(ServiceError):
    """An id sent in a request that matches no type or status (as opposed to one named in the address)."""

    message = "This type or status does not exist"


class ReferenceArchived(ServiceError):
    message = "This type or status is archived and can no longer be chosen"


class DuplicateName(ServiceError):
    message = "A value with this name already exists"


class ProtectedStatus(ServiceError):
    message = "This status is used by the app itself and cannot be archived"


class NotAllowed(ServiceError):
    message = "You are not allowed to do this"


class TooManyAttachments(ServiceError):
    message = "Too many screenshots"


class InvalidCursor(ServiceError):
    message = "This page cursor is not valid"


class InvalidPage(ServiceError):
    """The page a feedback was sent from is not a path of the app."""

    message = "The page must be a path of the app, starting with a single /"


class EmptyMessage(ServiceError):
    message = "The message is empty"


# ---- datasets
class DatasetNotFound(ServiceError):
    """Also used for a private dataset the user may not see: it must look like it does not exist."""

    message = "This dataset does not exist"


class DatasetNameTaken(ServiceError):
    message = "You already have a dataset with this name"


class InvalidFilePath(ServiceError):
    message = "A file path must be relative, without `..`, and at most 512 characters"


class FileTooLarge(ServiceError):
    message = "This file is too large"


class TooManyFiles(ServiceError):
    message = "Too many files in one version"


class NothingToCommit(ServiceError):
    message = "Send at least one file to add or to remove"


class UnreadableDataFile(ServiceError):
    """A csv, tsv, jsonl or parquet file that cannot be read as such."""

    message = "This file cannot be read"


class VersionNotFound(ServiceError):
    message = "This version does not exist"


class FingerprintMismatch(ServiceError):
    """The content of a file is not the one its sender announced."""

    message = "A file is not the one that was announced"


class VersionNotReady(ServiceError):
    """The files of the version have not been read yet (or could not be): there is nothing to show of their rows."""

    message = "This version is still being processed"


class UploadNotFound(ServiceError):
    """Also used for somebody else's upload: it must look like it does not exist."""

    message = "This upload does not exist"


class UploadClosed(ServiceError):
    """An upload that was completed, given up, or that took too long: nothing more can be sent to it."""

    message = "This upload is closed"


class UploadIncomplete(ServiceError):
    message = "The upload is not complete"


class EmptyFile(ServiceError):
    message = "A file cannot be empty"


class DatasetFileNotFound(ServiceError):
    message = "This file does not exist"


class NoParquetCopy(ServiceError):
    """The file has no copy in Parquet (yet): it is too small or too large, not a table, or still being converted."""

    message = "No copy of this file in Parquet is ready"


class NoPreparedCopy(ServiceError):
    """The sound or the video has no peaks or light copy (yet): it is still being looked into, or it cannot be read."""

    message = "This copy of the file is not ready"


class SplitNotFound(ServiceError):
    message = "This split does not exist"


# ---- notifications
class NotificationNotFound(ServiceError):
    """Also used for somebody else's notification: it must look like it does not exist."""

    message = "This notification does not exist"


class InvalidUrl(ServiceError):
    message = "The link must be a path of the app (starting with a single /) or an http(s) address"


class NotBeingProcessed(ServiceError):
    """The worker reports on a version that it does not hold (it was taken over, or it is not being read)."""

    message = "This version is not being read"


class DerivativeNotFound(ServiceError):
    message = "This copy does not exist"


# ---- collections
class CollectionNotFound(ServiceError):
    """Also used for a private collection that is not the user's: it must look like it does not exist."""

    message = "This collection does not exist"


class CollectionItemNotFound(ServiceError):
    message = "This is not in the collection"


class CollectionItemTaken(ServiceError):
    message = "This is already in the collection"


class InvalidCollectionItem(ServiceError):
    message = "This cannot be put in the collection"


# ---- models
class ModelNotFound(ServiceError):
    """Also used for a private model the user may not see: it must look like it does not exist."""

    message = "This model does not exist"


class InvalidContract(ServiceError):
    message = "The contract of this version is not valid"


class InvalidTrainedOn(ServiceError):
    message = "A dataset this version says it was trained on cannot be used"


class VersionLabelTaken(ServiceError):
    message = "Another version of this model already has this label"


class ModelNameTaken(ServiceError):
    message = "You already have a model with this name"


class InvalidCodeUrl(ServiceError):
    message = "The code must be at an https address of an allowed host (GitHub, GitLab)"


class InvalidMember(ServiceError):
    message = "The creator and the admins already have every right: they are not members"


class MemberNotFound(ServiceError):
    message = "This person is not a member"


class ModelVersionNotFound(ServiceError):
    message = "This version does not exist"


class ModelFileNotFound(ServiceError):
    message = "This file does not exist"


class EmptyVersion(ServiceError):
    message = "A version needs files, a link to the code, or both"


class InvalidCodeReference(ServiceError):
    message = "This reference to the code is not accepted"


class InvalidSha(ServiceError):
    message = "A commit is 40 or 64 hexadecimal characters, in lowercase"


class VersionFailed(ServiceError):
    message = "The files of this version did not pass the checks"


# ---- trying a model: the relay to the server that serves it
class NoEndpoint(ServiceError):
    message = "This model has no server to try it on"


class InvalidEndpoint(ServiceError):
    message = "This endpoint is not accepted"


class EndpointUnavailable(ServiceError):
    message = "The server of this model does not answer"


class EndpointTimeout(ServiceError):
    message = "The server of this model took too long to answer"


class BadEndpointAnswer(ServiceError):
    message = "The server of this model gave an answer that cannot be used"


class InputRejected(ServiceError):
    message = "The model refused this input"


class InputTooLarge(ServiceError):
    message = "This input is too large"


class TooManyRequests(ServiceError):
    message = "Too many tries: wait a little"

    def __init__(self, message: str | None = None, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # seconds, for the `Retry-After` header


# ---- access tokens
class TokenNotFound(ServiceError):
    """Also used for somebody else's token: it must look like it does not exist."""

    message = "This token does not exist"


class TooManyTokens(ServiceError):
    message = "Too many access tokens: revoke one first"


class InvalidToken(ServiceError):
    """Unknown, revoked or expired: the caller is told nothing more."""

    message = "Not authenticated"


# ---- evaluations
class EvaluationNotFound(ServiceError):
    message = "This evaluation does not exist"


class InvalidEvaluation(ServiceError):
    """A result that cannot be taken: the reason is in the message."""

    message = "This evaluation is not valid"


class TooManyEvaluations(ServiceError):
    message = "Too many evaluations of this model are waiting or running: wait for one to finish, or delete one"


# ---- annotation
class TaskNotFound(ServiceError):
    """Also used for the task of a dataset that the person may not read: it must look like it does not exist."""

    message = "This task does not exist"


class TaskNameTaken(ServiceError):
    message = "This dataset already has a task with this name"


class InvalidTask(ServiceError):
    """A task that cannot be made or changed as asked: the reason is in the message."""

    message = "This task is not valid"


class InvalidSchema(ServiceError):
    """A schema of columns that cannot be kept as asked: the reason is in the message."""

    message = "This schema is not valid"


class TaskClosed(ServiceError):
    message = "This task is closed: nothing more can be answered"


class LabelNotFound(ServiceError):
    message = "This label does not exist in this task"


class RowNotFound(ServiceError):
    message = "This row does not exist in the dataset"


# ---- preannotation
class RunNotFound(ServiceError):
    """Also used for the run of a task that the person may not read."""

    message = "This run does not exist"


class PreannotatorNotFound(ServiceError):
    """Also used for one that the person may not use."""

    message = "This preannotator does not exist"


class InvalidPreannotator(ServiceError):
    message = "This preannotator is not valid"


class PreannotatorLeft(ServiceError):
    message = "This preannotator left: register it again"


class PreannotatorOffline(ServiceError):
    message = "This preannotator is not there: start it, and try again"


class RunInProgress(ServiceError):
    message = "A run given to a preannotator is already going on for this task"


class LeaseNotFound(ServiceError):
    message = "This lease ended, or is not yours: claim again"


class ExternalPreannotatorRefused(ServiceError):
    message = (
        "The rows of this dataset do not go to a preannotator run by somebody else: its owner may allow it in its "
        "settings"
    )


class NoInteractivePreannotator(ServiceError):
    message = "No preannotator that is there can outline this task from a click: start one, or draw by hand"


class InteractiveLimitReached(ServiceError):
    message = "Too many calls this minute: wait a little"


class InteractiveTimeout(ServiceError):
    message = "The preannotator did not answer in time: draw by hand, or try again"


class InteractiveFailed(ServiceError):
    """The preannotator answered that it could not: its reason is in the message."""

    message = "The preannotator could not outline it"


class CallNotFound(ServiceError):
    message = "This call ended, or is not for you"


class RunLimitReached(ServiceError):
    message = "Too many runs for this task today: wait, or stop asking"


class TooManyPreannotators(ServiceError):
    message = "Too many preannotators"


class TrainerNotFound(ServiceError):
    message = "This trainer does not exist"


class InvalidTrainer(ServiceError):
    message = "This trainer is not valid"


class TrainerLeft(ServiceError):
    message = "This trainer left: register it again"


class TooManyTrainers(ServiceError):
    message = "Too many trainers"


class TrainerOffline(ServiceError):
    message = "This trainer is not there: start it, and try again"


class InvalidTraining(ServiceError):
    message = "This training cannot be made"


class InvalidTrainingResult(ServiceError):
    message = "This result cannot be accepted"


class TrainingNotFound(ServiceError):
    message = "This training does not exist"


class TrainingInProgress(ServiceError):
    message = "A training is already going on for this task"


class TrainingLimitReached(ServiceError):
    message = "Too many trainings for this task today: wait, or stop asking"


class TrainingTooLarge(ServiceError):
    message = "The rows of this training are too large to be given to a trainer"


class TrainingNotAllowedForData(ServiceError):
    message = "The rows of this dataset do not go to this trainer"


class ModelTrainedOnPrivateData(ServiceError):
    message = "This model was trained on a private dataset: confirm to make it public"


class TrainingNotRunning(ServiceError):
    message = "This training is not running"


class TrainingLeaseLost(ServiceError):
    message = "The lease of this training ended and it was given elsewhere, or it was stopped"


class RunNotRunning(ServiceError):
    message = "This run takes no more proposals: resume it first"


class InvalidRun(ServiceError):
    """A run or a batch that cannot be taken as it is: the reason is in the message."""

    message = "This run is not valid"


class ProposalNotFound(ServiceError):
    message = "This proposal does not exist"


class ProposalDecided(ServiceError):
    message = "You already decided on this proposal: a decision does not change"


class InvalidAlias(ServiceError):
    message = "This name cannot be an alias"


class AliasNotFound(ServiceError):
    message = "This alias does not exist"


class VersionHasAlias(ServiceError):
    message = "An alias points to this version"


class RuntimeNotFound(ServiceError):
    message = "This runtime does not exist"


class InvalidRuntime(ServiceError):
    message = "This runtime cannot be registered"


class RuntimeLeft(ServiceError):
    message = "This runtime left: register it again"


class TooManyRuntimes(ServiceError):
    message = "This model has as many runtimes as it can have"


class ModelOffline(ServiceError):
    message = "This model is not there: no program that serves it is online"


class InvalidAnswer(ServiceError):
    message = "The answer does not follow what the version gives"


class ModelCallFailed(ServiceError):
    message = "The call failed"


class ModelCallNotFound(ServiceError):
    message = "This call does not exist"
