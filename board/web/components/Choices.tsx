// The ways forward on a card that needs a person (the approved card, direction A): each choice is a
// pill whose hint is the sentence saying what it does. "Drop it…" asks once to be sure. A choice the
// board can send (can_act, once it holds an acting sign-in) goes to VECTOR as a plain direction and
// the card says "Sent to VECTOR"; until then the card shows the exact words to tell VECTOR, with a
// copy button, and never sends him to another site.
import { useState } from "react";
import { Icon } from "@/components/ui";
import type { ShiftAsk, ShiftChoice } from "@/lib/api/types";

const ICON: Record<ShiftChoice["kind"], string> = {
  retry: "i-restart", retry_narrow: "i-restart", handoff: "i-person", drop: "i-remove", accept: "i-add", decline: "i-cancel",
  run_again: "i-run", pause_job: "i-pause", answer: "i-ask",
};
const TONE = (i: number, c: ShiftChoice) => (c.kind === "drop" || c.kind === "decline" ? "quiet" : i === 0 ? "amb" : "sec");

export function Choices({ ask, canAct, big = false, onChoose }: {
  ask: ShiftAsk;
  canAct: boolean;
  /** The ticket page: the question larger and each choice's sentence beside it. */
  big?: boolean;
  onChoose?: (c: ShiftChoice, note: string) => Promise<void>;
}) {
  const [picked, setPicked] = useState<ShiftChoice | null>(null);
  const [confirming, setConfirming] = useState<ShiftChoice | null>(null);
  const [note, setNote] = useState("");
  const [copied, setCopied] = useState(false);
  const [sent, setSent] = useState<"" | "sending" | "sent" | "failed">("");

  const choose = async (c: ShiftChoice) => {
    if ((c.kind === "drop" || c.kind === "decline") && confirming?.id !== c.id) {
      setConfirming(c);
      return;
    }
    setConfirming(null);
    setPicked(c);
    setCopied(false);
    if (canAct && onChoose) {
      setSent("sending");
      try {
        await onChoose(c, note);
        setSent("sent");
      } catch {
        setSent("failed");
      }
    }
  };
  const words = picked ? `${picked.direction}${note.trim() ? ` ${note.trim()}` : ""}` : "";
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(words);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className={`ch${big ? " ch-big" : ""}`}>
      {ask.question && <p className="ch-q">{ask.question}</p>}
      <div className={big ? "ch-rows" : "ch-pills"}>
        {ask.choices.map((c, i) => (
          <span key={c.id} className="ch-opt">
            <button type="button" className={`ch-pill ch-${TONE(i, c)}${picked?.id === c.id ? " on" : ""}`} onClick={() => void choose(c)}
              aria-pressed={picked?.id === c.id} title={`${c.label}: ${c.does}`}>
              <Icon id={ICON[c.kind]} size={16} />
              {c.label}{c.kind === "drop" || c.kind === "decline" ? "…" : ""}
            </button>
            {big && <span className="ch-does">{c.does}</span>}
          </span>
        ))}
      </div>
      {confirming && (
        <div className="ch-confirm" role="alertdialog" aria-label={`${confirming.label}?`}>
          <span>{confirming.label}? {confirming.does}</span>
          {confirming.kind === "decline" && (
            <input className="ch-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="Why? (optional)"
              aria-label="Why: a reason that goes with the decline" title="A reason that goes with the decline: optional" />
          )}
          <button type="button" className="ch-pill ch-danger" onClick={() => void choose(confirming)} title={`Yes: ${confirming.does}`}>
            {confirming.label}
          </button>
          <button type="button" className="ch-pill ch-quiet" onClick={() => setConfirming(null)} title="Cancel: nothing changes">Cancel</button>
        </div>
      )}
      {picked?.kind === "retry_narrow" && !sent && (
        <input className="ch-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} placeholder="Narrow it to… (optional)"
          aria-label="The narrower task, in your words" title="The narrower task, in your words: it goes with the direction. Optional" />
      )}
      {picked && (
        <div className="ch-out" role="status">
          {canAct ? (
            sent === "sent" ? <span><Icon id="i-voice" size={16} /> Sent to VECTOR: he'll do it and tell you here.</span>
              : sent === "failed" ? <span className="warn">It didn't reach VECTOR. Try again, or tell him: “{words}”</span>
              : <span>Sending to VECTOR…</span>
          ) : (
            <>
              <span title="The board can't act for you yet: tell VECTOR these words on your phone or desktop, and he does it">
                Tell VECTOR: <q>{words}</q>
              </span>
              <button type="button" className="ch-pill ch-sec ch-copy" onClick={() => void copy()} title="Copy these words, to paste to VECTOR">
                <Icon id="i-copy" size={16} />
                {copied ? "Copied" : "Copy"}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
