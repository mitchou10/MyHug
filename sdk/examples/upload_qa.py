"""Puts a dataset of questions and answers on the platform: 10 passages of SQuAD, each with a question and its answer.

Each row is a passage; the task is `qa` (questions with their answers, the answer being a passage of the text). The
answers of SQuAD come as the proposals of a run called `squad/ground-truth`: the annotation space shows each answer
marked in the text, and a person keeps, corrects or rejects it.

    MYHUG_URL=https://myhug.example MYHUG_TOKEN=mh_... python examples/upload_qa.py [name]

SQuAD: Rajpurkar et al., CC BY-SA 4.0. The dataset is made private."""

import json
import sys
import tempfile
from pathlib import Path

from _common import dataset_for, hf_rows, propose, send, task_for

from myhug import Client

ITEMS = 10
CARD = """# SQuAD (a sample)

10 passages of Wikipedia from SQuAD, each with a question and its answer: `train.jsonl`, one passage by line
(`context`, `question`, `answer`, `answer_start`). Rajpurkar et al., CC BY-SA 4.0."""


def main(name: str = "squad-sample") -> None:
    rows = [r["row"] for r in hf_rows("rajpurkar/squad", "plain_text", "validation", ITEMS)]
    with Client() as client, tempfile.TemporaryDirectory() as work:  # MYHUG_URL and MYHUG_TOKEN
        folder = Path(work)
        lines = [
            {"context": r["context"], "question": r["question"], "answer": r["answers"]["text"][0],
             "answer_start": r["answers"]["answer_start"][0]}
            for r in rows
        ]  # fmt: skip
        (folder / "train.jsonl").write_text("\n".join(json.dumps(line) for line in lines) + "\n")

        dataset = dataset_for(
            client, name, modality="text", description="10 passages of SQuAD with a question and its answer",
            card=CARD, tags=["qa", "squad"],
        )  # fmt: skip
        send(dataset, folder, "SQuAD sample")
        task = task_for(client, dataset, "questions", "qa", text_column="context")

        propose(task, "squad/ground-truth", [
            {"split": "train", "row_index": i, "payload": {"pairs": [{
                "question": line["question"], "answer": line["answer"],
                "answer_span": {"start": line["answer_start"], "end": line["answer_start"] + len(line["answer"])},
            }]}}
            for i, line in enumerate(lines)
        ])  # fmt: skip
        print("ready:", dataset.address)


if __name__ == "__main__":
    main(*sys.argv[1:2])
