import type { Texts } from "./fr";

export const en: Texts = {
  appName: "First Aid AI Assistant",

  nav: { label: "Main navigation", conversation: "Conversation", history: "History", settings: "Settings" },
  theme: { light: "Light", dark: "Dark", toLight: "Switch to light mode", toDark: "Switch to dark mode" },
  interfaceLanguage: "Interface language",

  newConversation: "New conversation",
  emergency: { label: "Emergency numbers in Morocco", samu: "SAMU", civilProtection: "Civil Protection" },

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
    describeLabel: "Description of the situation",
    answerLabel: "Your answer",
    messageLanguage: "Message language",
    auto: "Auto-detect",
    send: "Send",
    disclaimer: "Real emergency: call the emergency services first. ENSA academic prototype, not medically validated.",
  },

  chat: {
    combined: "Sent with your previous description",
    loading: "Analysing (up to 30 s with the local model)…",
    interrupted: "The analysis was interrupted before the answer.",
    retry: "Try again",
    copy: "Copy the answer",
    copied: "Answer copied",
    errors: {
      unreachable: "The API can't be reached. Is it running?",
      rejected: "The API refused the request.",
      unexpected: "Unexpected error.",
    },
  },

  answer: {
    protocol: "Protocol",
    source: "Source",
    sheet: "sheet",
    page: "p.",
    passages: "Passages consulted",
    score: "score",
    unavailable: "The protocol database is unavailable right now (Qdrant or the embedding model).",
    notFound: "No protocol sheet is indexed for this situation.",
  },
  status: {
    classified: "Situation identified",
    clarification_required: "More detail needed",
    out_of_scope: "Out of scope",
    technical_failure: "Technical error",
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
