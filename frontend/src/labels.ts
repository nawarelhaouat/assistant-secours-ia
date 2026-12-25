// French labels for the API enums (display only).

export const EMERGENCY_LABELS: Record<string, string> = {
  cardiac_arrest: "Arrêt cardiaque possible",
  choking: "Étouffement possible",
  external_bleeding: "Hémorragie possible",
  burn: "Brûlure possible",
  unconsciousness: "Perte de connaissance possible",
  suspected_stroke: "AVC / malaise possible",
  out_of_scope: "Hors du périmètre",
  undetermined: "Situation indéterminée",
};

export const STATUS_LABELS: Record<string, string> = {
  classified: "Situation identifiée",
  clarification_required: "Précision nécessaire",
  out_of_scope: "Hors périmètre",
  technical_failure: "Erreur technique",
};

export const LANGUAGE_OPTIONS = [
  { value: "auto", label: "Détection auto" },
  { value: "fr", label: "Français" },
  { value: "ar", label: "العربية" },
  { value: "darija", label: "Darija" },
] as const;
