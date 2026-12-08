# Quels modèles essayer pour pré-annoter

La plateforme ne livre aucun modèle et n'en lance aucun : un **préannotateur** est un programme que vous faites tourner
vous-même avec le [SDK](../sdk/README.md) (`serve`), qui prend le travail demandé et renvoie des propositions. Les
[adapters](../sdk/README.md) écrivent la colle pour chaque famille de modèles. Cette page dit, pour chaque type de
tâche, **par quel modèle commencer**, ce qu'il demande, et comment en choisir un autre.

> **Ce que cette page ne dit pas** : aucun chiffre de taux d'acceptation ou d'effort n'est donné ici. Ils dépendent de
> vos données et de vos labels, et personne n'en a mesuré sur la plateforme pour ces modèles. Les besoins matériels sont
> des ordres de grandeur, à vérifier chez vous. Les exemples de code sont des **esquisses** : les tests du SDK
> (`sdk/examples/model_adapters.py`) tournent avec de faux modèles, pas avec ces bibliothèques.

## Par où commencer

| Tâche | À essayer d'abord | Ensuite | Adapter |
|---|---|---|---|
| `classification`, `row_label` | un LLM, zéro ou quelques exemples | un encodeur fin-tuné (BERT, DeBERTa, CamemBERT) | `LLM` |
| `ner` | GLiNER (les labels sont des prompts) | spaCy, CamemBERT-NER, un LLM | `LLM`, ou `task.entities` |
| `qa` | un LLM qui écrit les paires | un modèle de QA extractif | `LLM` |
| `regression` | un XGBoost ou LightGBM appris sur les réponses déjà faites | un LLM | `task.value` |
| `cell_review` | des règles et un détecteur d'anomalies | un LLM pour la correction | `LLM`, ou `task.cells` |
| `column_schema` | un LLM qui lit les noms et des valeurs | — | `LLM` n'y est pas encore ; `task.column(item, ...)` |
| `image_classification` | CLIP ou SigLIP, zéro-shot | ViT ou ConvNeXt fin-tuné | `ZeroShot` |
| `image_caption`, `image_vqa` | Florence-2 ou PaliGemma | BLIP-2, Qwen-VL, LLaVA | `task.describe`, `task.answers` |
| `image_detection` | YOLO (classes du modèle) ou Grounding DINO (labels en prompts) | RT-DETR, OWL-ViT | `Detector`, `Grounding` |
| `image_segmentation` | Mask2Former (classes du modèle) | Grounded-SAM | `Segmenter` |
| `image_keypoints` | YOLO-pose ou RTMPose | ViTPose | `task.keypoints` |
| `image_polyline` | aucun modèle général | un modèle de votre domaine (routes, voies) | `Segmenter`, `task.lines` |
| `audio_classification`, `audio_caption`, `video_classification`, `video_caption` | un classifieur de sons (AST, CLAP en zéro-shot) ; un modèle vidéo-texte | Whisper pour décrire un discours | `task.label`, `task.describe` |
| `audio_segments`, `audio_transcription` | pyannote (qui parle quand), Whisper (le texte) | un détecteur de voix | `task.segments`, `task.transcript` |
| `video_segments`, `video_tracking` | un classifieur de scènes ; SAM 2 avec ByteTrack | un détecteur suivi image par image | `task.segments`, `task.tracks` |
| `timeseries_*` | Chronos ou MOMENT (anomalies, classes) | un détecteur de règles | `task.label`, `task.describe`, `task.segments` (en points) |

Les tâches sans modèle ci-dessus ont une raison écrite : `image_polyline` n'a pas de modèle général. Pour `column_schema`, le contrat existe (`task.column`, exemple
`describe_columns.py`) mais l'adapter `LLM` ne l'écrit pas encore : la fonction de votre modèle fait le prompt. Pour un clic ou une boîte sur une image (SAM), un
préannotateur déclare `interactive = True` et écrit `outline` (issue 171, `examples/outline_from_click.py`).

## Ce que chaque famille demande

Ordres de grandeur, pour décider où le faire tourner (**à vérifier chez vous**) :

