import io
import json
import zipfile

from tests.routers.test_dataset_files import work as work  # the worker that reads the files of a dataset
from tests.routers.test_datasets import share
from tests.routers.test_regions import make, put, region
from tests.routers.test_timed_annotation import series as series
from tests.routers.test_timed_annotation import sounds as sounds


def export_url(task: dict, **query: str) -> str:
    return f"/api/tasks/{task['id']}/export" + ("?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else "")


async def test_the_segments_of_a_sound_go_to_csv_rttm_or_json(client, sounds) -> None:
    task = await make(client, sounds, "audio_segments", tracks=["voice", "background"])
    bird, noise = (x["id"] for x in task["labels"])
    await put(client, task, [region(noise, 1.0, 2.0, track=1), region(bird, 0.25, 0.75)])
    await put(client, task, [region(bird, 0.5, 1.5)], row=1)
    csv = await client.get(export_url(task))
    assert csv.status_code == 200 and 'filename="task.csv"' in csv.headers["content-disposition"]
    assert csv.text.splitlines() == [
        "file,split,onset,offset,label,track",
        "train/a.wav,train,0.25,0.75,bird,voice",
        "train/a.wav,train,1,2,noise,background",
        "train/b.wav,train,0.5,1.5,bird,voice",
    ]
    rttm = (await client.get(export_url(task, format="rttm"))).text.splitlines()
    assert rttm[0] == "SPEAKER train/a 1 0.250 0.500 <NA> <NA> bird <NA> <NA>"
    assert len(rttm) == 3
    data = (await client.get(export_url(task, format="json"))).json()
    assert data[0]["file"] == "train/a.wav" and data[0]["segments"][1] == {
        "start": 1.0,
        "end": 2.0,
        "label": "noise",
        "track": "background",
    }
    assert (await client.get(export_url(task, format="vtt"))).status_code == 422  # no text in a segmentation


async def test_a_transcription_goes_to_webvtt_files_in_a_zip(client, sounds) -> None:
    task = await make(client, sounds, "audio_transcription", labels=[{"name": "ada"}, {"name": "eve"}])
    ada, eve = (x["id"] for x in task["labels"])
    sent = [region(eve, 1.5, 2.0, text="a <b> & c"), region(ada, 0.5, 1.25, text="hello\n\nthere")]
    assert (await put(client, task, sent)).status_code == 200
    made = await client.get(export_url(task))
    assert made.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(made.content)).namelist()
    assert names == ["task/train/a.wav.vtt"]
    vtt = zipfile.ZipFile(io.BytesIO(made.content)).read(names[0]).decode()
    assert vtt == (
        "WEBVTT\n\n"
        "00:00:00.500 --> 00:00:01.250\n<v ada>hello\nthere\n\n"
        "00:00:01.500 --> 00:00:02.000\n<v eve>a &lt;b&gt; &amp; c\n\n"
    )
    srt = zipfile.ZipFile(io.BytesIO((await client.get(export_url(task, format="srt"))).content))
    assert (
        srt.read("task/train/a.wav.srt")
        .decode()
        .startswith("1\n00:00:00,500 --> 00:00:01,250\nada: hello\nthere\n\n2\n")
    )
    csv = (await client.get(export_url(task, format="csv"))).text.splitlines()
    assert csv[0] == "file,split,onset,offset,label,track,text"
    rttm = (await client.get(export_url(task, format="rttm"))).text.splitlines()
    assert rttm[0].endswith("ada <NA> <NA>")


async def test_the_first_answer_counts_unless_an_annotator_or_the_consensus_is_asked(client, sounds, db, login) -> None:
    await share(db, "ada/birds", "u2", "annotator")
    await share(db, "ada/birds", "u3", "annotator")
    task = await make(client, sounds, "audio_segments")
    bird, noise = (x["id"] for x in task["labels"])
    for who, regions in (
        ("u1", [region(bird, 0.0, 2.0)]),
        ("u2", [region(noise, 0.2, 2.2), region(noise, 2.3, 2.5)]),
        ("u3", [region(bird, 0.1, 2.1)]),
    ):
        login(who, who)
        await put(client, task, regions)
    login("u1", "u1")
    first = (await client.get(export_url(task))).text.splitlines()
    assert first[1:] == ["train/a.wav,train,0,2,bird,Track 1"]
    mine = (await client.get(export_url(task, annotator="u2"))).text.splitlines()
    assert mine[1:] == ["train/a.wav,train,0.2,2.2,noise,Track 1", "train/a.wav,train,2.3,2.5,noise,Track 1"]
    agreed = (await client.get(export_url(task, consensus="true"))).text.splitlines()
    assert agreed[1:] == ["train/a.wav,train,0.1,2.1,bird,Track 1"]
    assert (await client.get(export_url(task, consensus="true", annotator="u2"))).status_code == 422
    login("u2", "u2")
    assert (await client.get(export_url(task))).status_code == 403


async def test_an_answer_to_a_sound_that_changed_is_not_exported(client, sounds, db) -> None:
    from sqlalchemy import update

    from app.models import Annotation

    task = await make(client, sounds, "audio_segments")
    bird = task["labels"][0]["id"]
    await put(client, task, [region(bird, 0.0, 1.0)])
    await db.execute(update(Annotation).values(text_sha256="0" * 64))
    await db.commit()
    assert (await client.get(export_url(task))).text.splitlines() == ["file,split,onset,offset,label,track"]


async def test_a_series_is_exported_in_places(client, series) -> None:
    task = await make(client, series, "timeseries_segments")
    bird = task["labels"][0]["id"]
    assert (await put(client, task, [region(bird, 0, 1)])).status_code == 200
    lines = (await client.get(export_url(task))).text.splitlines()
    assert lines[0] == "series,split,start,end,label,track"
    assert lines[1].endswith(",train,0,1,bird,Track 1")
    assert json.loads((await client.get(export_url(task, format="json"))).text)[0]["series"]
