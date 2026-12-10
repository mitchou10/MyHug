# myhug

The Python SDK of the platform: datasets and models from code, with transfers that resume. It is versioned and tagged
with the rest of the repository but not published anywhere (no PyPI): install it from the repository,
`uv pip install ./sdk`.

```python
from myhug import Client

with Client("https://myhug.example", token="mh_...") as client:  # or MYHUG_URL and MYHUG_TOKEN
    for dataset in client.datasets.list(q="sentiment"):
        print(dataset.owner, dataset.name, dataset.rows)
    for model in client.models.list(task="ner"):
        print(model.owner, model.name, model.version)
```

`AsyncClient` is the same for asyncio: `async with AsyncClient(...) as client`, `await client.datasets.get(...)`,
`async for row in dataset.iter_rows()`, `async with dataset.new_version() as v`. Everything below exists in both.

A token is made on the *Access tokens* page of the app. It acts as you, with your rights on the data, `read` or
`write`, never as an administrator. It is sent over HTTPS only (or to `localhost`): `allow_insecure=True` is for a
network you trust.

## Datasets

```python
dataset = client.datasets.get("ada/sentiment")  # or client.datasets.create("reviews", modality="text")
dataset.splits  # ['test', 'train']
dataset.files(split="train")  # the files of a split, with their fingerprints

# The raw files, with the path they have in the dataset (by default in ~/.cache/myhug).
dataset.download("data/", split="train")  # a split; or path="data/train.csv"; or everything
for row in dataset.iter_rows("train"):  # one dict by row, file after file
    ...
for row in dataset.iter_rows("train", streaming=True):  # read from the storage as it arrives, kept nowhere
    ...
```

`iter_rows` reads csv, tsv and jsonl, and Parquet with `pip install "myhug[parquet]"`. Cells are typed as the platform's
preview types them (a csv cell is the integer, the float or the boolean it looks like, an empty one is `None`).

- By default each file is downloaded first (and kept, so the next read is from disk).
- With `streaming=True` nothing is kept on disk. A table the platform has made a **copy in Parquet** of (the files with
  `columnar=True` in `dataset.files()`) is read from that copy by ranges, one group of rows at a time: the memory is a
  group, a file of any size works, and stopping early costs only what was read. Without a copy, a csv, tsv or jsonl file
  is read as text while it arrives. The copy is typed from every row of the file, so a column that mixes types is text
  there (the same as the preview of the platform).
- A Parquet file is read by ranges too when streaming, and downloaded first otherwise.

Who has access: `dataset.members()`, `dataset.set_member("user-id", "annotator")` (`reader`, `annotator`, `maintainer`),
`dataset.remove_member("user-id")`: only for the people who can edit the dataset.

A dataset is **never changed in place**: changing it makes a new version, which keeps everything the one before had
except what you add, replace or remove.

```python
with dataset.new_version(message="fix labels") as version:  # nothing is sent if the block raises
    version.add("train.csv", "data/train.csv")  # a file, and the path it will have
    version.remove("data/old.csv")
dataset.upload_file("README.md")  # one file, one version
dataset.upload_folder("my-data/", delete=True, wait=True)  # what the folder holds: only the difference is sent
dataset.wait()  # until the platform has read the files (VersionFailed if not)
```

`upload_folder` sends what is new or changed (same SHA-256 means the same file), takes out what the folder no longer has
only with `delete=True`, and makes **no version** when nothing changes (it returns `None`). `prefix="images"` keeps it to
one folder of the dataset. A `.git`, `.DS_Store`, `__pycache__` and `*.part` are not sent (`ignore=` changes that).

## Models

```python
model = client.models.create("ner", tasks=["ner"], inputs=["text"])
model.upload_version(
    ["model.safetensors"], code={"url": "https://github.com/me/ner", "ref": "main"}, message="v1", wait=True
)
model.upload_version(folder="checkpoint/")  # or only code=..., or remove=[...]
model.versions()
model.files()
model.download("out/")  # the latest version by default; version=3, path="config.json"
model.predict("Le tribunal de Lyon...")  # only if the model is served
```

A version is files, a reference to code, or both. The reference is only a link: the platform pins it to its exact commit
(`version.code.sha`, `version.code.state`).

## Publishing a version in one call

`model.publish(...)` registers a version with everything the platform keeps of it: its files, its contract, what it
was made with, the datasets it was trained on, and the metrics you measured elsewhere.

