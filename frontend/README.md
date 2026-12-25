# Frontend - petit chatbot React

Interface de démonstration (Sprint 2) au-dessus de `POST /api/assist` :
le message est classé par l'API, puis la fiche de protocole correspondante est
affichée telle quelle, avec sa source et ses pages.

## Lancer

Prérequis : Node.js 20.19+ (ou 22.12+), l'API démarrée (Docker sur le port 8000,
ou `uvicorn` sur 8001) et la collection Qdrant `protocols` indexée.

```powershell
cd frontend
npm install
copy .env.example .env.local   # puis adapter VITE_API_TARGET si l'API est sur 8001
npm run dev
```

Ouvrir http://localhost:5173. En développement, Vite redirige `/api/*` vers
l'API (`VITE_API_TARGET`) : pas de configuration CORS nécessaire.

## Fonctionnement

* `src/api.ts` : appel `POST /api/assist` (les réponses 502/503 sont des replis
  sûrs et s'affichent comme les autres).
* `src/App.tsx` : la conversation. L'API est sans état : quand elle demande une
  précision (`clarification_required`), la réponse suivante est envoyée
  **avec** la description précédente pour que la situation soit complète.
* `src/BotMessage.tsx` : statut, catégorie, message prédéfini, questions,
  protocole (`ProtocolText.tsx`, ouvert directement sur « Conduite à tenir »)
  et passages consultés.

Le texte du protocole n'est jamais modifié par le frontend ni par le LLM.
