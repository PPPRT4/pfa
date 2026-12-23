# Contrat API — Second Brain v3

Le schéma à jour est disponible sur [FastAPI](http://localhost:8000/docs).

## Authentification

- Sur `main-demo`, `POST /guest` reçoit `{}` en JSON et ouvre le carnet invité du navigateur. La réponse a le même format que celle de `/login`. Le cookie HttpOnly `sb_guest` permet de retrouver le carnet pendant 30 jours après chaque appel. Le client doit accepter les cookies sur cette route.
- `POST /register` reçoit `username`, `email` et `password` (8 caractères minimum).
- `POST /login` reçoit `email` et `password` et renvoie `access_token`, `token_type`, `user_id` et `username`.
- Les routes suivantes exigent `Authorization: Bearer <access_token>`. Un jeton expire après une heure. Une note appartenant à un autre compte renvoie 404 pour les modifications et suppressions.

## Notes et conversation

| Route | Corps JSON | Réponse |
| --- | --- | --- |
| `POST /add-note` | `content`, `request_id` (UUID facultatif) | `status` et `data` contenant la note |
| `GET /notes` | Aucun | Liste des notes du compte |
| `PUT /notes/{id}` | `content` | Note mise à jour |
| `DELETE /notes/{id}` | Aucun | `status` vaut `deleted` ou `pending` |
| `POST /notes/{id}/retry` | Aucun | Relance une note en échec, sinon 409 |
| `GET /graph` | Aucun | Nœuds et relations du compte avec leurs sources |
| `POST /chat` | `prompt` | `answer`, `status`, `sources` |

Le contenu doit comporter de 1 à 800 caractères. Réutiliser le même UUID pour renvoyer un brouillon inchangé évite les doublons. Un contenu différent avec le même UUID renvoie 409.

```json
{
  "id": 42,
  "title": "Lecture",
  "content": "Lire Atomic Habits ce weekend",
  "topic": "Task",
  "createdAt": "2026-03-25T11:00:00+00:00",
  "apiStatus": "success",
  "revision": 1,
  "processingStatus": "completed",
  "aiResult": {
    "type": "Task",
    "summary": "Lecture prévue ce weekend",
    "keywords": ["Atomic Habits"],
    "atoms": [{
      "id": "42:1:0",
      "type": "Task",
      "text": "Lire Atomic Habits ce weekend",
      "evidence": "Lire Atomic Habits ce weekend",
      "entities": [{"name": "Atomic Habits", "key": "atomic habits", "type": "Other"}],
      "relationships": []
    }]
  }
}
```

Les types disponibles sont `Task`, `Bug`, `Idea`, `Reminder` et `Research`. Le statut `pending` indique que PostgreSQL a enregistré la modification et que la synchronisation des index reste à terminer.

Le champ `processingStatus` indique l’état du traitement en arrière-plan.
Il passe de `pending` à `processing`, puis à `completed` ou à `failed` après les tentatives.
Les notes antérieures à la migration restent en état `legacy` jusqu’à leur modification.
La suppression masque immédiatement la note et renvoie `pending` pendant le nettoyage.

Le chat et le graphe utilisent uniquement les révisions terminées du compte connecté.
`GET /graph` renvoie `nodes` et `links`. Les nœuds de note donnent `id`, `noteId` et `revision`.
Les entités donnent `id`, `label` et `type`. Chaque lien contient `source`, `kind`, `target` et
une liste `sources` de références `{noteId, atomId}` vers les preuves dans `aiResult.atoms`.

## Réponses du chat

Les réponses utilisent uniquement les notes indexées du compte et les faits fournis
dans le message courant. Le champ `status` vaut `supported`, `partial` ou `insufficient`.
Une réponse sans preuve renvoie `insufficient` avec une liste vide de sources.

```json
{
  "answer": "Lire Atomic Habits ce weekend",
  "status": "supported",
  "sources": [{
    "type": "note",
    "noteId": 42,
    "revision": 1,
    "title": "Lecture",
    "evidence": "Lire Atomic Habits ce weekend"
  }]
}
```

Une source du message contient uniquement `type` égal à `message` et `evidence`.
Si une note citée change pendant la réponse, le serveur renvoie 409.
En cas d’indisponibilité du reclassement Voyage, le serveur conserve les premières
notes vérifiées. Une panne du service de réponse renvoie 503.

### Progression facultative du chat

Le navigateur peut demander `Accept: application/x-ndjson` sur le même
`POST /chat`. Chaque ligne contient un objet JSON. Les événements `stage`
indiquent successivement `retrieve`, `rerank`, `select` et `validate`.
La dernière ligne contient soit la réponse vérifiée et `trace`, soit
`error` et `failed` si une étape échoue après le début du flux.
Les erreurs d’authentification et de quota précèdent le flux.

La trace fournit les durées en millisecondes, l’état du reclassement,
l’utilisation du modèle et les identifiants des documents retrouvés.
Chaque document indique sa révision, son rang éventuel et les identifiants
des extraits retrouvés par vecteur ou ajoutés par le graphe.
Le client affiche le contenu de la révision correspondante dans ses notes.
Sans cet en-tête, le contrat JSON reste inchangé.

### Import de texte

Le navigateur découpe localement les fichiers UTF-8 `.md` et `.txt`
en sections de 800 caractères maximum. Chaque requête `POST /add-note`
utilise un UUID distinct et un champ facultatif `imported`, par exemple
`{"name":"voyage.md","part":1,"total":2}`. Les réponses de notes renvoient
ces métadonnées et le nombre de tentatives d’indexation dans `attempts`.
