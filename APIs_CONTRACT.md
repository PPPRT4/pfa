# Contrat API — Second Brain v3

Le schéma à jour est disponible sur [FastAPI](http://localhost:8000/docs).

## Authentification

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
| `POST /chat` | `prompt` | `answer` |

Le contenu doit comporter de 1 à 800 caractères. Réutiliser le même UUID pour renvoyer un brouillon inchangé évite les doublons. Un contenu différent avec le même UUID renvoie 409.

```json
{
  "id": 42,
  "title": "Lecture",
  "content": "Lire Atomic Habits ce weekend",
  "topic": "Task",
  "createdAt": "2026-03-25T11:00:00+00:00",
  "apiStatus": "success",
  "aiResult": {
    "type": "Task",
    "summary": "Lecture prévue ce weekend",
    "keywords": ["Atomic Habits"]
  }
}
```

Les types disponibles sont `Task`, `Bug`, `Idea`, `Reminder` et `Research`. Le statut `pending` indique que PostgreSQL a enregistré la modification et que la synchronisation des index reste à terminer. La liste des notes et le chat relancent la synchronisation. Le chat renvoie 503 si elle échoue encore.
