// The Ghost UI's small parts on the board (brodec docs/GHOST_UI.md; the colours are tokens.css's
// GHOST UI block): a pill button, a round icon tile, a copy button, a person's round face and a
// QR code. Each has a hover hint (title) that says what it is and what it does, and an
// accessible name.
import qrcode from "qrcode-generator";
import { useEffect, useMemo, useRef, useState, type AnchorHTMLAttributes, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { Person } from "@/lib/api/types";
import { Icon, type IconSize } from "./ui";

type PillKind = "primary" | "secondary" | "line" | "quiet" | "danger";

/** A stadium button: icon then word, sentence case (GhostPillButton). */
export function Pill({ icon, children, hint, kind = "secondary", small, className = "", type = "button", ...rest }:
  Omit<ButtonHTMLAttributes<HTMLButtonElement>, "title"> & { icon?: string; hint: string; kind?: PillKind; small?: boolean; children: ReactNode }) {
  return (
    <button type={type} className={["gp", `gp-${kind}`, small ? "gp-sm" : "", className].filter(Boolean).join(" ")} title={hint} {...rest}>
      {icon && <Icon id={icon} size={20} />}
      <span>{children}</span>
    </button>
  );
}

/** The same, as a link. */
export function PillLink({ icon, children, hint, kind = "secondary", small, className = "", ...rest }:
  Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "title"> & { icon?: string; hint: string; kind?: PillKind; small?: boolean; children: ReactNode }) {
  return (
    <a className={["gp", `gp-${kind}`, small ? "gp-sm" : "", className].filter(Boolean).join(" ")} title={hint} {...rest}>
      {icon && <Icon id={icon} size={20} />}
      <span>{children}</span>
    </a>
  );
}

/** A round tile with one icon in it: what a card or a row is about, at a glance. */
export function IconTile({ icon, tone = "neutral", size = 40, hint }: { icon: string; tone?: "neutral" | "accent" | "amber" | "info"; size?: 40 | 48; hint?: string }) {
  return (
    <span className={`gt gt-${tone}${size === 48 ? " gt-48" : ""}`} aria-hidden={hint ? undefined : "true"} role={hint ? "img" : undefined} aria-label={hint} title={hint}>
      <Icon id={icon} size={(size === 48 ? 24 : 20) as IconSize} />
    </span>
  );
}

/** A small chip: a fact in a few words, a mark (planned) or a state. */
export function Chip({ children, hint, tone = "neutral", icon }: { children: ReactNode; hint: string; tone?: "neutral" | "ok" | "amber" | "red" | "info" | "planned"; icon?: string }) {
  return (
    <span className={`gc gc-${tone}`} title={hint}>
      {icon && <Icon id={icon} size={16} />}
      {children}
    </span>
  );
}

/** Copy a command or an address: a round icon button that says, for a moment, that it did. */
export function CopyButton({ text, what }: { text: string; what: string }) {
  const [done, setDone] = useState<"yes" | "no" | null>(null);
  const t = useRef(0);
  useEffect(() => () => window.clearTimeout(t.current), []);
  const say = (d: "yes" | "no") => {
    setDone(d);
    window.clearTimeout(t.current);
    t.current = window.setTimeout(() => setDone(null), 1800);
  };
  return (
    <button
      type="button"
      className={`gi${done === "yes" ? " gi-done" : ""}`}
      aria-label={done === "yes" ? `Copied ${what}` : `Copy ${what}`}
      title={done === "yes" ? "Copied" : done === "no" ? "This browser didn't let the page copy: select the text and copy it" : `Copy ${what}`}
      onClick={() => {
        const ok = () => say("yes"), no = () => say("no");
        try {
          navigator.clipboard ? navigator.clipboard.writeText(text).then(ok, no) : no();
        } catch {
          no();
        }
      }}
    >
      <Icon id={done === "yes" ? "s-done" : "i-copy"} size={20} />
    </button>
  );
}

/** A command, in mono, with its copy button (mono only for data and commands). */
export function Command({ text, what, hint }: { text: string; what: string; hint: string }) {
  return (
    <div className="gcmd" title={hint}>
      <code>{text}</code>
      <CopyButton text={text} what={what} />
    </div>
  );
}

/** A person's round face: their callsign's first letter on the stage, with a ring. (The account
 *  system gives no picture the board may load: the page loads nothing from another site.) */
export function Face({ person, size = 32, role }: { person: Person | null; size?: 24 | 32 | 40 | 56; role?: string | null }) {
  const word = person?.callsign || person?.name || "";
  return (
    <span className={`gf gf-${size}${role === "member" ? " gf-member" : ""}`} aria-hidden="true">
      {word ? word[0].toUpperCase() : <Icon id="i-user" size={size >= 40 ? 24 : 16} />}
    </span>
  );
}

/** A QR code of `text`: dark modules on white with its quiet zone, whatever the theme (a light
 *  code on dark doesn't scan with every camera). Error correction M, as `bromigos login`'s. */
export function Qr({ text, label, size = 168 }: { text: string; label: string; size?: number }) {
  const cells = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(text);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) d += `M${c + 2} ${r + 2}h1v1h-1z`;
    return { n: n + 4, d };
  }, [text]);
  return (
    <svg className="gqr" role="img" aria-label={label} viewBox={`0 0 ${cells.n} ${cells.n}`} width={size} height={size} shapeRendering="crispEdges">
      <title>{label}</title>
      <rect width={cells.n} height={cells.n} fill="#fff" />
      <path d={cells.d} fill="#000" />
    </svg>
  );
}
