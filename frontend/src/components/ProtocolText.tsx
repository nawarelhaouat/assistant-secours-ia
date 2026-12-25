import { useEffect, useRef } from "react";

// Renders a protocol fiche as quoted by the API: bullets "•"/"●", sub-items "o",
// short lines without punctuation as headings, footnotes "1 ..." in small print.
// The text is never reordered or shortened; the box only opens scrolled to the
// "Conduite à tenir" heading, which is what matters first in an emergency.

const HEADING_MAX = 60;
const ACTION_HEADING = /^conduite à tenir/i;

function lineKind(line: string): "bullet" | "sub" | "heading" | "note" | "text" {
  if (/^[•●▪]/.test(line)) return "bullet";
  if (/^o\s/.test(line)) return "sub";
  if (/^\d+\s+\S/.test(line) && line.length > HEADING_MAX) return "note";
  if (line.length <= HEADING_MAX && !/[.;:!?,]$/.test(line)) return "heading";
  return "text";
}

export function ProtocolText({ text }: { text: string }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const actionRef = useRef<HTMLParagraphElement>(null);
  // The first line is the chunk header ("PSC - Hémorragies"), already shown as the title.
  const lines = text.split("\n").slice(1).filter((l) => l.trim());
  const actionIndex = lines.findIndex((l) => ACTION_HEADING.test(l));

  useEffect(() => {
    if (boxRef.current && actionRef.current) {
      // .protocol-text is position: relative, so offsetTop is measured from the box itself.
      boxRef.current.scrollTop = actionRef.current.offsetTop - 4;
    }
  }, []);

  return (
    <div className="protocol-text" ref={boxRef} lang="fr" dir="ltr">
      {lines.map((line, i) => {
        const kind = lineKind(line);
        const content =
          kind === "bullet" ? line.replace(/^[•●▪]\s*/, "") : kind === "sub" ? line.slice(2) : line;
        const isAction = i === actionIndex;
        return (
          <p key={i} ref={isAction ? actionRef : undefined} className={`pt-${kind}${isAction ? " pt-action" : ""}`}>
            {content}
          </p>
        );
      })}
    </div>
  );
}
