import orb from "../assets/orb.webp";
import { useI18n } from "../i18n";
import { Title } from "./Title";

const TEAM = [
  { name: "Abdessettar Fatima-Ezzahra", initials: "AF" },
  { name: "EL Haouat Nawar", initials: "EN" },
];

export function SettingsView() {
  const { t } = useI18n();
  return (
    <div className="page credits">
      <img className="credits-orb" src={orb} alt="" width={720} height={720} />
      <Title parts={t.credits.title} />
      <ul className="team">
        {TEAM.map((person) => (
          <li key={person.name} className="person">
            <div className="person-inner">
              <span className="monogram" aria-hidden="true">
                {person.initials}
              </span>
              <h2 dir="ltr">{person.name}</h2>
              <p>{t.credits.role}</p>
            </div>
          </li>
        ))}
      </ul>
      <p className="credits-foot">
        {t.appName} · {t.credits.foot}
      </p>
    </div>
  );
}
