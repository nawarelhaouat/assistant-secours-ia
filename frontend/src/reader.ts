import { useEffect, useState, useSyncExternalStore } from "react";
import { currentStepOf, lineOf, messageOf, newStepOf } from "./format";
import { type InterfaceLanguage, TEXTS } from "./i18n";
import type { GuidanceResponse } from "./types";

// Reads the answers aloud with the voices installed on the device. The online voices of the
// browser are never used: they would send the text of the answer to another company.

interface Part {
  text: string;
  language: InterfaceLanguage;
}

interface ReaderState {
  /** Message being read. */
  reading: string | null;
  /** Last message with a part that could not be read, and the languages without a voice. */
  incomplete: { id: string; languages: InterfaceLanguage[] } | null;
}

// Best first. Darija has no voice of its own on most devices: a Moroccan or Arabic one reads it.
const VOICE_TAGS: Record<InterfaceLanguage, string[]> = {
  fr: ["fr-fr", "fr"],
  en: ["en-gb", "en"],
  ar: ["ar-ma", "ar"],
  darija: ["ary", "ar-ma", "ar"],
};

const synthesis = typeof speechSynthesis === "undefined" ? null : speechSynthesis;
let state: ReaderState = { reading: null, incomplete: null };
const listeners = new Set<() => void>();
// Chrome forgets the end of an utterance that nothing refers to any more.
let queue: SpeechSynthesisUtterance[] = [];

function setState(next: ReaderState) {
  state = next;
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** The list is empty until the browser has loaded it. */
async function localVoices(): Promise<SpeechSynthesisVoice[]> {
  if (!synthesis) return [];
  if (synthesis.getVoices().length === 0) {
    await new Promise<void>((resolve) => {
      synthesis.addEventListener("voiceschanged", () => resolve(), { once: true });
      setTimeout(resolve, 1000);
    });
  }
  return synthesis.getVoices().filter((voice) => voice.localService);
}

function voiceFor(language: InterfaceLanguage, voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | undefined {
  for (const tag of VOICE_TAGS[language]) {
    // Android writes ar_MA.
    const found = voices.find((v) => `${v.lang.toLowerCase().replace("_", "-")}-`.startsWith(`${tag}-`));
    if (found) return found;
  }
  return undefined;
}

/** What is read: the message, the instructions and the question. */
function partsOf(response: GuidanceResponse, language: InterfaceLanguage): Part[] {
  const { prompt } = response;
  const step = newStepOf(response);
  const message = messageOf(response);
  const parts: Part[] = [response.lead, message].flatMap((text) => (text ? [{ text, language }] : []));
  if (response.reply) {
    const { lines, reminder } = response.reply;
    parts.push(...lines.map((line) => ({ text: lineOf(line).text, language })));
    if (reminder) parts.push({ text: reminder, language });
  }
  const current = currentStepOf(response);
  if (current) parts.push({ text: `${TEXTS[language].answer.currentStep}: ${current.title}`, language });
  if (step) {
    // Older saved answers hold quotes, in French.
    const spoken = step.quotes ? language : "fr";
    parts.push(...step.instructions.map((line) => ({ text: lineOf(line).text, language: spoken })));
  }
  if (prompt?.question) parts.push({ text: prompt.question, language });
  return parts;
}

export function stopReading() {
  queue = [];
  synthesis?.cancel();
  if (state.reading) setState({ ...state, reading: null });
}

/** language: the one of the predefined texts of this answer. */
export async function readAloud(id: string, response: GuidanceResponse, language: InterfaceLanguage) {
  stopReading();
  setState({ reading: id, incomplete: null });
  const voices = await localVoices();
  if (state.reading !== id) return; // stopped or replaced in the meantime

  const missing = new Set<InterfaceLanguage>();
  const utterances: SpeechSynthesisUtterance[] = [];
  for (const part of partsOf(response, language)) {
    const voice = voiceFor(part.language, voices);
    if (!voice) {
      // Systems offer Arabic voices, not Darija ones.
      missing.add(part.language === "darija" ? "ar" : part.language);
      continue;
    }
    const utterance = new SpeechSynthesisUtterance(part.text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterances.push(utterance);
  }
  const incomplete = missing.size > 0 ? { id, languages: [...missing] } : null;
  const last = utterances.at(-1);
  setState({ reading: last ? id : null, incomplete });
  if (!last || !synthesis) return;

  const finish = () => {
    if (queue === utterances) stopReading();
  };
  last.onend = finish;
  utterances.forEach((utterance) => {
    utterance.onerror = finish;
  });
  queue = utterances;
  utterances.forEach((utterance) => synthesis.speak(utterance));
}

export function useReader(): ReaderState {
  return useSyncExternalStore(subscribe, () => state);
}

const KEY = "secours:auto-read";

/** Read each new answer without a click: useful when both hands are busy. Off by default. */
export function useAutoRead(): [boolean, () => void] {
  const [on, setOn] = useState(() => {
    try {
      return localStorage.getItem(KEY) === "1";
    } catch {
      return false;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem(KEY, on ? "1" : "0");
    } catch {
      // Storage blocked: the choice still applies until the page is reloaded.
    }
  }, [on]);
  return [on, () => setOn((before) => !before)];
}
