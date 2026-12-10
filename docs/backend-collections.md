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

Pas encore: les éléments (#213), les likes (#214), l'écran qui s'en sert (#215), le SDK (#216).