```python
from myhug import Declared, Param, Trained

model = client.models.get_or_create("ada/mood", tasks=["classification"], inputs=["text"])
model.publish(
    files="./out",  # a folder (or a file, or a list of files), sent in parts to the store
    version="1.2.0",  # the label you give it; the platform numbers the version
    input={"text": "text"},  # the contract: what it takes...
    output={"task": "classification", "labels": ["pos", "neg"]},  # ...what it gives...
    params=[Param("threshold", float, default=0.5)],  # ...what can be set when calling it
    hyperparameters={"lr": 3e-5, "epochs": 4},
    trained_on=[Trained("ada/reviews", version=3, split="train", rows=8000)],
    metrics=[Declared("ada/reviews", version=3, split="test", accuracy=0.91, f1=0.88)],
)
```

| Field | What the platform does with it |
| --- | --- |
| `files`, `code` | The files go straight to the storage in parts; `code` is only a link, pinned to a commit afterwards. |
| `version` | A label, unique in the model. **With a label the call can be played twice**: the version that is there is kept, and only what is missing (an evaluation) is added. Without one, a finished call made again makes a new version. |
| `input`, `output`, `params` | The contract, set now and never changed (a new contract is a new version). |
| `hyperparameters` | A record of what it was made with, not a contract. |
| `trained_on` | Links to datasets: each must exist, in that version, and be readable by you. A private one is shown as "a private dataset" to people who cannot read it. |
| `metrics` | Evaluations made elsewhere, registered as **declared**: the platform did not compute them and says so. A metric that is not one of the task starts with `x_`. To have the platform compute them, use `model.evaluate(...)`. |

Everything that can be known to be wrong is checked **before anything is sent**, and told at once:

```python
try:
    model.publish(files="./out", metrics=[Declared(rmse=1.0)])
except errors.InvalidPublish as error:
    print(error.problems)  # ["metrics[0]: rmse is not a metric of classification: use accuracy, ..."]
```

`dry_run=True` stops after the checks and returns what would be sent. An interrupted upload goes on from the parts that
are in the store when the call is made again. `wait=True` (the default) returns when the platform has read the files.
`AsyncModel.publish` is the same call for asyncio. It returns a `Published` (the `version`, the `evaluations` registered, and
`created`: whether the version is new).

## Collections

A collection is a selection of datasets and models, in an order, with a note on why each is there. It holds references
(`owner/name`), never copies. A private collection is its owner's alone, and only its owner changes a collection.

```python
for c in client.collections.list(owner="ada", sort="likes"):  # also q=..., holds=("model", "lab/mood")
    print(c.owner, c.slug, c.title, c.items_count, c.likes)

c = client.collections.create("Sentiment in French", description="Start here.", visibility="private")
c.add("dataset", "ada/reviews", note="The starting point.")  # one you cannot see is refused (Invalid)
c.add("model", "lab/mood")
c.set_note("model", "lab/mood", "The most precise.")
c.move("model", "lab/mood", 0)  # 0 is the first place
c.reorder([("dataset", "ada/reviews"), ("model", "lab/mood")])  # the whole order, every item once
c.remove("model", "lab/mood")
c.update(visibility="public")  # title, description, visibility: the address never changes
c.like(), c.unlike()  # give how many people like it
c = client.collections.get("ada/sentiment-in-french")  # c.items, in order, c.info
c.delete()
```

`AsyncClient` has the same calls (`await`, and `async for` on `list`).

## Evaluations

The platform publishes **no number it did not compute**. You run your model where you like and send its **predictions**;
a worker of the platform computes the metrics against the ground truth of the dataset.

```python
# The platform defines the metrics of each task: ['accuracy', 'precision', 'recall', 'f1', 'auc'].
client.metrics.ids("classification")

model = client.models.get("me/ner")
predictions = [my_model(text) for text in test_texts]  # one for each item of the split, in its order

evaluation = model.evaluate(
    "classification",
    predictions,  # or the path of a .jsonl, .csv or .parquet file
    dataset="me/reviews",
    split="test",
    target_column="label",  # the column of the dataset with the right answer
    key_column="id",  # a column that says which item a prediction is about (empty: the position)
    note="my model, temperature 0",
    inference_seconds=watch.seconds,  # with myhug.Stopwatch() as watch: predictions = [...]
    hardware=True,  # read this machine
    wait=True,  # until the worker has computed the metrics
)
evaluation.results  # {'accuracy': 0.91, ...}: what you are allowed to see, see below

# The newest first. Also: model.evaluation(id), model.set_shown(id, [...]), model.delete_evaluation(id).
model.evaluations(task="classification")
```

