import { useRef } from "react";

// 6-digit one-time-code entry: individual boxes with auto-advance, backspace,
// arrow-key navigation and paste. Controlled via a compact digit string
// (e.g. "1234") so the parent can submit `code` directly.
export default function OtpInput({
  value = "",
  onChange,
  length = 6,
  disabled = false,
  autoFocus = true,
}) {
  const refs = useRef([]);
  const focusBox = (idx) => refs.current[Math.max(0, Math.min(idx, length - 1))]?.focus();

  function handleChange(i, e) {
    const digit = e.target.value.replace(/\D/g, "").slice(-1);
    if (!digit) return;
    const next = (value + digit).slice(0, length);
    onChange(next);
    focusBox(next.length);
  }

  function handleKeyDown(i, e) {
    if (e.key === "Backspace") {
      e.preventDefault();
      if (!value) return;
      const next = value.slice(0, -1);
      onChange(next);
      focusBox(next.length);
    } else if (e.key === "ArrowLeft") {
      focusBox(i - 1);
    } else if (e.key === "ArrowRight") {
      focusBox(i + 1);
    }
  }

  function handlePaste(e) {
    e.preventDefault();
    const digits = (e.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, length);
    if (!digits) return;
    onChange(digits);
    focusBox(digits.length);
  }

  return (
    <div className="grid gap-1.5 sm:gap-2" style={{ gridTemplateColumns: `repeat(${length}, minmax(0, 1fr))` }} onPaste={handlePaste}>
      {Array.from({ length }).map((_, i) => (
        <input
          key={i}
          ref={(el) => (refs.current[i] = el)}
          type="text"
          inputMode="numeric"
          autoComplete={i === 0 ? "one-time-code" : "off"}
          maxLength={1}
          disabled={disabled}
          autoFocus={autoFocus && i === 0}
          aria-label={`Digit ${i + 1}`}
          value={value[i] || ""}
          onChange={(e) => handleChange(i, e)}
          onKeyDown={(e) => handleKeyDown(i, e)}
          onFocus={() => focusBox(value.length)}
          className="h-12 w-full min-w-0 rounded-lg border border-slate-300 text-center text-lg font-semibold
                     text-slate-800 outline-none transition focus:border-brand focus:ring-2
                     focus:ring-brand/20 disabled:opacity-50 dark:border-slate-600
                     dark:bg-slate-700 dark:text-slate-100"
        />
      ))}
    </div>
  );
}
