"""Puts a dataset of sounds to transcribe on the platform: 5 short clips of LibriSpeech read aloud.

Each row is a sound file; the task is `audio_transcription` (stretches of time with their text). The reference text of
each clip comes as one stretch, in the proposals of a run called `librispeech/reference`: the annotation space plays the
sound and shows the text, and a person keeps, corrects or rejects it.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_audio_transcription.py [name]

LibriSpeech: Panayotov et al., CC BY 4.0 (the 5 first clips of the dummy sample of the `transformers` tests)."""

import sys
import tempfile
from pathlib import Path

from _common import dataset_for, download, hf_rows, propose, send, task_for

from myhug import Client

ITEMS = 5
CARD = "# LibriSpeech (5 clips)\n\n5 short clips of books read aloud, in `train/`, as FLAC files. CC BY 4.0."


def main(name: str = "librispeech-clips") -> None:
    rows = [r["row"] for r in hf_rows("hf-internal-testing/librispeech_asr_dummy", "clean", "validation", ITEMS)]
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        folder = Path(work)
        for r in rows:
            download(r["audio"][0]["src"], folder / "train" / f"{r['id']}.flac")
        # The rows of a task on sounds: the files of a split in the order of their path.
        transcripts = {f"train/{r['id']}.flac": r["text"].capitalize() for r in rows}

        dataset = dataset_for(
            client, name, modality="audio", description="5 clips of LibriSpeech with their text",
            card=CARD, tags=["audio", "transcription"],
        )  # fmt: skip
        dataset = send(dataset, folder, "LibriSpeech clips")
        task = task_for(client, dataset, "transcription", "audio_transcription")

        # A stretch covers the whole clip: its length is the one the platform measured when it read the files.
        seconds = {f.path: f.duration_s for f in dataset.files()}
        propose(task, "librispeech/reference", [
            {"split": "train", "row_index": i, "payload": {"regions": [
                {"start": 0.0, "end": seconds[path], "track": 0, "label_ids": [], "text": transcripts[path]},
            ]}}
            for i, path in enumerate(sorted(transcripts))
        ])  # fmt: skip
        print("ready:", dataset.address)


if __name__ == "__main__":
    main(*sys.argv[1:2])
