// Reference dictionary: the other languages must have exactly the same keys (type Texts).
// The answers themselves (message, questions, notice) come from the API, already in the chosen language.

export const fr = {
  appName: "Assistant Secours IA",

  nav: { label: "Navigation principale", conversation: "Conversation", history: "Historique", settings: "Paramètres" },
  theme: { light: "Clair", dark: "Sombre", toLight: "Passer au mode clair", toDark: "Passer au mode sombre" },
  interfaceLanguage: "Langue de l'interface",

  newConversation: "Nouvelle conversation",
  emergency: { label: "Numéros d'urgence au Maroc", samu: "SAMU", civilProtection: "Protection civile" },

  location: {
    open: "Ma position",
    title: "Ma position",
    close: "Fermer",
    searching: "Recherche de la position…",
    accuracy: "Précision",
    imprecise: "Position peu précise. Donnez aussi l'adresse, l'étage ou un point de repère.",
    copy: "Copier",
    copied: "Copié",
    map: "Voir sur la carte",
    refresh: "Actualiser",
    call: "Lisez ces chiffres aux secours, avec l'adresse si vous la connaissez.",
    privacy:
      "La position n'est ni enregistrée ni envoyée à l'assistant. Pour la trouver, le navigateur peut interroger le service de localisation de son éditeur. « Voir sur la carte » la transmet à OpenStreetMap.",
    errors: {
      unsupported: "La position n'est disponible que sur https ou localhost, dans un navigateur récent.",
      denied: "Accès à la position refusé. Autorisez-le dans la barre d'adresse du navigateur et dans les paramètres de localisation du système.",
      unavailable: "Position introuvable. Donnez l'adresse ou un point de repère aux secours.",
      timeout: "La recherche a pris trop de temps. Actualisez, ou donnez l'adresse aux secours.",
    },
  },

  // Titles: [faded start, main words, faded end, second line]
  welcome: {
    title: ["Décrivez", "la situation", "et", "trouvez les bons gestes"],
    subtitle: "Écrivez en français, en anglais, en arabe ou en darija.",
    examples: "Exemples de situations",
  },
  examples: [
    { label: "Saignement", text: "Il saigne beaucoup du bras, il est conscient et me parle." },
    { label: "Ne respire plus", text: "Mon père est tombé, il ne répond plus et ne respire plus." },
    { label: "Étouffement", text: "Mon fils a avalé quelque chose, il ne peut plus parler ni tousser." },
    { label: "Brûlure", text: "Ma fille s'est brûlé la main avec de l'eau bouillante." },
  ],

  composer: {
    describe: "Décrivez la situation…",
    answer: "Répondez à la question ci-dessus…",
    change: "Décrivez ce qui change, ou utilisez les boutons…",
    describeLabel: "Description de la situation",
    answerLabel: "Votre réponse",
    messageLanguage: "Langue du message",
    auto: "Détection auto",
    send: "Envoyer",
    disclaimer: "Urgence réelle : appelez d'abord les secours. Prototype académique ENSA, non validé médicalement.",
  },

  voice: {
    dictate: "Dicter le message",
    stop: "Arrêter et transcrire",
    transcribing: "Transcription en cours…",
    check: "Vérifiez le texte avant de l'envoyer : la reconnaissance vocale peut se tromper.",
    errors: {
      unsupported: "Le micro n'est disponible que sur https ou localhost, dans un navigateur récent.",
      denied: "Accès au micro refusé. Autorisez-le dans la barre d'adresse du navigateur.",
      noMicrophone: "Aucun micro utilisable n'a été trouvé.",
      silent: "Aucune parole entendue. Rapprochez-vous du micro et réessayez.",
      notInstalled: "La reconnaissance vocale n'est pas installée (python scripts/setup_speech.py).",
      unreachable: "Impossible de joindre l'API. Est-elle démarrée ?",
      failed: "La transcription a échoué. Réessayez ou écrivez le message.",
    },
  },

  chat: {
    loading: "Analyse en cours (jusqu’à 30 s avec le modèle local)…",
    interrupted: "L'analyse a été interrompue avant la réponse.",
    retry: "Réessayer",
    copy: "Copier la réponse",
    copied: "Réponse copiée",
    errors: {
      unreachable: "Impossible de joindre l'API. Est-elle démarrée ?",
      rejected: "L'API a refusé la requête.",
      expired: "La session a expiré. Décrivez de nouveau la situation pour reprendre le guidage.",
      unexpected: "Erreur inattendue.",
    },
  },

  reading: {
    listen: "Écouter la réponse",
    stop: "Arrêter la lecture",
    auto: "Lecture automatique",
    noVoice: "Pas de voix installée sur cet appareil pour : {languages}. Ajoutez-la dans les paramètres vocaux du système, puis relancez le navigateur.",
  },

  answer: {
    step: "Étape",
    how: "Comment faire",
    full: "Voir la fiche complète",
    changed: "La situation change ?",
    quoted: "Consignes citées mot pour mot depuis la fiche, en français.",
    source: "Source",
    sheet: "fiche",
    page: "p.",
    passages: "Passages consultés",
    score: "score",
    unavailable: "La fiche complète est indisponible pour le moment (Qdrant ou modèle d'embedding). Les étapes restent utilisables.",
    notFound: "La fiche complète n'est pas indexée. Les étapes restent utilisables.",
  },
  status: {
    classified: "Situation identifiée",
    clarification_required: "Précision nécessaire",
    out_of_scope: "Hors périmètre",
    technical_failure: "Erreur technique",
    completed: "Guidage terminé",
    unclear: "Guidage arrêté",
  },
  emergencyType: {
    cardiac_arrest: "Arrêt cardiaque possible",
    choking: "Étouffement possible",
    external_bleeding: "Hémorragie possible",
    burn: "Brûlure possible",
    unconsciousness: "Perte de connaissance possible",
    suspected_stroke: "AVC / malaise possible",
    out_of_scope: "Hors du périmètre",
    undetermined: "Situation indéterminée",
  },

  report: {
    open: "Bilan pour les secours",
    title: "Bilan pour les secours",
    loading: "Préparation du bilan…",
    warning:
      "À relire avant de le transmettre. Prototype non validé médicalement : en cas de doute, dites ce que vous avez vu.",
    expired:
      "La session a expiré : ce bilan n'est plus disponible. Racontez aux secours ce que vous avez vu et fait.",
    failed: "Le bilan n'a pas pu être préparé. Vérifiez que l'API est démarrée.",
    situation: "Situation",
    started: "Premier message",
    helpArrived: "Arrivée des secours",
    state: "État de la personne",
    changes: "Changements",
    signs: "Signes décrits",
    toCheck: "lu par l'IA dans votre message, à vérifier",
    answers: "Vos réponses",
    steps: "Gestes affichés",
    done: "Fait, selon vous, à",
    shown: "affiché, non confirmé",
    words: "Vos messages",
    completed: "À compléter",
    fields: {
      place: "Lieu, étage, point de repère",
      person: "Âge et sexe",
      history: "Antécédents, traitements, allergies",
      other: "Autre chose à signaler",
    },
    addPosition: "Ajouter ma position",
    removePosition: "Retirer",
    copy: "Copier le bilan",
    print: "Imprimer ou PDF",
    privacy:
      "Le bilan est dans la mémoire de l'assistant, effacé au plus tard à son redémarrage. Ce que vous complétez ici reste dans cette page. Copier ou imprimer crée une copie : donnez-la seulement aux secours.",
  },

  history: {
    title: "Historique",
    subtitle: "Conservé dans cet onglet, effacé à sa fermeture.",
    clear: "Tout effacer",
    cancel: "Annuler",
    confirm: "Confirmer",
    remove: "Supprimer la conversation",
    pending: "Analyse en cours",
    today: "Aujourd'hui",
    empty: "Aucune conversation",
    emptyHint: "Vos échanges apparaîtront ici tant que cet onglet reste ouvert.",
    start: "Commencer",
  },

  credits: {
    title: ["Un projet", "imaginé", "et", "réalisé par"],
    role: "Ingénierie informatique et logicielle",
    foot: "Prototype académique ENSA",
  },
};

export type Texts = typeof fr;
