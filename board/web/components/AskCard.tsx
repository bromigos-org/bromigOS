// The store's one card shape and the work's purpose line (agents docs/sessions.md, "Cards" and
// "Purpose"; FIELDS.md §2), drawn the same on the room's cards, the Command Center's and a ticket's
// page: what it is, why you, what was checked, and the ghost's pick with why; then the card's choices
// as buttons, the pick's marked on its own button (components/Choices.tsx). Without the store's card
// (an older store) the cards keep the board's own words.
import type { ShiftCard, ShiftPurpose } from "@/lib/api/types";

const PART_HINT = {
  what: "What it is: where the work stands, in plain words",
  why: "Why you: why this one waits on your answer",
  checked: "What was checked: what was tried and looked at before asking you",
  pick: "My pick: the ghost's recommendation among the choices, and why. Its button is marked",
};

/** The card's parts in their order. `what: false` leaves out What it is where the page already
 *  says it (the ticket page's summary), or where it only repeats the card's title. */
export function CardParts({ card, what = true }: { card: ShiftCard; what?: boolean }) {
  return (
    <dl className="cd" aria-label="The card: what it is, why you, what was checked, and the pick">
      {what && card.what && (
        <div className="cd-part cd-what" title={PART_HINT.what}>
          <dt>What it is</dt>
          <dd>{card.what}</dd>
        </div>
      )}
      {card.why_you && (
        <div className="cd-part cd-why" title={PART_HINT.why}>
          <dt>Why you</dt>
          <dd>{card.why_you}</dd>
        </div>
      )}
      {card.checked && (
        <div className="cd-part cd-checked" title={PART_HINT.checked}>
          <dt>What was checked</dt>
          <dd>{card.checked}</dd>
        </div>
      )}
      {card.pick && (
        <div className="cd-part cd-pick" title={PART_HINT.pick}>
          <dt>My pick</dt>
          <dd><b>{card.pick.label}</b>{card.pick.why ? <span className="cd-pick-why">{` ${card.pick.why}`}</span> : null}</dd>
        </div>
      )}
    </dl>
  );
}

const words = (t: string) => t.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();

/** Whether a goal only says the title again (the store's own goal is the title's first words). */
export const restates = (goal: string, title: string): boolean => {
  const g = words(goal), t = words(title);
  return !g || t.startsWith(g) || g.startsWith(t);
};

/** The purpose line under a card's title, when the lead put it in words (the store's own facts say
 *  no more than the card's sentence): its goal, when it says more than the title, and its state,
 *  when the card's sentence (`said`) doesn't already say it. */
export function PurposeLine({ p, title, said = "", lead = false }: { p: ShiftPurpose; title: string; said?: string;
  /** Run into the card's own sentence (it leads it, in ink), rather than a line of its own. */
  lead?: boolean }) {
  if (p.by !== "model") return null;
  const goal = restates(p.goal, title) ? "" : p.goal;
  // the state is left out when every word of it is in the card's sentence already
  const known = new Set(words(said).split(" "));
  const state = p.state && !words(p.state).split(" ").every((w) => known.has(w)) ? p.state : "";
  if (!goal && !state) return null;
  if (lead)
    return (
      <span className="pp-lead" title={`What it's for${p.stage_words ? ` (${p.stage_words})` : ""}, in at most six words`}>
        {goal && <span className="pp-goal">{goal}</span>}
        {state && <span className="pp-state">{state}</span>}{" "}
      </span>
    );
  return (
    <span className="rm-purpose" title={`What it's for and where it is${p.stage_words ? ` (${p.stage_words})` : ""}, in at most six words each`}>
      {goal && <span className="pp-goal">{goal}</span>}
      {state && <span className="pp-state">{state}</span>}
    </span>
  );
}

const STAGE_HINT = "How far it got, as the facts allow: asked, planned, being built, built, approved and waiting to merge, merged";

/** The ticket page's Purpose line: the goal, the state and the stage, a short bar with its words. */
export function PurposeFull({ p }: { p: ShiftPurpose }) {
  return (
    <span className="pp-full">
      {p.goal && <span className="pp-goal">{p.goal}</span>}
      {p.state && <span className="pp-state">{p.state}</span>}
      {p.stage !== null && (
        <span className="pp-stage" title={`${STAGE_HINT}. Now: ${p.stage_words || `${p.stage} of 100`}`}>
          <span className="pp-bar" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={p.stage}
            aria-label={`How far it got: ${p.stage_words || `${p.stage} of 100`}`}>
            <span style={{ width: `${p.stage}%` }} />
          </span>
          {p.stage_words && <span className="small">{p.stage_words}</span>}
        </span>
      )}
    </span>
  );
}
