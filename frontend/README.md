# Frontend - chatbot React

Interface de démonstration au-dessus de `POST /api/guide` : le message est classé
par l'API, puis l'utilisateur est guidé étape par étape. Les consignes sont
écrites à l'avance dans la langue choisie, et le texte exact de la fiche est sous « Source ».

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

* `src/api.ts` : appel `POST /api/guide` (les réponses 502/503 sont des replis
  sûrs et s'affichent comme les autres).
* `src/useConversations.ts` : les conversations. L'API garde l'état du guidage
  (`sessionId`) ; un tour envoie un message, la réponse à une question ou un
  changement de situation. Si la session a expiré, une nouvelle description en
  ouvre une autre.
* `src/storage.ts` : sauvegarde dans `sessionStorage` (MVP, sans base de données).
  L'historique survit à un rechargement et disparaît à la fermeture de l'onglet.
  C'est le seul fichier à remplacer quand il y aura des comptes utilisateurs.
* `src/theme.ts` : mode clair ou sombre. Suit le système, puis le choix fait avec
  le bouton de la barre latérale.
* `src/components/Composer.tsx` : champ de saisie. Il se réduit à une ligne quand on fait défiler la conversation,
  et se rouvre au clic ou à la frappe ; le brouillon est conservé.
* `src/dictation.ts` : bouton du micro. Le texte arrive dans le champ de saisie, à vérifier.
* `src/reader.ts` : lecture à voix haute, avec les voix installées sur l'appareil.
* `src/location.ts` et `src/components/LocationDialog.tsx` : position à donner aux secours.
  Détails et confidentialité : `docs/architecture/voice-and-location.md`.
* `src/report.ts` et `src/components/ReportDialog.tsx` : bilan pour les secours, à compléter, copier ou
  imprimer. Détails et données : `docs/architecture/first-aid-report.md`.
* `Dockerfile` et `Caddyfile` : version déployée, voir `docs/setup/deployment.md`.
* `src/i18n/` : l'interface en français, anglais, arabe et darija (droite à gauche
  pour les deux derniers). Un fichier par langue, `fr.ts` sert de référence : une
  clé oubliée dans une autre langue bloque la compilation. La langue choisie est
  envoyée à l'API (`response_language`), qui répond avec ses textes prédéfinis dans
  cette langue. La fiche de protocole reste en français, mot pour mot.
* `src/components/Dropdown.tsx` : liste déroulante aux couleurs de l'application.
* `src/App.tsx` et `src/components/` : barre latérale avec trois pages,
  Conversation, Historique et Paramètres (l'équipe du projet).
* `src/components/BotMessage.tsx` : statut, message prédéfini, étape en cours,
  boutons de réponse, changements de situation, puis « Source » (fermé) : fiche complète (`ProtocolText.tsx`)
  et passages consultés.
* `src/styles.css` : couleurs des deux thèmes en haut, tailles d'écran en bas.

Le texte du protocole n'est jamais modifié par le frontend ni par le LLM.
Les polices Figtree et Readex Pro (arabe) sont incluses dans `src/assets/fonts` (licence OFL).