| Famille | Matériel | Remarques |
|---|---|---|
| LLM par une API | aucun (CPU) | les textes de vos lignes partent chez le fournisseur : voir la confidentialité ci-dessous |
| LLM local, VLM (Florence-2, PaliGemma, Qwen-VL) | un GPU, de quelques à plusieurs dizaines de Go de mémoire | un lot de 8 à 16 éléments suffit (`max_batch`) |
| CLIP, SigLIP | le CPU suffit pour de petits jeux, un GPU accélère | les noms des labels sont les prompts : ils doivent être parlants |
| YOLO, RT-DETR | le CPU pour les petites versions, un GPU sinon | les classes du modèle sont celles de son entraînement : à lier à vos labels (`ClassMap`) |
| Grounding DINO, OWL-ViT | un GPU conseillé | les labels sont ce qu'on cherche : un label vague donne des boîtes vagues |
| GLiNER, spaCy, CamemBERT | le CPU suffit | |
| XGBoost, LightGBM | le CPU | à apprendre vous-même sur les réponses déjà faites (la plateforme n'entraîne pas) |

## Le geste, avec un exemple

Un préannotateur sur CLIP tient en quelques lignes : l'adapter prend **votre fonction** de score.

```python
import io
import open_clip, torch
from PIL import Image as PIL
from myhug import Preannotator, ZeroShot, serve

model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained="laion2b_s34b_b79k")
tokenizer = open_clip.get_tokenizer("ViT-B-32")


def scores(image: bytes, prompts: list[str]) -> list[float]:
    with torch.no_grad():
        picture = preprocess(PIL.open(io.BytesIO(image)).convert("RGB")).unsqueeze(0)
        a, b = model.encode_image(picture), model.encode_text(tokenizer(prompts))
        a, b = a / a.norm(dim=-1, keepdim=True), b / b.norm(dim=-1, keepdim=True)
        return (100 * a @ b.T).softmax(dim=-1)[0].tolist()


class Clip(Preannotator):
    name = "ada/clip"                 # `owner/name` : vous
    task_types = ("image_classification",)
    modalities = ("image",)

    def setup(self):
        self.classify = ZeroShot(scores, template="a photo of a {}")

    def predict(self, task, items):
        return self.classify(task, items)


serve(Clip())
```

Un détecteur avec ses propres classes (YOLO) se branche de la même façon, et les classes se lient aux labels par un
paramètre que la personne règle une fois en lançant le travail :

```python
from ultralytics import YOLO
from myhug import Detector, Param, Preannotator

yolo = YOLO("yolo11n.pt")


def detect(image: bytes):
    result = yolo(PIL.open(io.BytesIO(image)))[0]
    for box, score, cls in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(), result.boxes.cls.tolist()):
        yield box, result.names[int(cls)], score


class Yolo(Preannotator):
    name = "ada/yolo"
    task_types = ("image_detection",)
    modalities = ("image",)
    params = (Param("classes", "string", "person=human, car=vehicle", description="class=label, ... (- leaves out)"),)

    def predict(self, task, items):
        return Detector(detect, task.params["classes"], threshold=0.4)(task, items)
```

Ce qui ne correspond à aucun label est écarté et dit une fois dans les journaux. Pour essayer sans serveur :
`dry_run(task, ["a.png"])` (voir le README du SDK). Pour le lancer :
`MYHUG_URL=... MYHUG_TOKEN=mh_... python votre_preannotateur.py`, avec un jeton de portée « préannotateur », puis demandez-lui
le travail depuis l'espace d'annotation de la tâche.

## Choisir un autre modèle : les statistiques

Chaque proposition est décidée par une personne (gardée, corrigée, rejetée), et les décisions sont comptées **par modèle
et par version**. Pour comparer deux modèles ou deux versions :

1. Lancez-les sur **les mêmes lignes** : comparer sur des lignes différentes ne dit rien. `selection="sample"` avec la
   même `seed` tire les mêmes lignes parmi celles sans réponse, tant que personne n'a répondu entre les deux
   lancements ; sinon, `selection="all"`.
2. Faites relire une centaine de propositions de chacun (l'ordre par confiance aide à commencer par les plus incertaines).
3. Lisez le tableau de la fenêtre de pré-annotation (ou `GET /api/tasks/{id}/preannotations/stats`) : la part gardée telle
   quelle, corrigée, rejetée, l'**effort** (combien d'une proposition corrigée a été refait) et le score. Le tableau est
   aussi donné **par tranche de confiance** : il montre à partir de quelle confiance le modèle mérite d'être cru, donc
   quel seuil choisir.
4. Gardez celui dont le score est le plus haut pour ce type de tâche, sans oublier que l'échantillon est petit : le
   tableau dit « pas assez de décisions » en dessous de dix par modèle.

Les statistiques survivent à la suppression d'un traitement : un modèle essayé il y a un mois reste comparable.

## Confidentialité

Un préannotateur reçoit les lignes des traitements qu'on lui confie, et seulement elles (sous un bail). Un
préannotateur que fait tourner **une autre personne** ne reçoit les lignes d'un jeu de données que si son propriétaire
l'autorise (désactivé par défaut). Un modèle appelé par une API envoie ces lignes à son fournisseur : à vous de savoir si
vos données peuvent partir.
