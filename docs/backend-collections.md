# Les collections

Une **collection** est une sélection de jeux de données et de modèles, avec les raisons de les réunir. La plateforme la
garde (elle ne vit plus seulement dans le navigateur). Une collection tient des **références**, jamais des copies: la page
demande le jeu ou le modèle lui-même, et montre donc ce que celui qui regarde a le droit de voir.

Trois règles valent pour tout le chantier (épique #211):

1. Une collection tient des références `owner/name`, pas des copies.
2. **Une collection privée n'est vue que par son propriétaire** (pas même par un admin: elle n'est à personne d'autre), et un
   élément que le lecteur ne peut pas voir est montré comme manquant, jamais comme interdit.
3. **Le serveur décide qui change une collection**: son propriétaire, personne d'autre (pas de collaborateurs).

## Créer, lister, lire, changer, supprimer (issue #212)

Table `collections`: `id`, `owner` (l'espace de noms: le nom de la personne), `slug` (unique pour un propriétaire), `title`,
`description`, `visibility` (`public` ou `private`), qui l'a faite, dates. L'adresse est `{owner}/{slug}`.

- `GET /api/collections`: celles que je peux voir (les publiques et les miennes), la dernière modifiée d'abord. `q` cherche
  dans l'adresse, le titre et la description (un `%` ou un `_` se cherche tel quel), `owner` ne garde que celles d'une
  personne, `limit` et `offset` comme les autres listes.
- `POST /api/collections`: en mon nom. Le **slug vient du titre** (minuscules, chiffres, tirets, accents enlevés); s'il est
  pris, `-2`, `-3`… Un titre sans lettre ni chiffre est refusé (422); un titre dont rien ne s'écrit en lettres latines
  (`日本語`) donne `collection`. Deux demandes en même temps qui visent le même slug: la base tranche et la demande
  perdante reprend avec le suivant.
- `GET /api/collections/{owner}/{slug}`: une collection. La privée d'un autre répond **404**, comme si elle n'existait pas.
- `PATCH` change le titre, la description, la visibilité (au moins un champ, jamais `null`). **L'adresse ne change pas avec le
  titre**: un lien vers la collection doit continuer à marcher.
- `DELETE`: la supprime (et, à venir, ses éléments et ses likes).
- Qui peut changer: le propriétaire seul. Un lecteur d'une collection publique reçoit **403**, une privée qui n'est pas la
  sienne **404**, un admin n'a pas plus de droits qu'un autre.

## Les éléments (issue #213)

Table `collection_items`: la collection, le `type` (`dataset` ou `model`), la référence `owner/name` (en minuscules), la
`position` (0, 1, 2… sans trou), la `note` et la date d'ajout. Une référence est unique dans une collection (un jeu et un
modèle peuvent porter le même nom). Ce n'est **pas** une clé étrangère: un jeu ou un modèle qui devient privé ou qui est
supprimé reste dans la liste, et la page le montre comme manquant. Supprimer la collection supprime ses éléments.

- Le **détail** d'une collection (`GET`, et ce que rendent `POST` et `PATCH`) donne `items` dans l'ordre: la référence et la
  note, jamais une copie. La **liste** ne donne que `items_count`.
- `POST …/items` `{type, ref, note?}` ajoute à la fin (201). Refusé (422) si la personne ne voit pas ce jeu ou ce modèle (le
  privé d'un autre est comme s'il n'existait pas), si la collection est pleine (`COLLECTION_ITEMS_MAX`, 200), ou si la
  référence est mal écrite; refusé (409) s'il y est déjà.
- `PATCH …/items/{type}/{owner}/{name}` `{note?, position?}` écrit la note (vide: plus de note) et/ou déplace l'élément à une
  place (0 est la première); les autres gardent leur ordre. 422 hors des places, 404 s'il n'est pas dans la collection.
- `PUT …/items` `{items: [{type, ref}, …]}` remplace tout l'ordre d'un coup: il nomme chaque élément **une fois** et rien
  d'autre (422 sinon, rien ne change).
- `DELETE …/items/{type}/{owner}/{name}` l'enlève, les places se referment.
- Le propriétaire seul y touche (403 pour un lecteur, admin compris; 404 pour la privée d'un autre). Chaque changement met la
  collection en tête de la liste (`updated_at`).

## Les likes (issue #214)

- `PUT /api/collections/{owner}/{slug}/like` aime une collection, `DELETE` retire le like. Les deux sont idempotents et répondent `{liked, likes}`.
- Une collection privée ne peut être aimée que par son propriétaire (404 pour les autres, admin compris), comme pour la lire.
- `likes` (compteur dénormalisé, comme pour les modèles) et `liked_by_me` sont dans la liste, le détail et la réponse d'un changement.
- La liste accepte `sort=updated` (défaut) ou `sort=likes` (les plus aimées d'abord, puis les plus récentes).
- Rendre une collection privée garde ses likes; supprimer la collection supprime ses likes.

## L'écran (issue #215)

L'écran lit l'API (react-query, clés dans `features/collections/api/keys.ts`); le store en mémoire et ses trois collections d'exemple n'existent plus. Pour « Ajouter à une collection » et « Dans les collections » d'une page de dataset ou de modèle, la liste accepte `holds=dataset:owner/name` (ou `model:`): seulement les collections qui contiennent cet élément, parmi celles que la personne peut voir.

## Le SDK (issue #216)

`client.collections` (et `AsyncClient`): `list(q, owner, holds, sort)`, `get("owner/slug")`, `create(title, ...)`; sur une collection: `update`, `delete`, `like`, `unlike`, `add(type, ref, note)`, `remove`, `set_note`, `move`, `reorder`. Une collection relue après chaque changement d'élément, `c.items` est donc toujours dans l'ordre du serveur. Un type ou une adresse faux échoue avant l'appel (`ValueError`). Voir le README du SDK.