- **How long it took, and on what.** Say how long your model took and where it ran, so that models can be compared on
  their cost too: `inference_seconds=` (`with myhug.Stopwatch() as watch: predictions = [...]`, then `watch.seconds`) and
  `hardware=True` to read this machine (processor, cores, memory, NVIDIA cards, system; `myhug.hardware.detect()` shows
  what would be sent), or a dict of your own. Nothing about the machine is sent unless you ask. The page shows it as
  **declared**: the platform cannot check it, unlike the time and the energy it measures when it runs a model itself.
- Only the people who can edit the model start an evaluation (`PermissionDenied` for the others), on any of its versions
  (the latest unless `version=`), against a dataset they can read.
- For now the platform computes the metrics of **classification** (and its variants: `row_label`, image, audio, video and
  time series classification), **regression** and **qa**, whose ground truth is a column of the dataset. For another
  task `evaluate` is refused with a sentence (`Invalid`), before anything is sent. The definitions of the metrics (macro
  averages, the clean-up of answers...) are in `docs/backend-models.md`.
- The predictions go **straight to the storage in parts**, like the files of a version. If it is interrupted, the error
  names the evaluation: `model.send_predictions(evaluation_id, predictions)` sends only the parts that are not there
  (the file must be the one that was announced, else `FileChanged`). `progress=` is called with the bytes sent.
- `wait=True` (or `model.wait_evaluation(id)`) waits for the worker: `EvaluationFailed` with its reason if the
  predictions do not match the split, `WaitTimeout` if it takes longer than `timeout`.
- Nothing you send is a metric, so a result cannot be made up; but nothing proves the predictions come from the model.
  The `source` of an evaluation says where they come from: `predictions` (you sent them), later `endpoint` and
  `inference` (the platform called or ran the model).
- A POST is never repeated by itself: if the answer is lost, look at `model.evaluations()` before starting again.
- A reader of the model gets only the metrics that were chosen (`shown`), and `hidden` says how many are left out.

## Proposals of a model, for annotation

The platform runs no model. Yours does, and you send what it says; people then validate, correct or reject each proposal
in the annotation space. A proposal is **never an answer**: it is not counted or exported until a person validates it.

```python
task = client.tasks.get("<task id>")  # or client.tasks.of("owner/name")
run = task.start_run("acme/sentiment", "v2", expected=3000)  # only the people who can edit the dataset

# A label by its name, a number with "value", the other tasks with "payload" as the API defines it.
sent = run.send_proposals(
    {"split": "train", "row_index": i, "label": label, "confidence": p}
    for i, (label, p) in enumerate(model.predict(rows))
)
sent.created, sent.replaced, sent.skipped, sent.rejected  # rejected: [(place, why)], the others are kept

run.finish()  # also run.stop(), run.resume(), run.refresh(), run.delete()
task.stats().models  # by version: decided, accepted, edited, rejected, score, mean_edit_score
```

- Proposals go in **batches** (`batch_size=`, 1000 by default, 2000 at most). Sending a row again replaces what the run
  said of it, so a call that failed halfway is made again as it was. A row somebody already decided on is left as it is.
- `run.delete()` removes the proposals. The answers people made, their decisions and the statistics stay.
- `task.stats()` tells how each **version** of a model fared: kept as it was, corrected (`mean_edit_score`: how much was
  redone, 0 to 1), rejected. An annotator sees only their own decisions (`mine_only`).

## Writing a preannotator

A **preannotator** is a program that registers itself, says what it can do, and takes the work: nothing has to reach
your machine. The SDK gives only the contract; you write the model.

```python
from myhug import Failed, Param, Preannotator, serve


class Mood(Preannotator):
    name = "ada/mood"  # `owner/name`: the owner is the person who runs it
    version = "1.0"
    task_types = ("classification",)  # classification, ner, qa, row_label, regression, cell_review, image_*
    max_batch = 50  # the most items it takes at once
    params = (Param("margin", "number", default=0.0, min=0, max=1),)  # what a person may set

    def setup(self) -> None:  # once, before it registers: load the model here
        self.model = load_model()

    def predict(self, task, items):  # one result for each item, in the same order
        out = []
        for item in items:  # item.ref, item.text, or item.row (the cells by column name)
            if not item.text:
                out.append(Failed("The text is empty"))  # this item only: the others are kept
            else:
                out.append(task.label(self.model(item.text), confidence=0.9))
        return out


serve(Mood())  # or: await aserve(Mood(), AsyncClient())
```

