// The ways forward on a card that needs a person (the approved card, direction A): each choice is a
// pill whose hint is the sentence saying what it does. "Drop it…" asks once to be sure. A choice the
// board can send (can_act: an owner signed in with their account) goes as the owner, a direction to
// VECTOR or an answer to the ghost, and the card says what the store said ("Sent to VECTOR: he'll
// do it and tell you here."). Otherwise the card shows the exact words to tell VECTOR, with a copy
// button and why the board can't send them (ActWhy), and never sends him to another site.
import { createContext, useContext, useState } from "react";
import { Icon } from "@/components/ui";
import { DECIDE_KINDS, type ShiftAsk, type ShiftChoice, type ShiftChoiceState } from "@/lib/api/types";

const ICON: Record<ShiftChoice["kind"], string> = {
  retry: "i-restart", retry_narrow: "i-restart", handoff: "i-person", drop: "i-remove", accept: "i-add", decline: "i-cancel",
  run_again: "i-run", pause_job: "i-pause", answer: "i-ask",
};
// the first choice amber, unless the card names its pick: then the pick is the amber one
const TONE = (i: number, c: ShiftChoice, pick: string | null) =>
  (c.kind === "drop" || c.kind === "decline" ? "quiet" : (pick ? c.id === pick : i === 0) ? "amb" : "sec");

/** Why the board can't send a choice for this person ("Sign in again to act."), from act_why. */
export const ActWhy = createContext("");

export function Choices({ ask, canAct, big = false, onChoose, chose = null, pick = null, question = true }: {
  ask: ShiftAsk;
  /** The store card's pick (agents #280): the id of the choice the ghost recommends, marked on its button. */
  pick?: string | null;
  /** Whether to say the question: a card drawn from the store's card says Why you instead. */
  question?: boolean;
  /** The latest choice made on this card and what came of it (the store's), when there is one. */
  chose?: ShiftChoiceState | null;
  canAct: boolean;
  /** The ticket page: the question larger and each choice's sentence beside it. */
  big?: boolean;
  /** Sends the choice; resolves with the store's words, throws an Error with why it wasn't sent. */
  onChoose?: (c: ShiftChoice, note: string) => Promise<string | void>;
}) {
  const why = useContext(ActWhy);
  // a choice the store's decide route takes (a card the tick asked): the store's outcome, never words for VECTOR
  const decides = (c: ShiftChoice | null) => !!c && ask.by === "tick" && DECIDE_KINDS.includes(c.kind) && canAct && !!onChoose;
  const [picked, setPicked] = useState<ShiftChoice | null>(null);
  const [confirming, setConfirming] = useState<ShiftChoice | null>(null);
  const [note, setNote] = useState("");
  const [copied, setCopied] = useState(false);
  const [sent, setSent] = useState<"" | "sending" | "sent" | "failed">("");
  const [said, setSaid] = useState("");

  const choose = async (c: ShiftChoice) => {
    if ((c.kind === "drop" || c.kind === "decline") && confirming?.id !== c.id) {
      setConfirming(c);
      return;
    }
    setConfirming(null);
    setPicked(c);
    setCopied(false);
    setSent("");
    setSaid("");
    // "Try again, narrower" waits for the narrower brief, then Send
    if (canAct && onChoose && c.kind !== "retry_narrow") await send(c);
  };
  const send = async (c: ShiftChoice) => {
    if (canAct && onChoose) {
      setSent("sending");
      setSaid("");
      try {
        setSaid((await onChoose(c, note)) || "");
        setSent("sent");
      } catch (e) {
        setSaid(e instanceof Error ? e.message : "");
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

  // the pick marks a button only when it is one of the card's choices
  const mine = pick && ask.choices.some((c) => c.id === pick) ? pick : null;
  const chosenLabel = chose ? ask.choices.find((c) => c.kind === chose.kind)?.label ?? "your choice" : "";
  if (chose?.state === "queued" && !sent)
    return (
      <div className={`ch${big ? " ch-big" : ""}`}>
        <p className="ch-out ch-chosen" role="status" title="The store has your choice; the shift carries it out and says here what came of it">
          <Icon id="i-voice" size={16} /> You chose {chosenLabel}: the shift is carrying it out. What came of it shows here.
        </p>
      </div>
    );
  return (
    <div className={`ch${big ? " ch-big" : ""}`}>
      {chose && chose.state !== "queued" && chose.line && (
        <p className={`ch-chosen small${chose.state === "refused" ? " warn" : ""}`} role="status" title={`What came of your last choice on this card (${chosenLabel})`}>
          {chose.line}
        </p>
      )}
      {question && ask.question && <p className="ch-q">{ask.question}</p>}
      <div className={big ? "ch-rows" : "ch-pills"}>
        {ask.choices.map((c, i) => (
          <span key={c.id} className="ch-opt">
            <button type="button" className={`ch-pill ch-${TONE(i, c, mine)}${picked?.id === c.id ? " on" : ""}${c.id === mine ? " ch-picked" : ""}`}
              onClick={() => void choose(c)} aria-pressed={picked?.id === c.id}
              title={`${c.id === mine ? "My pick: " : ""}${c.label}: ${c.does}${c.id === mine ? " The ghost recommends this one; the card says why" : ""}`}>
              <Icon id={ICON[c.kind]} size={16} />
              {c.label}{c.kind === "drop" || c.kind === "decline" ? "…" : ""}
              {c.id === mine && <span className="ch-mine">My pick</span>}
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
        <span className="ch-narrow">
          <input className="ch-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300}
            placeholder={decides(picked) ? "Narrow it to…" : "Narrow it to… (optional)"}
            aria-label="The narrower task, in your words" title="The narrower task, in your words: it goes with the direction. Optional" />
          {canAct && onChoose && (
            <button type="button" className="ch-pill ch-amb" onClick={() => void send(picked)} title={`Send: ${picked.does}`}
              disabled={decides(picked) && !note.trim()}>
              <Icon id="i-voice" size={16} />
              Send
            </button>
          )}
        </span>
      )}
      {picked && !(canAct && onChoose && !sent) && (
        <div className="ch-out" role="status">
          {canAct && onChoose ? (
            sent === "sent" ? <span><Icon id="i-voice" size={16} /> {said || "Sent to VECTOR: he'll do it and tell you here."}</span>
              : sent === "failed" ? (decides(picked) ? <span className="warn">{said || "The store didn't take that choice."}</span>
                : <span className="warn">{said ? `${said} ` : "It wasn't sent. "}Try again, or tell VECTOR: “{words}”</span>)
              : <span>Sending…</span>
          ) : (
            <>
              <span title={`${why || "The board can't act for you here"}: tell VECTOR these words on your phone or desktop, and he does it`}>
                Tell VECTOR: <q>{words}</q>
              </span>
              <button type="button" className="ch-pill ch-sec ch-copy" onClick={() => void copy()} title="Copy these words, to paste to VECTOR">
                <Icon id="i-copy" size={16} />
                {copied ? "Copied" : "Copy"}
              </button>
              {why && <span className="ch-why small muted">{why}</span>}
            </>
          )}
        </div>
      )}
    </div>
  );
}
