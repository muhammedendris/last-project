import { useTheme } from "../../context/ThemeContext.jsx";
import Icon from "./Icon.jsx";

// Small icon button that flips between light and dark mode.
export default function ThemeToggle({ className = "" }) {
  const { theme, toggleTheme } = useTheme();
  const dark = theme === "dark";
  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      title={dark ? "Light mode" : "Dark mode"}
      className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-slate-200
                  text-slate-600 transition hover:bg-slate-100 dark:border-slate-700
                  dark:text-slate-300 dark:hover:bg-slate-700 ${className}`}
    >
      <Icon name={dark ? "sun" : "moon"} className="h-[18px] w-[18px]" />
    </button>
  );
}
