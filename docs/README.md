# Documentation

How MyHug is built and how each part works. For what it is and how to start it, read the [README](../README.md)
([en français](../README.fr.md)).

## Running and developing

| | |
|---|---|
| [Getting started](getting-started.md) | The layout of the repository, starting it locally, making a copy of it |
| [Backend](backend.md) | The layers, the configuration, the database and migrations, object storage, tests, the OpenAPI schema and what is generated from it |
| [Frontend](frontend.md) | Structure, routing, layouts, translations |
| [Authentication](authentication.md) | The login (a backend for the frontend), access tokens for programs, the login page theme |
| [The worker](worker.md) | The service that reads files and computes the metrics of evaluations |
| [Releases](releases.md) | Conventional commits, release-please, the images |
| [Deployment](deployment.md) | Deploying the images to a VPS with docker compose, Caddy and GitHub Actions (in French) |
| [Feedback](feedback.md) | Bugs, ideas and questions from the app: the API and the screens |
| [Notifications](notifications.md) | The badge and the list: the API and the screens |

## How the platform works

Written in French, one file for each part of the product.

| | |
|---|---|
| [Datasets](backend-datasets.md) | Datasets, versions, uploads, the Parquet copies, the worker |
| [Models](backend-models.md) | Models, versions, code, serving, evaluations |
| [Collections](backend-collections.md) | Selections of datasets and models: rights, addresses, the API |
| [Annotation of text and tables](backend-tabular-annotation.md) | Tasks, answers, schemas of columns, review of cells |
| [Sounds, videos and series](backend-timed-media.md) | Segments, transcription, agreement, consensus, tracking |
| [Pre-annotation](backend-preannotation.md) | Proposals, preannotators, the queue of work, privacy and trust |
| [Training](backend-training.md) | Trainers that register themselves, and the queue of training jobs |
| [Quels modèles pour pré-annoter](preannotation-models.md) | Par quel modèle commencer pour chaque type de tâche, ce qu'il demande, comment en choisir un autre |
| [Images](image-annotation-ideas.md) | Ideas and choices for the annotation of images |

The [SDK](../sdk/README.md) and the [Helm chart](../helm/README.md) have their own README.

To contribute, read [CONTRIBUTING.md](../CONTRIBUTING.md): the conventions of issues, commits and pull requests.
