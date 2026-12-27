import type { Texts } from "./fr";

export const en: Texts = {
  appName: "First Aid AI Assistant",

  nav: { label: "Main navigation", conversation: "Conversation", history: "History", settings: "Settings" },
  theme: { light: "Light", dark: "Dark", toLight: "Switch to light mode", toDark: "Switch to dark mode" },
  interfaceLanguage: "Interface language",

  newConversation: "New conversation",
  emergency: { label: "Emergency numbers in Morocco", samu: "SAMU", civilProtection: "Civil Protection" },

  location: {
    open: "My location",
    title: "My location",
    close: "Close",
    searching: "Finding your location…",
    accuracy: "Accuracy",
    imprecise: "This location is not precise. Also give the address, the floor or a landmark.",
    copy: "Copy",
    copied: "Copied",
    map: "See on the map",
    refresh: "Refresh",
    call: "Read these numbers to the emergency services, with the address if you know it.",
    privacy:
      "Your location is neither saved nor sent to the assistant. To find it, the browser may ask the location service of the company that makes it. \"See on the map\" gives it to OpenStreetMap.",
    errors: {
      unsupported: "The location only works on https or localhost, in a recent browser.",
      denied: "Access to the location was refused. Allow it in the browser's address bar and in the location settings of the system.",
      unavailable: "The location can't be found. Give the address or a landmark to the emergency services.",
      timeout: "The search took too long. Refresh, or give the address to the emergency services.",
    },
  },

  welcome: {
    title: ["Describe", "the situation", "and", "find the right steps"],
    subtitle: "Write in French, English, Arabic or Darija.",
    examples: "Example situations",
  },
  examples: [
    { label: "Bleeding", text: "He is bleeding a lot from his arm, he is conscious and talking to me." },
    { label: "Not breathing", text: "My father fell, he is not responding and he is not breathing." },
    { label: "Choking", text: "My son swallowed something, he can't speak or cough." },
    { label: "Burn", text: "My daughter burned her hand with boiling water." },
  ],

  composer: {
    describe: "Describe the situation…",
    answer: "Answer the question above…",
    change: "Describe what has changed, or use the buttons…",
    describeLabel: "Description of the situation",
    answerLabel: "Your answer",
    messageLanguage: "Message language",
    auto: "Auto-detect",
    send: "Send",
    disclaimer: "Real emergency: call the emergency services first. ENSA academic prototype, not medically validated.",
  },

  voice: {
    dictate: "Dictate the message",
    stop: "Stop and transcribe",
    transcribing: "Transcribing…",
    check: "Check the text before you send it: speech recognition can make mistakes.",
    errors: {
      unsupported: "The microphone only works on https or localhost, in a recent browser.",
      denied: "Microphone access was refused. Allow it in the browser's address bar.",
      noMicrophone: "No usable microphone was found.",
      silent: "No speech was heard. Move closer to the microphone and try again.",
      notInstalled: "Speech recognition is not installed (python scripts/setup_speech.py).",
      unreachable: "The API can't be reached. Is it running?",
      failed: "The transcription failed. Try again or type the message.",
    },
  },

  chat: {
    loading: "Analysing (up to 30 s with the local model)…",
    interrupted: "The analysis was interrupted before the answer.",
    retry: "Try again",
    copy: "Copy the answer",
    copied: "Answer copied",
    errors: {
      unreachable: "The API can't be reached. Is it running?",
      rejected: "The API refused the request.",
      expired: "The session has expired. Describe the situation again to resume the guidance.",
      unexpected: "Unexpected error.",
    },
  },

  reading: {
    listen: "Listen to the answer",
    stop: "Stop reading",
    auto: "Read automatically",
    noVoice: "No voice is installed on this device for: {languages}. Add it in the speech settings of the system, then restart the browser.",
  },

  answer: {
    step: "Step",
    how: "How to do it",
    full: "See the full sheet",
    changed: "Has the situation changed?",
    quoted: "Instructions quoted word for word from the sheet, in French.",
    source: "Source",
    sheet: "sheet",
    page: "p.",
    passages: "Passages consulted",
    score: "score",
    unavailable: "The full sheet is unavailable right now (Qdrant or the embedding model). The steps still work.",
    notFound: "The full sheet is not indexed. The steps still work.",
  },
  status: {
    classified: "Situation identified",
    clarification_required: "More detail needed",
    out_of_scope: "Out of scope",
    technical_failure: "Technical error",
    completed: "Guidance over",
    unclear: "Guidance stopped",
  },
  emergencyType: {
    cardiac_arrest: "Possible cardiac arrest",
    choking: "Possible choking",
    external_bleeding: "Possible severe bleeding",
    burn: "Possible burn",
    unconsciousness: "Possible loss of consciousness",
    suspected_stroke: "Possible stroke",
    out_of_scope: "Not covered",
    undetermined: "Undetermined situation",
  },

  report: {
    open: "Report for the emergency services",
    title: "Report for the emergency services",
    loading: "Preparing the report…",
    warning:
      "Read it through before handing it over. Prototype, not medically validated: if in doubt, say what you saw.",
    expired:
      "The session has expired: this report is no longer available. Tell the emergency services what you saw and did.",
    failed: "The report could not be prepared. Check that the API is running.",
    situation: "Situation",
    started: "First message",
    helpArrived: "Help arrived",
    state: "Condition of the person",
    changes: "Changes",
    signs: "Signs described",
    toCheck: "read by the AI in your message, to be checked",
    answers: "Your answers",
    steps: "Steps displayed",
    done: "Done, according to you, at",
    shown: "displayed, not confirmed",
    words: "Your messages",
    completed: "To fill in",
    fields: {
      place: "Place, floor, landmark",
      person: "Age and sex",
      history: "Medical history, treatments, allergies",
      other: "Anything else to report",
    },
    addPosition: "Add my location",
    removePosition: "Remove",
    copy: "Copy the report",
    print: "Print or PDF",
    privacy:
      "The report is in the assistant's memory, erased at the latest when it restarts. What you fill in here stays on this page. Copying or printing makes a copy: give it only to the emergency services.",
  },

  history: {
    title: "History",
    subtitle: "Kept in this tab, erased when you close it.",
    clear: "Clear all",
    cancel: "Cancel",
    confirm: "Confirm",
    remove: "Delete the conversation",
    pending: "Analysing",
    today: "Today",
    empty: "No conversations yet",
    emptyHint: "Your conversations will appear here while this tab stays open.",
    start: "Start",
  },

  credits: {
    title: ["A project", "designed", "and", "built by"],
    role: "Computer and Software Engineer",
    foot: "ENSA academic prototype",
  },
};
