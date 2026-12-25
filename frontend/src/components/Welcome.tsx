import orb from "../assets/orb.webp";
import { useI18n } from "../i18n";
import { Title } from "./Title";

/** Each example goes into the input so it can be edited before it is sent. */
export function Welcome({ onExample }: { onExample: (text: string) => void }) {
  const { t } = useI18n();
  return (
    <div className="welcome">
      <div className="welcome-head">
        <Title parts={t.welcome.title} />
        <p>{t.welcome.subtitle}</p>
      </div>
      <div className="orb-stage" aria-hidden="true">
        <img className="orb" src={orb} alt="" width={720} height={720} />
        <img className="orb-reflection" src={orb} alt="" width={720} height={720} />
      </div>
      <div className="examples" role="group" aria-label={t.welcome.examples}>
        {t.examples.map((e) => (
          <button key={e.label} type="button" title={e.text} onClick={() => onExample(e.text)}>
            {e.label}
          </button>
        ))}
      </div>
    </div>
  );
}
