import orb from "../assets/orb.webp";

const TEAM = [
  { name: "Abdessettar Fatima-Ezzahra", initials: "AF" },
  { name: "EL Haouat Nawar", initials: "EN" },
];

export function SettingsView() {
  return (
    <div className="page credits">
      <img className="credits-orb" src={orb} alt="" width={720} height={720} />
      <h1>
        <span className="fade-start">Un projet</span> imaginé <span className="fade-end">et</span>{" "}
        <br />
        réalisé par
      </h1>
      <ul className="team">
        {TEAM.map((person) => (
          <li key={person.name} className="person">
            <div className="person-inner">
              <span className="monogram" aria-hidden="true">
                {person.initials}
              </span>
              <h2>{person.name}</h2>
              <p>Ingénierie informatique et logicielle</p>
            </div>
          </li>
        ))}
      </ul>
      <p className="credits-foot">Assistant Secours IA, prototype académique ENSA</p>
    </div>
  );
}
