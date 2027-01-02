import { useRef } from "react";

// 6-digit one-time-code entry: individual boxes with auto-advance (typing a
// digit moves the cursor to the next box), backspace, arrow-key navigation and
// paste. Controlled via a compact digit string (e.g. "1234") so the parent can
// submit `code` directly.
export default function OtpInput({
  value = "",
  onChange,
  length = 6,
  disabled = false,
  autoFocus = true,
}) {
  const refs = useRef([]);
  const focusBox = (idx) => {
    const target = refs.current[Math.max(0, Math.min(idx, length - 1))];
    if (target) {
      target.focus();
      try { target.select(); } catch { /* ignore */ }
    }
  };

  function handleChange(i, e) {
    const digit = (e.target.value || "").replace(/\D/g, "").slice(-1);
    if (!digit) return;
    // Never leave a gap: typing into a box beyond the next empty one fills the
    // next empty box instead.
    const target = Math.min(i, value.length);
    const chars = value.padEnd(length, " ").split("");
    chars[target] = digit;
    const next = chars.join("").replace(/\s/g, "").slice(0, length);
    onChange(next);
    // Auto-advance to the next empty box (or the last box once complete).
    focusBox(Math.min(next.length, length - 1));
  }

  function handleKeyDown(i, e) {
    if (e.key === "Backspace") {
      e.preventDefault();
      if (!value) return;
      if (i >= value.length) {
        // Cursor sits on an empty box: delete the last typed digit.
        const next = value.slice(0, -1);
        onChange(next);
        focusBox(next.length);
      } else {
        // Clear the digit in the focused box and stay there.
        onChange(value.slice(0, i) + value.slice(i + 1));
        focusBox(i);
      }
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
    focusBox(Math.min(digits.length, length - 1));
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
          onFocus={(e) => { try { e.target.select(); } catch { /* ignore */ } }}
          className="h-12 w-full min-w-0 rounded-lg border border-slate-300 text-center text-lg font-semibold
                     text-slate-800 outline-none transition focus:border-brand focus:ring-2
                     focus:ring-brand/20 disabled:opacity-50 dark:border-slate-600
                     dark:bg-slate-700 dark:text-slate-100"
        />
      ))}
    </div>
  );
}
