import orb from "../assets/orb.webp";

// Each example goes into the input so it can be edited before it is sent.
const EXAMPLES = [
  { label: "Saignement", lang: "fr", text: "Il saigne beaucoup du bras, il est conscient et me parle." },
  { label: "Ne respire plus", lang: "fr", text: "Mon père est tombé, il ne répond plus et ne respire plus." },
  { label: "Étouffement en darija", lang: "fr", text: "weldi bla3 chi 7aja o ma9adrch ytnfes" },
  { label: "حرق", lang: "ar", text: "ابني حرق يده بالماء الساخن" },
];

export function Welcome({ onExample }: { onExample: (text: string) => void }) {
  return (
    <div className="welcome">
      <div className="welcome-head">
        <h1>
          <span className="fade-start">Décrivez</span> la situation <span className="fade-end">et</span>{" "}
          <br />
          trouvez les bons gestes
        </h1>
        <p>Écrivez en français, en arabe ou en darija.</p>
      </div>
      <div className="orb-stage" aria-hidden="true">
        <img className="orb" src={orb} alt="" width={720} height={720} />
        <img className="orb-reflection" src={orb} alt="" width={720} height={720} />
      </div>
      <div className="examples" role="group" aria-label="Exemples de situations">
        {EXAMPLES.map((e) => (
          <button key={e.label} type="button" lang={e.lang} title={e.text} onClick={() => onExample(e.text)}>
            {e.label}
          </button>
        ))}
      </div>
    </div>
  );
}
