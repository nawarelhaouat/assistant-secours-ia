import { useEffect, useRef, useState } from "react";
import { time } from "../format";
import { useI18n } from "../i18n";
import { coordinates, IMPRECISE_METRES, mapLink, type Position, useLocation } from "../location";
import { CheckIcon, CloseIcon, CopyIcon, MapIcon, RetryIcon } from "./Icons";

/** Position to read out to the emergency services. Mounted when opened: that is what asks the browser for it. */
export function LocationDialog({ onClose }: { onClose: () => void }) {
  const { t } = useI18n();
  const [state, refresh] = useLocation();
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      className="location"
      aria-labelledby="location-title"
      onCancel={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="location-inner">
        <div className="location-head">
          <h2 id="location-title">{t.location.title}</h2>
          <button type="button" className="icon-button" aria-label={t.location.close} title={t.location.close} onClick={onClose}>
            <CloseIcon />
          </button>
        </div>

        <div className="location-result" aria-live="polite">
          {state.status === "searching" && (
            <p className="location-wait">
              <span className="spinner" aria-hidden="true" />
              {t.location.searching}
            </p>
          )}
          {state.status === "error" && <p className="location-error">{t.location.errors[state.code]}</p>}
          {state.status === "found" && <Found position={state.position} />}
        </div>

        {state.status !== "searching" && (
          <div className="location-actions">
            {state.status === "found" && <CopyPosition position={state.position} />}
            {state.status === "found" && (
              <a className="quiet" href={mapLink(state.position)} target="_blank" rel="noopener noreferrer">
                <MapIcon size={17} />
                {t.location.map}
              </a>
            )}
            <button type="button" className="quiet" onClick={refresh}>
              <RetryIcon size={16} />
              {t.location.refresh}
            </button>
          </div>
        )}

        <div className="location-call">
          <p>{t.location.call}</p>
          <a className="choice" href="tel:141">
            141 {t.emergency.samu}
          </a>
          <a className="choice" href="tel:15">
            15 {t.emergency.civilProtection}
          </a>
        </div>
        <p className="location-privacy">{t.location.privacy}</p>
      </div>
    </dialog>
  );
}

function Found({ position }: { position: Position }) {
  const { t, dates } = useI18n();
  return (
    <>
      <p className="coordinates" dir="ltr">
        {coordinates(position)}
      </p>
      <p className="location-detail">
        {t.location.accuracy} <bdi dir="ltr">± {position.accuracy.toLocaleString("fr-FR")} m</bdi> · {time(position.at, dates)}
      </p>
      {position.accuracy > IMPRECISE_METRES && <p className="location-warning">{t.location.imprecise}</p>}
    </>
  );
}

function CopyPosition({ position }: { position: Position }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  const text = `${t.location.title}: ${coordinates(position)} (± ${position.accuracy} m)\n${mapLink(position)}`;
  return (
    <button
      type="button"
      className="quiet"
      onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true), () => {})}
    >
      {copied ? <CheckIcon size={16} /> : <CopyIcon size={16} />}
      {copied ? t.location.copied : t.location.copy}
    </button>
  );
}
