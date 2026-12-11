"""The metrics of each kind of task, in one place: what an evaluation computes, what a person who sends a result may
send, and what the screens and the SDK list (`GET /api/metrics`).

An evaluation holds **all** the metrics of its task; its author chooses which ones the others see."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Metric:
    id: str
    name: str
    # Whether a higher value is better (an error is not).
    higher: bool = True
    # The main metric of the task: the one a comparison starts from.
    primary: bool = False


def _m(id: str, name: str, higher: bool = True, primary: bool = False) -> Metric:
    return Metric(id, name, higher, primary)


_CLASSIFICATION = (
    _m("accuracy", "Accuracy", primary=True),
    _m("precision", "Precision"),
    _m("recall", "Recall"),
    _m("f1", "F1"),
    _m("auc", "AUC"),
)
_SPANS = (
    _m("f1", "F1", primary=True),
    _m("precision", "Precision"),
    _m("recall", "Recall"),
    _m("exact_match", "Exact match"),
)
_TEMPORAL = (
    _m("f1", "F1", primary=True),
    _m("precision", "Precision"),
    _m("recall", "Recall"),
    _m("iou_temporal", "Temporal IoU"),
    _m("boundary_error", "Boundary error (s)", higher=False),
)
_CAPTION = (
    _m("bleu", "BLEU", primary=True),
    _m("rouge_l", "ROUGE-L"),
    _m("cider", "CIDEr"),
    _m("meteor", "METEOR"),
)
_REGRESSION = (
    _m("mae", "MAE", higher=False, primary=True),
    _m("rmse", "RMSE", higher=False),
    _m("r2", "R²"),
    _m("mape", "MAPE (%)", higher=False),
)
# A judge of pairs: which of two outputs is better (`A`, `B` or `tie`). What is measured is how often it says what the
# people said, as for a classification; AUC needs scores, which a judge does not give.
_PREFERENCE = _CLASSIFICATION
_DEFAULT = (_m("accuracy", "Accuracy", primary=True),)

METRICS: dict[str, tuple[Metric, ...]] = {
    "classification": _CLASSIFICATION,
    "image_classification": _CLASSIFICATION,
    "audio_classification": _CLASSIFICATION,
    "video_classification": _CLASSIFICATION,
    "timeseries_classification": _CLASSIFICATION,
    "row_label": _CLASSIFICATION,
    "ner": _SPANS,
    "qa": (_m("exact_match", "Exact match", primary=True), _m("f1", "F1")),
    "regression": _REGRESSION,
    "preference": _PREFERENCE,
    # Written by a model: the platform does not compute them (an evaluation of it is refused), they can be declared.
    "text_to_text": _CAPTION,
    "image_rating": _REGRESSION,
    "audio_rating": _REGRESSION,
    "video_rating": _REGRESSION,
    "timeseries_rating": _REGRESSION,
    "cell_review": (_m("f1", "F1", primary=True), _m("precision", "Precision"), _m("recall", "Recall")),
    "column_schema": (_m("accuracy", "Accuracy", primary=True), _m("f1", "F1")),
    "image_detection": (
        _m("map50", "mAP@50", primary=True),
        _m("map50_95", "mAP@50:95"),
        _m("precision", "Precision"),
        _m("recall", "Recall"),
    ),
    "image_polyline": (
        _m("f1", "F1", primary=True),
        _m("precision", "Precision"),
        _m("recall", "Recall"),
        _m("chamfer", "Chamfer distance", higher=False),
    ),
    "image_segmentation": (
        _m("miou", "mIoU", primary=True),
        _m("dice", "Dice"),
        _m("pixel_accuracy", "Pixel accuracy"),
        _m("boundary_f1", "Boundary F1"),
    ),
    "image_keypoints": (
        _m("pck", "PCK", primary=True),
        _m("oks_ap", "AP (OKS)"),
        _m("mpjpe", "MPJPE (px)", higher=False),
    ),
    "image_caption": _CAPTION,
    "audio_caption": _CAPTION,
    "video_caption": _CAPTION,
    "timeseries_caption": _CAPTION,
    "image_vqa": (_m("vqa_accuracy", "VQA accuracy", primary=True), _m("exact_match", "Exact match"), _m("f1", "F1")),
    "audio_segments": _TEMPORAL,
    "video_segments": _TEMPORAL,
    "timeseries_segments": _TEMPORAL,
    "audio_transcription": (
        _m("wer", "WER", higher=False, primary=True),
        _m("cer", "CER", higher=False),
        _m("ser", "SER (sentences)", higher=False),
    ),
    "video_tracking": (
        _m("mota", "MOTA", primary=True),
        _m("idf1", "IDF1"),
        _m("hota", "HOTA"),
        _m("id_switches", "Identity switches", higher=False),
    ),
}


# The tasks whose ground truth is a column of a dataset and whose metrics the worker computes. The others need more than
# a column (spans, boxes, tracks, texts to align...) and are not computed yet: an evaluation of one is refused.
MEASURABLE: frozenset[str] = frozenset(
    {
        "classification",
        "row_label",
        "image_classification",
        "audio_classification",
        "video_classification",
        "timeseries_classification",
        "regression",
        "qa",
        "preference",
        "image_rating",
        "audio_rating",
        "video_rating",
        "timeseries_rating",
    }
)
# What the worker computes among the metrics of a task: the others (the AUC needs scores) are left out of a result.
COMPUTED: dict[str, frozenset[str]] = {
    "classification": frozenset({"accuracy", "precision", "recall", "f1"}),
    "regression": frozenset({"mae", "rmse", "r2", "mape"}),
    "qa": frozenset({"exact_match", "f1"}),
}


def computed_for(task: str) -> list[str]:
    """The ids of the metrics the worker computes for a task, in the order of the task."""
    family = (
        "regression" if task == "regression" or task.endswith("_rating") else "qa" if task == "qa" else "classification"
    )
    return [m.id for m in metrics_for(task) if m.id in COMPUTED[family]]


def metrics_for(task: str) -> tuple[Metric, ...]:
    """The metrics of a task (an unknown task has accuracy only)."""
    return METRICS.get(task, _DEFAULT)


def default_shown(task: str) -> list[str]:
    """What is shown to the others unless the author chooses: the main metric and the next one."""
    return [metric.id for metric in metrics_for(task)[:2]]
