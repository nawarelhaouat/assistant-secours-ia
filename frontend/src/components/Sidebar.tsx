import { LANGUAGES, useI18n } from "../i18n";
import type { Theme } from "../theme";
import type { View } from "../useView";
import { Dropdown } from "./Dropdown";
import { HistoryIcon, Logo, MoonIcon, SettingsIcon, SparkleIcon, SunIcon, TranslateIcon } from "./Icons";

const ITEMS = [
  { view: "conversation", label: "conversation", Icon: SparkleIcon },
  { view: "historique", label: "history", Icon: HistoryIcon },
  { view: "parametres", label: "settings", Icon: SettingsIcon },
] as const;

interface Props {
  view: View;
  theme: Theme;
  onToggleTheme: () => void;
}

export function Sidebar({ view, theme, onToggleTheme }: Props) {
  const { t, language, setLanguage } = useI18n();
  const dark = theme === "dark";
  return (
    <aside className="sidebar">
      <Logo />
      <nav aria-label={t.nav.label}>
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
            {t.nav[label]}
          </a>
        ))}
      </nav>
      <div className="preferences">
        <Dropdown
          className="interface-language"
          buttonClassName="nav-item"
          label={t.interfaceLanguage}
          value={language}
          options={LANGUAGES}
          onChange={setLanguage}
        >
          <span className="nav-icon">
            <TranslateIcon size={22} />
          </span>
          {LANGUAGES.find((l) => l.value === language)?.label}
        </Dropdown>
        <button
          type="button"
          className="nav-item"
          onClick={onToggleTheme}
          aria-label={dark ? t.theme.toLight : t.theme.toDark}
        >
          <span className="nav-icon">{dark ? <SunIcon size={22} /> : <MoonIcon size={22} />}</span>
          {dark ? t.theme.light : t.theme.dark}
        </button>
      </div>
    </aside>
  );
}
