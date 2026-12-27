import { type ReactNode, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError, fetchReport } from "../api";
import { time } from "../format";
import { useI18n } from "../i18n";
import { useLocation } from "../location";
import {
  hasChanges,
  NOTE_FIELDS,
  positionText,
  type ReportNotes,
  reportText,
  savedNotes,
  saveNotes,
} from "../report";
import type { GuidanceResponse, Report, ReportObservation } from "../types";
import { CheckIcon, CloseIcon, CopyIcon, PinIcon, PrintIcon, ReportIcon } from "./Icons";

/** Offered as soon as there is something to hand over: during a guidance, and once it has ended. */
export function ReportButton({ response, last }: { response: GuidanceResponse; last: boolean }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const { phase, notice } = response;
  // An ended case keeps its report. While it is running, only the last answer offers it.
  const offered = phase === "completed" || (last && (phase === "guidance" || phase === "stopped"));
  // Answers saved by an older version of the page have no case.
  if (!offered || notice === "stopped_failure" || response.case === undefined) return null;
  return (
    <>
      <button type="button" className={`report-open ${phase === "completed" ? "choice" : "quiet"}`} onClick={() => setOpen(true)}>
        <ReportIcon size={18} />
        {t.report.open}
      </button>
      {open && <ReportDialog sessionId={response.session_id} situation={response.case} onClose={() => setOpen(false)} />}
    </>
  );
}

type State = { status: "loading" } | { status: "ready"; report: Report } | { status: "error"; expired: boolean };

