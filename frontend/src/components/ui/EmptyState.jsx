import Icon from "./Icon.jsx";

// Informative empty-state placeholder instead of a blank screen (SRS §4.13.1).
export default function EmptyState({ title = "Nothing here yet", message, action }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-card border border-dashed
                    border-slate-200 py-12 text-center dark:border-slate-700">
      <Icon name="inbox" className="h-9 w-9 text-slate-300 dark:text-slate-600" strokeWidth={1.5} />
      <h3 className="font-medium text-slate-700 dark:text-slate-200">{title}</h3>
      {message && <p className="max-w-sm text-sm text-slate-500">{message}</p>}
      {action}
    </div>
  );
}
