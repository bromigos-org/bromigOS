// A column's list, capped so the page fits one screen (the owner's 2000×1125 among them) without
// the page scrolling: the first few, then a round icon button with the number left ("+3"). Opened,
// the list scrolls inside its own column, never the page; the same button puts it back. Its
// accessible name and its hover hint say what it shows ("Show 3 more finished items"), so the
// count is never a mystery.
import { useState, type ReactNode } from "react";
import { Icon } from "@/components/ui";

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
  const name = open ? `Show fewer ${what}` : `Show ${more} more ${what}`;
  return (
    <>
      {/* Opened, the list scrolls inside its column: it takes the keyboard's focus and says what it
          holds, so it can be scrolled without a mouse (axe "scrollable-region-focusable"). */}
      <ul className={`${className}${open && more > 0 ? " gx-scroll" : ""}`}
        {...(open && more > 0 ? { tabIndex: 0, "aria-label": `All ${items.length} ${what}` } : {})}>{shown}</ul>
      {more > 0 && (
        <button type="button" className={`gx-more gx-ib${open ? " on" : ""}`} aria-expanded={open} aria-label={name} onClick={() => setOpen((o) => !o)}
          title={open ? `Show fewer: back to the first ${cap}` : hint ?? `Show the other ${more} ${what}: the list scrolls inside this column`}>
          <Icon id="i-chev" size={16} className="gx-chev" />
          <span className="gx-more-n mono" aria-hidden="true">{open ? `−${more}` : `+${more}`}</span>
        </button>
      )}
    </>
  );
}