function ReportDialog({ sessionId, situation, onClose }: { sessionId: string; situation: number; onClose: () => void }) {
  const { t, dates, language } = useI18n();
  const [state, setState] = useState<State>({ status: "loading" });
  const [notes, setNotes] = useState(() => savedNotes(sessionId, situation));
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  useEffect(() => {
    let current = true;
    fetchReport(sessionId, situation, language).then(
      (report) => current && setState({ status: "ready", report }),
      (err) => current && setState({ status: "error", expired: err instanceof ApiError && err.code === "expired" }),
    );
    return () => {
      current = false;
    };
  }, [sessionId, situation, language]);

  function change(next: ReportNotes) {
    setNotes(next);
    saveNotes(sessionId, situation, next);
  }

  return (
    <dialog
      ref={ref}
      className="location report"
      aria-labelledby="report-title"
      onCancel={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="location-inner">
        <div className="location-head">
          <h2 id="report-title">{t.report.title}</h2>
          <button type="button" className="icon-button" aria-label={t.location.close} title={t.location.close} onClick={onClose}>
            <CloseIcon />
          </button>
        </div>

        {state.status === "loading" && (
          <p className="location-wait" role="status">
            <span className="spinner" aria-hidden="true" />
            {t.report.loading}
          </p>
        )}
        {state.status === "error" && (
          <p className="location-error" role="alert">
            {state.expired ? t.report.expired : t.report.failed}
          </p>
        )}
        {state.status === "ready" && (
          <>
            <p className="report-warning">{t.report.warning}</p>
            <ReportSections report={state.report}>
              <NotesForm notes={notes} onChange={change} />
            </ReportSections>
            <div className="report-actions">
              <CopyReport text={() => reportText(state.report, notes, t, dates)} />
              <button type="button" className="quiet" onClick={() => window.print()}>
                <PrintIcon size={17} />
                {t.report.print}
              </button>
            </div>
            <p className="location-privacy">{t.report.privacy}</p>
            {createPortal(<PrintedReport report={state.report} notes={notes} />, document.body)}
          </>
        )}
      </div>
    </dialog>
  );
}

/** Paper version: the only thing printed while the dialog is open (see @media print). */
function PrintedReport({ report, notes }: { report: Report; notes: ReportNotes }) {
  const { t, dates } = useI18n();
  const day = new Date(report.started_at).toLocaleDateString(dates, { day: "numeric", month: "long", year: "numeric" });
  return (
    <div className="report-print">
      <h1>{t.report.title}</h1>
      <p>{day}</p>
      <p>{t.report.warning}</p>
      <ReportSections report={report}>
        <dl>
          {NOTE_FIELDS.map((field) => (
            <div key={field}>
              <dt>{t.report.fields[field]}</dt>
              {/* An empty line can still be filled in by hand. */}
              <dd dir="auto">{notes[field].trim() || "………………………………"}</dd>
            </div>
          ))}
          {notes.position && (
            <div>
              <dt>{t.location.title}</dt>
              <dd dir="ltr">{positionText(notes.position)}</dd>
            </div>
          )}
        </dl>
      </ReportSections>
      <p>{report.disclaimer}</p>
    </div>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="report-section">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

/** children: the part filled in by the user, a form on the screen and plain text on paper. */
function ReportSections({ report, children }: { report: Report; children: ReactNode }) {
  const { t, dates } = useI18n();
  const r = t.report;
  const at = (iso: string) => <span className="report-time">{time(Date.parse(iso), dates)}</span>;
  return (
    <>
      <Section title={r.situation}>
        <ul>
          <li>
            {at(report.started_at)} {r.started}
          </li>
          {report.protocols.map((p, i) => (
            <li key={i}>
              {at(p.at)} <strong>{t.emergencyType[p.emergency_type]}</strong>
            </li>
          ))}
          {report.help_arrived_at && (
            <li>
              {at(report.help_arrived_at)} {r.helpArrived}
            </li>
          )}
        </ul>
      </Section>

      <Section title={r.state}>
        <dl>
          {report.observations.map((o) => (
            <Observation key={o.field} observation={o} />
          ))}
        </dl>
      </Section>
      {hasChanges(report) && (
        <Section title={r.changes}>
          <ul>
            {report.history.map((o, i) => (
              <li key={i}>
                {o.at && at(o.at)} {o.label}: {o.value_label}
              </li>
            ))}
          </ul>
        </Section>
      )}
      {report.signs.length > 0 && (
        <Section title={r.signs}>
          <p>
            {report.signs.map((s) => s.label).join(" · ")} <small>({r.toCheck})</small>
          </p>
        </Section>
      )}
      {report.answers.length > 0 && (
        <Section title={r.answers}>
          <ul>
            {report.answers.map((a, i) => (
              <li key={i}>
                {at(a.at)} {a.question} <strong>{a.answer}</strong>
              </li>
            ))}
          </ul>
        </Section>
      )}
      {report.steps.length > 0 && (
        <Section title={r.steps}>
          <ul>
            {report.steps.map((s, i) => (
              <li key={i}>
                {at(s.at)} <strong>{s.title}</strong>{" "}
                {s.done_at ? (
                  <>
                    <span className="report-done">{r.done}</span> {at(s.done_at)}
                  </>
                ) : (
                  <small>{r.shown}</small>
                )}
                {s.answer && (
                  <span className="report-answer">
                    {s.answer.question} <strong>{s.answer.answer}</strong>
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title={r.words}>
        <ul>
          {report.messages.map((m, i) => (
            <li key={i}>
              {at(m.at)} <q dir="auto">{m.text}</q>
            </li>
          ))}
        </ul>
      </Section>
      <Section title={r.completed}>{children}</Section>
    </>
  );
}

function Observation({ observation: o }: { observation: ReportObservation }) {
  const { t, dates } = useI18n();
  return (
    <div>
      <dt>{o.label}</dt>
      <dd>
        <strong>{o.value_label}</strong>
        {o.at && <span className="report-time">{time(Date.parse(o.at), dates)}</span>}
        {o.origin === "message" && <small>{t.report.toCheck}</small>}
      </dd>
    </div>
  );
}

function NotesForm({ notes, onChange }: { notes: ReportNotes; onChange: (next: ReportNotes) => void }) {
  const { t } = useI18n();
  const [locating, setLocating] = useState(false);
  return (
    <div className="report-form">
      {NOTE_FIELDS.map((field) => (
        <label key={field}>
          {t.report.fields[field]}
          <input
            type="text"
            dir="auto"
            autoComplete="off"
            maxLength={300}
            value={notes[field]}
            onChange={(e) => onChange({ ...notes, [field]: e.target.value })}
          />
        </label>
      ))}
      {notes.position ? (
        <p className="report-position">
          <PinIcon size={17} />
          <bdi dir="ltr">{positionText(notes.position)}</bdi>
          <button type="button" className="quiet" onClick={() => onChange({ ...notes, position: null })}>
            {t.report.removePosition}
          </button>
        </p>
      ) : locating ? (
        <Locate
          onFound={(position) => {
            setLocating(false);
            onChange({ ...notes, position });
          }}
        />
      ) : (
        <button type="button" className="quiet" onClick={() => setLocating(true)}>
          <PinIcon size={17} />
          {t.report.addPosition}
        </button>
      )}
    </div>
  );
}

/** Mounted on request only: that is what asks the browser for the position. */
function Locate({ onFound }: { onFound: (position: ReportNotes["position"]) => void }) {
  const { t } = useI18n();
  const [state] = useLocation();
  useEffect(() => {
    if (state.status === "found") onFound(state.position);
  }, [state, onFound]);
  if (state.status === "error") return <p className="location-error">{t.location.errors[state.code]}</p>;
  return (
    <p className="location-wait" role="status">
      <span className="spinner" aria-hidden="true" />
      {t.location.searching}
    </p>
  );
}

function CopyReport({ text }: { text: () => string }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2000);
    return () => clearTimeout(timer);
  }, [copied]);

  // The clipboard only exists on https and localhost.
  if (!navigator.clipboard) return null;
  return (
    <button
      type="button"
      className="choice"
      onClick={() => navigator.clipboard.writeText(text()).then(() => setCopied(true), () => {})}
    >
      {copied ? <CheckIcon size={17} /> : <CopyIcon size={17} />}
      {copied ? t.location.copied : t.report.copy}
    </button>
  );
}
