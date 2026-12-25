/** Page title in four parts: faded start, main words, faded end, second line. */
export function Title({ parts }: { parts: string[] }) {
  const [start, main, end, second] = parts;
  return (
    <h1>
      <span className="fade-start">{start}</span> {main} {end && <span className="fade-end">{end}</span>} <br />
      {second}
    </h1>
  );
}
