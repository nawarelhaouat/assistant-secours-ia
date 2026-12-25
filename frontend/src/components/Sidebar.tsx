import type { Theme } from "../theme";
import type { View } from "../useView";
import { HistoryIcon, Logo, MoonIcon, SettingsIcon, SparkleIcon, SunIcon } from "./Icons";

const ITEMS = [
  { view: "conversation", label: "Conversation", Icon: SparkleIcon },
  { view: "historique", label: "Historique", Icon: HistoryIcon },
  { view: "parametres", label: "Paramètres", Icon: SettingsIcon },
] as const;

interface Props {
  view: View;
  theme: Theme;
  onToggleTheme: () => void;
}

export function Sidebar({ view, theme, onToggleTheme }: Props) {
  const dark = theme === "dark";
  return (
    <aside className="sidebar">
      <Logo />
      <nav aria-label="Navigation principale">
        {ITEMS.map(({ view: target, label, Icon }) => (
          <a
            key={target}
            className="nav-item"
            href={`#/${target}`}
            aria-current={view === target ? "page" : undefined}
          >
            <span className="nav-icon">
              <Icon size={22} />
            </span>
            {label}
          </a>
        ))}
      </nav>
      <button
        type="button"
        className="nav-item"
        onClick={onToggleTheme}
        aria-label={dark ? "Passer au mode clair" : "Passer au mode sombre"}
      >
        <span className="nav-icon">{dark ? <SunIcon size={22} /> : <MoonIcon size={22} />}</span>
        {dark ? "Clair" : "Sombre"}
      </button>
    </aside>
  );
}