- **What `serve` does**: registers (what it says replaces what it said), sends a heartbeat every 30 s even while
  `predict` works, takes a batch, calls `predict`, sends the results, asks again (waiting `poll_every` when there is
  nothing to do), waits for a server that is busy, and on SIGINT or SIGTERM finishes its batch and leaves the registry.
  A batch whose lease ended is dropped (the rows went elsewhere). It returns what it did (`Served`). Without a client it
  reads `MYHUG_URL` and `MYHUG_TOKEN`.
- **The results**, built from the task so that you never write the JSON of an answer. Labels are given by **name**.

  | `task.type` | helper |
  |---|---|
  | `classification`, `row_label` | `task.label("pos", confidence=0.9, reason=None)` |
  | `regression` | `task.value(4.5)` |
  | `ner` | `task.entities([(start, end, "label"), (start, end, "label", value)])` (offsets of characters, the end excluded) |
  | `qa` | `task.answers([{"question": …, "answer": …}])`, or `"answer_span": (start, end)`, `"sources": [(start, end)]` |
  | `cell_review` | `task.cells([(column, "issue label"), (column, "issue label", corrected_value)])` |
  | `image_classification` | `task.label("stop")`, or `task.multilabel(["red", "round"])` when `task.config["multiple"]` |
  | `image_caption` | `task.describe(["A red stop sign"])` (1 to 10 descriptions) |
  | `image_vqa` | `task.answers([{"question": "What does it say?", "answer": "stop"}])` (typed answers, no passages) |
  | `image_detection` | `task.boxes([(x1, y1, x2, y2, "stop")])` (fractions of the image, from 0 to 1) |
  | `image_segmentation` | `task.polygons([([(x, y), (x, y), (x, y)], "stop")])` (3 points or more) |
  | `image_polyline` | `task.lines([([(x, y), (x, y)], "road")])` (2 points or more) |
  | `image_keypoints` | `task.keypoints([(0, "head", x, y), (0, "foot", x, y, True)])` (instance, label, point, hidden) |
  | `column_schema` | `task.column(item, type="amount", role="feature", unit="EUR", formats=[...], description="...")` |
  | `audio_classification`, `video_classification` | `task.label("bird")`, or `task.multilabel([...])` |
  | `audio_caption`, `video_caption` | `task.describe(["a dog barks"])` |
  | `audio_segments`, `video_segments` | `task.segments([(0.5, 1.5, "bird")])` (start and end in seconds, label) |
  | `timeseries_classification`, `timeseries_caption`, `timeseries_segments` | the same as for sounds, `task.label`, `task.describe`, `task.segments([(2, 8, "odd")])`: but a stretch is in **points**, one at least |
  | `audio_transcription` | `task.transcript([(0, 2.4, "hello there")])` (a dict adds `label`, `track`, `reason`) |
  | `video_tracking` | `task.tracks([("car", [(0, (0.1, 0.1, 0.4, 0.4)), (2.5, (0.5, 0.5, 0.9, 0.9), True)])])` (label, keyframes: time, box, hidden from then on) |

  An item that cannot be done is `Failed("why")`. `predict` may also be `async def` (with `aserve`, a plain function is
  run in a thread). `task.params` holds the parameters of the run, defaults filled in; `task.type`, `task.labels`
  and `task.config` say what the task is.
- **What fails, and what does not**: an item whose result is not valid for the task fails, alone. If `predict` raises
  or does not give one result for each item, the batch fails (each item with the reason) and `serve` goes on. A wrong
  token stops it.
- **Try it without the server**: `dry_run` calls `predict` on texts or rows and checks the results as the platform will.
  It raises `InvalidResult` telling every problem.

  ```python
  mood = Mood()
  mood.dry_run(mood.task("classification", ["pos", "neg"]), ["a great film", "dull"])
  mood.dry_run(mood.task("cell_review", ["outlier"]), [{"price": 5, "qty": 500}])  # a row: {"column": value}
  ```
