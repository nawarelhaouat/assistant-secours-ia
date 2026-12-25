import { useEffect, useState } from "react";

export type View = "conversation" | "historique" | "parametres";

function currentView(): View {
  const name = location.hash.replace(/^#\/?/, "");
  return name === "historique" || name === "parametres" ? name : "conversation";
}

/** The page is kept in the URL hash, so reload and the browser's back button work. */
export function useView(): [View, (view: View) => void] {
  const [view, setView] = useState(currentView);
  useEffect(() => {
    const onChange = () => setView(currentView());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return [view, (next) => (location.hash = `/${next}`)];
}
