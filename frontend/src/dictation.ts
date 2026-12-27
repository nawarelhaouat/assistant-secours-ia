import { useCallback, useEffect, useRef, useState } from "react";
import { DictationError, transcribe } from "./api";
import { stopReading } from "./reader";
import type { DictationErrorCode, RequestLanguage } from "./types";

// Below MAX_AUDIO_SECONDS of the API (60 s): the last chunk of a recording can run over a little.
const MAX_SECONDS = 55;
const SAMPLE_RATE = 16_000;

export type DictationState = "idle" | "starting" | "recording" | "transcribing";

export interface Dictation {
  state: DictationState;
  seconds: number;
  error: DictationErrorCode | null;
  start: () => void;
  /** Ends the recording and turns it into text. */
  stop: () => void;
}

/** Records the microphone and gives the text to onText. Nothing is kept: neither here nor in the API. */
export function useDictation(language: RequestLanguage, onText: (text: string) => void): Dictation {
  const [state, setState] = useState<DictationState>("idle");
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<DictationErrorCode | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  // Replaced when the page is left: the steps still running then stop by themselves.
  const run = useRef(new AbortController());
  const latest = useRef({ language, onText });
  useEffect(() => {
    latest.current = { language, onText };
  });

  // Leaving the page turns the microphone off and drops the recording.
  useEffect(
    () => () => {
      run.current.abort();
      recorder.current?.stream.getTracks().forEach((track) => track.stop());
      recorder.current = null;
    },
    [],
  );

  useEffect(() => {
    if (state !== "recording") return;
    const started = Date.now();
    const timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - started) / 1000);
      setSeconds(elapsed);
      if (elapsed >= MAX_SECONDS && recorder.current?.state === "recording") recorder.current.stop();
    }, 250);
    return () => clearInterval(timer);
  }, [state]);

  const start = useCallback(async () => {
    if (state !== "idle") return;
    // Otherwise the microphone hears the answer being read.
    stopReading();
    run.current = new AbortController();
    const { signal } = run.current;
    setError(null);
    setSeconds(0);
    setState("starting");

    const fail = (reason: unknown) => {
      if (signal.aborted) return;
      setError(errorCode(reason));
      setState("idle");
    };

    try {
      // Missing when the page is opened over plain http, except on localhost.
      if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") throw new DictationError("unsupported");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const release = () => stream.getTracks().forEach((track) => track.stop());
      if (signal.aborted) return release();

      const chunks: Blob[] = [];
      const current = new MediaRecorder(stream);
      recorder.current = current;
      current.ondataavailable = (e) => chunks.push(e.data);
      current.onstop = async () => {
        release();
        if (signal.aborted) return;
        setState("transcribing");
        try {
          const wav = await toWav(new Blob(chunks));
          const text = await transcribe(wav, latest.current.language, signal);
          if (signal.aborted) return;
          if (!text) throw new DictationError("silent");
          latest.current.onText(text);
          setState("idle");
        } catch (reason) {
          fail(reason);
        }
      };
      current.start();
      setState("recording");
    } catch (reason) {
      fail(reason);
    }
  }, [state]);

  const stop = useCallback(() => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  return { state, seconds, error, start, stop };
}

function errorCode(reason: unknown): DictationErrorCode {
  if (reason instanceof DictationError) return reason.code;
  const name = reason instanceof DOMException ? reason.name : "";
  if (name === "NotAllowedError") return "denied";
  if (name === "NotFoundError" || name === "NotReadableError") return "noMicrophone";
  return "failed";
}

/** Any recording of the browser to the only format read by the API: WAV, 16 bits, mono, 16 kHz. */
async function toWav(recording: Blob): Promise<Blob> {
  const decoder = new OfflineAudioContext(1, 1, SAMPLE_RATE);
  const audio = await decoder.decodeAudioData(await recording.arrayBuffer());
  const channels = Array.from({ length: audio.numberOfChannels }, (_, i) => audio.getChannelData(i));

  const view = new DataView(new ArrayBuffer(44 + audio.length * 2));
  const ascii = (at: number, text: string) => [...text].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  ascii(0, "RIFF");
  view.setUint32(4, 36 + audio.length * 2, true);
  ascii(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, SAMPLE_RATE, true);
  view.setUint32(28, SAMPLE_RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  ascii(36, "data");
  view.setUint32(40, audio.length * 2, true);
  for (let i = 0; i < audio.length; i++) {
    const sample = channels.reduce((sum, channel) => sum + channel[i], 0) / channels.length;
    view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * 32767, true);
  }
  return new Blob([view], { type: "audio/wav" });
}