- **Images**: a task on images gives `item.image`, with `path`, `width`, `height` and `content_type`. `item.image.read()`
  (or `await item.image.aread()`) is the file: the address is signed by the storage, opens this image only, and stops
  working a little after the lease ends. Only `http` and `https` addresses are read. `dry_run` takes files
  (`Path("a.png")`) or `Image(url)`; a task that describes the columns gives `item.column` (the `name`, the `dtype`, what the
  dataset says of it and a few different `values`: never the whole table), and `dry_run` takes `Column(...)`. Shapes and points are fractions of the image (the top left corner is 0, 0);
  `item.image.fractions([(x, y), ...])` turns pixels into fractions. A person corrects them in the annotation space, and
  the effort counts a shape as kept when it overlaps the one drawn by half or more (a line, when it follows it closely;
  a point, when it moved by less than 2 % of the image).
- **Sounds and videos**: a task on a sound or a video gives `item.media`, with `path`, `duration_s`, `content_type`,
  and `sample_rate`, `channels`, `fps`, `width`, `height` when known. `item.media.read()` (or `await
  item.media.aread()`) is the file, from a signed address like the one of an image. Times are in seconds from the start of
  the file; a stretch is at least 0.05 s long and ends within the file (the server refuses the others when a person
  validates them). `dry_run` takes `Media(url, duration_s=...)` or `Media.of_file(path, duration_s)`. The effort counts a
  stretch as kept when one of the person's overlaps it by half or more (with the same label); in a transcription, how
  much of its text was redone.
- **Series**: a task on series gives `item.series`, with `key`, `points`, `time_column`, `start`, `end`, `freq` and
  `value_columns`, and `item.series.read()` is the **file** the series is read from (a CSV or a Parquet file), from a
  signed address like the one of an image: the platform sends no points, so a model reads the columns it wants. A
  stretch is `(start, end, "label")` in points, counted from 0, at least one point long and ending at the last point
  (`points - 1`) at the latest. `dry_run` takes `Series(url, points=...)` or `Series.of_file(path, points)`.
- **Interactive** (one click, one outline): a preannotator of `image_detection` or `image_segmentation` that sets
  `interactive = True` and writes `outline(task, image, prompt)` answers a person who clicks an object, while they wait
  (a few seconds: the platform gives up after 20 s). `prompt.clicks` are fractions of the image (`positives` are on the
  object, `negatives` off it), `prompt.box` is `(x1, y1, x2, y2)`, `prompt.label` the label they chose, and
  `prompt.pixels(image)` gives the same in pixels. Give back `[(x, y), ...]` in fractions (3 points at least) or
  `Failed("why")`; the person sees the reason. `serve` answers the calls in another thread, so `outline` may run while
  `predict` works on a batch (`aserve` runs it in a thread too). The result is a draft of the person, not a proposal:
  nothing is counted for the model. The usual trust rules hold: the image goes to a preannotator of somebody else only
  when the dataset's owner allows it. See `examples/outline_from_click.py`.
- **Adapters**: the glue to call a model, so that a preannotator over CLIP, a detector or an LLM is a few lines. The SDK
  depends on no model: an adapter takes **your function** and gives what `predict` must give, one result for each item
  (an item that goes wrong is `Failed`, alone).

  | family | adapter | your function |
  |---|---|---|
  | CLIP, SigLIP | `ZeroShot(score, template="a photo of {}")` | `score(image_bytes, prompts) -> probabilities` |
  | Grounding DINO, OWL-ViT | `Grounding(detect, threshold=0.3)` | `detect(image_bytes, prompts) -> [(box, prompt, score)]` |
  | YOLO, DETR | `Detector(detect, classes)` | `detect(image_bytes) -> [(box, class, score)]` |
  | Mask2Former... | `Segmenter(segment, classes)` | `segment(image_bytes) -> [(points, class, score)]` |
  | an LLM | `LLM(complete, instructions="")` | `complete(prompt) -> text` holding a JSON object |

  Boxes and points are in pixels (`pixels=False` for fractions). `LLM` answers `classification`, `row_label`, `ner`
  (give the passage, the offsets are found in the text), `qa` and `cell_review`. A model with its own classes is mapped
  to the labels of the task by a `ClassMap`, set once as a parameter: `"person=human, car=vehicle, bus=-"` (`-` leaves a
  class out; a class with the name of a label goes to it). What maps to nothing is left out and said once in the logs
  (`classes.left_out` counts it). See `examples/model_adapters.py`, tried with stubs through `dry_run`.
