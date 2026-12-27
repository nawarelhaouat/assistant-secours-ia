import { type ReactNode, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError, fetchReport } from "../api";
import { time } from "../format";
import { useI18n } from "../i18n";
import { useLocation } from "../location";
import {
  hasToCheck,
  NOTE_FIELDS,
  positionText,
  type ReportNotes,
  reportText,
  savedNotes,
  saveNotes,
  timeline,
} from "../report";
import type { GuidanceResponse, Report } from "../types";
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
            <div className="report-body">
              <ReportSections report={state.report}>
                <NotesForm notes={notes} onChange={change} />
              </ReportSections>
            </div>
            <div className="report-actions">
              <CopyReport text={() => reportText(state.report, notes, t, dates)} />
              <button type="button" className="quiet" onClick={() => window.print()}>
                <PrintIcon size={17} />
                {t.report.print}
              </button>
            </div>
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
      <p className="report-muted">{day}</p>
      <ReportSections report={report}>
        <dl className="report-notes">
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
      <p className="report-muted">{report.disclaimer}</p>
    </div>
  );
}

/** children: the part filled in by the user, a form on the screen and plain text on paper. */
function ReportSections({ report, children }: { report: Report; children: ReactNode }) {
  const { t } = useI18n();
  const r = t.report;
  const situation = report.protocols.at(-1);
  return (
    <>
      <section className="report-summary">
        {situation && <h3>{t.emergencyType[situation.emergency_type]}</h3>}
        <dl className="report-facts">
          {report.observations.map((o) => (
            <div key={o.field}>
              <dt>{o.label}</dt>
              <dd className={o.value === "unknown" ? "report-unknown" : undefined}>
                {o.value_label}
                {o.origin === "message" && <ToCheck />}
              </dd>
            </div>
          ))}
          {report.signs.length > 0 && (
            <div className="report-signs">
              <dt>{r.signs}</dt>
              <dd>
                {report.signs.map((s) => s.label).join(", ")}
                <ToCheck />
              </dd>
            </div>
          )}
        </dl>
        {hasToCheck(report) && (
          <p className="report-muted">
            <span aria-hidden="true">* </span>
            {r.toCheck}
          </p>
        )}
      </section>

      <section>
        <h3>{r.timeline}</h3>
        <Timeline report={report} />
      </section>

      <section>
        <h3>{r.completed}</h3>
        {children}
      </section>
    </>
  );
}

function ToCheck() {
  const { t } = useI18n();
  return (
    <abbr className="report-mark" title={t.report.toCheck}>
      *
    </abbr>
  );
}

function Timeline({ report }: { report: Report }) {
  const { t, dates } = useI18n();
  const r = t.report;
  const items = timeline(report, t).map((item) => ({ ...item, clock: time(Date.parse(item.at), dates) }));
  return (
    <ol className="timeline">
      {items.map((item, i) => (
        <li key={i} className={`timeline-${item.kind}`}>
          {/* The same minute is written once. */}
          <span className="timeline-time">{item.clock !== items[i - 1]?.clock && item.clock}</span>
          <span className="timeline-mark" aria-hidden="true">
            {item.doneAt ? <CheckIcon size={15} /> : <i />}
          </span>
          <div>
            <p dir="auto">
              {item.kind === "message" ? <q>{item.text}</q> : item.text}
              {item.toCheck && <ToCheck />}
              {item.kind === "answer" && <strong> {item.answer}</strong>}
            </p>
            {item.kind === "step" && (
              <p className="report-muted">{item.doneAt ? `${r.done} ${time(Date.parse(item.doneAt), dates)}` : r.shown}</p>
            )}
            {item.kind === "step" && item.answer && <p className="report-muted">{item.answer}</p>}
          </div>
        </li>
      ))}
    </ol>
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
      <p className="report-muted">{t.report.privacy}</p>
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
