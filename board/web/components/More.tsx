// A column's list, capped so the page fits one screen (the owner's 2000×1125 among them) without
// the page scrolling: the first few, then "Show N more". Opened, the list scrolls inside its own
// column, never the page; "Show fewer" puts it back. Each column says what it holds in the button's
// hint, so the count is never a mystery.
import { useState, type ReactNode } from "react";

export function Capped({ items, cap, what, className = "rm-list", hint }: {
  /** The list's items, already in the order a person reads them: the most important first. */
  items: ReactNode[];
  cap: number;
  /** What the hidden ones are, in a few words: "finished items", "sessions waiting". */
  what: string;
  className?: string;
  hint?: string;
}) {
  const [open, setOpen] = useState(false);
  const more = items.length - cap;
  const shown = open || more <= 0 ? items : items.slice(0, cap);
  return (
    <>
      <ul className={`${className}${open && more > 0 ? " gx-scroll" : ""}`}>{shown}</ul>
      {more > 0 && (
        <button type="button" className="gx-more" aria-expanded={open} onClick={() => setOpen((o) => !o)}
          title={open ? `Show fewer: back to the first ${cap}` : hint ?? `Show the other ${more} ${what}: the list scrolls inside this column`}>
          {open ? "Show fewer" : `Show ${more} more`}
        </button>
      )}
    </>
  );
}
