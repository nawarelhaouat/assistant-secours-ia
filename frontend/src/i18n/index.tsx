import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ar } from "./ar";
import { darija } from "./darija";
import { en } from "./en";
import { fr, type Texts } from "./fr";

export type { Texts };
export type InterfaceLanguage = "fr" | "en" | "ar" | "darija";

const TEXTS: Record<InterfaceLanguage, Texts> = { fr, en, ar, darija };

// tag: HTML lang attribute. dates: ar-MA writes 25 دجنبر with Latin digits, as in Morocco.
// Same tags and directions in the inline script of index.html.
const INFO: Record<InterfaceLanguage, { name: string; tag: string; dir: "ltr" | "rtl"; dates: string }> = {
  fr: { name: "Français", tag: "fr", dir: "ltr", dates: "fr-FR" },
  en: { name: "English", tag: "en", dir: "ltr", dates: "en-GB" },
  ar: { name: "العربية", tag: "ar", dir: "rtl", dates: "ar-MA" },
  darija: { name: "الدارجة", tag: "ary", dir: "rtl", dates: "ar-MA" },
};

/** Each language under its own name, so everyone can find theirs. */
export const LANGUAGES = (Object.keys(INFO) as InterfaceLanguage[]).map((value) => ({
  value,
  label: INFO[value].name,
}));

const KEY = "secours:language";

function savedLanguage(): InterfaceLanguage {
  try {
    const value = localStorage.getItem(KEY);
    return value !== null && Object.hasOwn(TEXTS, value) ? (value as InterfaceLanguage) : "fr";
  } catch {
    return "fr";
  }
}

interface I18n {
  language: InterfaceLanguage;
  setLanguage: (language: InterfaceLanguage) => void;
  t: Texts;
  dates: string;
}

const Context = createContext<I18n | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [language, setState] = useState(savedLanguage);
  const t = TEXTS[language];

  useEffect(() => {
    document.documentElement.lang = INFO[language].tag;
    document.documentElement.dir = INFO[language].dir;
    document.title = t.appName;
  }, [language, t]);

  const setLanguage = useCallback((next: InterfaceLanguage) => {
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // Storage blocked: the choice still applies until the page is reloaded.
    }
    setState(next);
  }, []);

  const value = useMemo(
    () => ({ language, setLanguage, t, dates: INFO[language].dates }),
    [language, setLanguage, t],
  );
  return <Context value={value}>{children}</Context>;
}

export function useI18n(): I18n {
  const value = useContext(Context);
  if (!value) throw new Error("useI18n must be used inside I18nProvider");
  return value;
}