- **Trust**: run it with a token of the **Preannotator only** scope (made in your tokens page): it can register your
  preannotators, take their work and send their results, and read nothing else. The rows of a dataset go to a
  preannotator that somebody else runs only when the dataset's owner allows it (off by default); a preannotator only
  receives the rows of the runs launched for it, under a lease, and cannot send results for a lease it does not hold.
- **Give it work**: `task.give("ada/mood", params={"margin": 0.2}, selection="sample", size=100, seed=7)` (selections:
  `unannotated`, the default, `all`, `sample`). The proposals appear in the annotation space like any other.
- Working examples in [`examples/`](examples): `classify_text.py`, `find_entities.py`, `review_cells.py`,
  `describe_images.py`, `outline_images.py`, `model_adapters.py`, `describe_columns.py`, `mark_sounds.py`, `mark_series.py`, `outline_from_click.py`. Video tracking and series come with their own tasks (#125).

## Writing a trainer

A trainer is a program that trains models on the answers of a task: a script, a job on a GPU machine, a worker. The platform
runs no training; the trainer **comes to take** the jobs (it needs no open port), and the SDK gives only the contract.
You write `train(job)`; `serve_trainer` registers it, says it is there while it trains, takes a job, downloads the rows,
calls `train`, sends the model and the predictions, and leaves on a signal.

```python
from myhug import Param, Trainer, serve_trainer


class Mood(Trainer):
    name = "ada/mood"  # `owner/name`: the owner is the person who runs it
    task_types = ("classification",)  # also: row_label, regression, ner, qa
    params = (Param("epochs", "integer", default=5, min=1, max=100),)

    def train(self, job):
        model = fit(job.train, epochs=job.params["epochs"])  # each row has .text and .label (.value for a regression)
        job.report(step="fitted", progress=0.5, loss=0.12)  # says how far it is; raises Stopped if a person stopped it
        model.save("out/")  # where the model goes: a file or a folder
        job.predict_validation(lambda rows: [job.task.label(model.predict(r.text)) for r in rows])
        return "out"


serve_trainer(Mood())  # `await aserve_trainer(Mood())` with asyncio
```

- `job.train` gives the rows to learn from (each with its `answer`) and `job.validation` the rows held out, **with no
  answer**: predict them with `job.predict_validation(fn)` (or return `Artifact(path, predictions=[...])`). Both are read
  from a file, row by row, and are also `to_pandas()` / `to_arrow()` when those are installed.
- **The platform computes the score**, from the answers it keeps of the held-out rows. A trainer sends predictions, never
  a metric; what `job.report` says is shown as declared by the trainer. NER and question answering are learnt but not
  scored yet: `predict_validation` is not needed for them.
- The time, the hardware (`hardware.detect()`) and the energy (CodeCarbon, if installed) of the run are read for you and
  sent as declared. `Artifact(path, code={"url": "https://github.com/...", "ref": "..."})` adds a link to the code.
- A job that raises fails with the reason; a job a person stopped ends cleanly (`job.stopped`, or `Stopped` from `report`);
  a crash leaves nothing stuck: the lease ends and the job goes back to the queue.
- **Serve what it made**: write `load(self, directory)` (it gets the files of a version, downloaded, and gives
  `predict(task, items)` as a preannotator writes it). The trainer then also registers as a preannotator **under the same
  name**: a person can ask it, from the training window, to propose answers for the rows nobody answered with a version it
  made. The proposals are told by that model and version in the statistics; a person still decides each one.
- **Trust**: run it with a token of the **Trainer only** scope (made in your tokens page): it registers your trainers,
  takes their jobs and sends their progress and results, and reads nothing else. The rows **and the answers** of a
  dataset go to a trainer that somebody else runs only when the dataset's owner allows it, with a switch of its own
  (off by default, apart from the one of the preannotators), and a private dataset only goes to one you run. The
  answers of the held-out rows never leave the platform. The addresses of the files work for the lease only.
- `trainer.dry_run(trainer.task("classification", ["pos", "neg"]), [("great film", "pos"), ...])` trains on a few rows in
  memory, with no server, and checks that what comes out is of the right shape.

`examples/train_text_classifier.py` (TF-IDF and a linear model) and `examples/train_regression.py` run with nothing to
install; to wrap a GPU training (a fine-tuned encoder, GLiNER, an image classifier) keep the same few lines.

## Serving a model

A model that answers calls is a program like the others: the platform runs no inference, the program **comes to take** the
calls (it needs no open port: a GPU box behind a firewall, a laptop, a cluster with no address). You write `predict`;
`serve_model` registers the program as a runtime of the model, says it is there with a heartbeat, asks for calls, calls
`predict`, sends the answer or the reason of the failure, and leaves on a signal.

```python
from myhug import ModelRuntime, serve_model


class Mood(ModelRuntime):
    name = "ada/mood"  # the model: `owner/name`
    versions = ("latest",)  # numbers of the model, or `latest`
    max_calls = 4  # the most calls it takes at once, each in a thread of its own

    def load(self, version, directory):  # optional: the files of a version, downloaded under `directory`
        self.weights[version] = read(directory / "weights.json")

    def predict(self, version, inputs, params):  # one call: the input of the contract, the output of the contract
        return {"label": classify(self.weights[version], inputs["text"])}


serve_model(Mood())  # `await aserve_model(Mood())` with asyncio
```

- `inputs` follows the input of the contract of the version (#197): an object with one value for each field. `params` are
  what the call set, completed by the defaults of the contract. The platform checks both before the call is queued, and
  checks the answer: one that does not follow the output of the contract fails the call and the caller never gets it.
- **The files** of a version are downloaded (resumed, checked) the first time a call for it arrives, and `load(version,
  directory)` is called once for each version, so one version is served as well as several. A program with no `load`
  downloads nothing.
- A call that raises fails with the reason, which the caller reads; the others go on. A call that took too long goes back
  to the queue when its lease ends (the heartbeat renews it while the program lives), and the answer is then refused.
  A server that is busy or away is waited for.
- `runtime_name` says how the program is called among the runtimes of the model (by default its class and the machine, so
  two programs do not replace each other); registering again replaces what it said before.
- Run it with a token of the **Model server only** scope (made in your tokens page): it registers your runtimes, takes their
  calls and answers them, and reads the versions and files of models to load them, nothing else. A person who cannot edit the
  model may serve it only when the model allows it (`allow_external_runtimes`, off by default): the inputs go to them.
- `Mood().dry_run(1, "a great film", contract=model.version(1).contract)` calls `predict` once with no server (on an
  example of the input when none is given) and checks the answer as the platform will; it raises `InvalidAnswer` telling
  every problem.
- A trainer does not serve its model: training and serving are two programs, each with its own resources. A model a
  trainer made is served by a `ModelRuntime` like any other (the trainer's `load` only feeds its companion preannotator).

`examples/serve_model.py` runs with nothing to install.

## What the core does

- **Errors are exceptions** (`myhug.errors`): `AuthenticationError`, `PermissionDenied`, `NotFound`, `Conflict`,
  `Invalid`, `RateLimited` (with `retry_after`), `ServerError`... all `ApiError` with the `status_code` and the sentence
  of the API. None holds the token, a header or a signed address.
- **Retries**: a read, a put or a delete is tried again (3 times, 0.5 s, 1 s, 2 s with jitter, or what `Retry-After`
  says, 30 s at most) when the server is busy (429, 502, 503, 504) or cannot be reached. A POST is never tried again by
  itself.
- **Lists** come in pages and are read as the loop goes.
- **Two HTTP clients**: one for the API (with the token), one for the storage (the signed addresses the API gives):
  the token never goes to the storage.
- **Uploads** (`myhug/_upload.py`): announce, send each part straight to the storage (3 at a time, each with its own
  signed address, 3 tries), complete. The id of an unfinished upload is kept in `~/.cache/myhug/uploads` (or
  `MYHUG_CACHE`): run the same call again and only the parts that are not in the storage are sent. A file the platform
  already holds (same SHA-256) is not sent.
- **Downloads** (`myhug/_download.py`): the API answers with a redirection to a signed address; the bytes are streamed
  to a `.part` file, resumed with `Range` if it was interrupted, checked against the size and the SHA-256 before they
  are kept, and a file with a fingerprint the machine already holds is not fetched again (`~/.cache/myhug/blobs`).

The models of what the API sends (`myhug/_models.py`) are generated from `openapi.json` at the root of the repository:

```bash
uv run python scripts/generate.py          # after the API changed (and `backend/scripts/export_openapi.py`)
uv run python scripts/generate.py --check  # what CI runs
```

## Development

```bash
uv sync
uv run pytest --cov     # no network: the platform is in memory (tests/fake.py)
uv run ruff check . && uv run ruff format --check . && uv run ty check myhug
```
