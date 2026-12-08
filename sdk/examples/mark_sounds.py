"""Marks the sounds and the videos: the whole file for a label, a stretch for the segments and the transcripts, or an
object that crosses the frame for the tracking. This
one gives the first half of each file to the first label, which is only a stand-in: replace `predict` by your model
(a sound classifier, a voice detector, Whisper for a transcript). Times are in seconds from the start;
`item.media.duration_s` is the length of the file and `item.media.read()` its bytes.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/mark_sounds.py

Then, in the annotation space of a task on sounds or videos, ask `ada/marker` to preannotate it."""

from myhug import Failed, Item, Preannotator, PredictTask, serve


class Marker(Preannotator):
    name = "ada/marker"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    description = "Marks the first half of each sound or video (a stand-in for a model)"
    task_types = (
        "audio_classification",
        "audio_caption",
        "audio_segments",
        "audio_transcription",
        "video_classification",
        "video_caption",
        "video_segments",
        "video_tracking",
    )
    modalities = ("audio", "video")
    max_batch = 16

    def predict(self, task: PredictTask, items: list[Item]):
        label = next(iter(task.labels), None)
        results = []
        for item in items:
            assert item.media is not None  # a task on sounds or videos gives the file of each row
            half = round(item.media.duration_s / 2, 2)
            if half < 0.05:
                results.append(Failed("The file is too short"))
            elif task.type.endswith("_caption"):
                results.append(task.describe([f"A file of {item.media.duration_s} seconds"], confidence=0.5))
            elif task.type == "audio_transcription":
                results.append(task.transcript([(0, half, "...")], confidence=0.5))
            elif label is None:
                results.append(Failed("The task has no label"))
            elif task.type == "video_tracking":  # one object that crosses the frame, held then moved
                results.append(
                    task.tracks([(label, [(0, (0.1, 0.1, 0.4, 0.4)), (half, (0.5, 0.5, 0.9, 0.9))])], confidence=0.5)
                )
            elif task.type.endswith("_segments"):
                results.append(task.segments([(0, half, label)], confidence=0.5))
            else:
                results.append(task.multilabel([label]) if task.config.get("multiple") else task.label(label))
        return results


if __name__ == "__main__":
    serve(Marker())
