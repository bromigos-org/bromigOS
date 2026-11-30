// The ways forward for a Command Center item that needs a person (the same words as the room's
// cards: homelab/lib/bromigos_homelab/shift.py ask_of). The store's Command Center sends the kind
// but not the choices yet (FIELDS.md, "snapshot.ask"), so they are made here from the kind, in fixed
// words. A ghost's question keeps its own options; a drafted job and a feedback change are
// answered where they live.
import type { OvNeed, ShiftAsk } from "@/lib/api/types";

export function needChoices(n: OvNeed): ShiftAsk | null {
  const ref = n.ref || n.short_id || "it";
  const job = n.title.replace(/ failed$/i, "");
  switch (n.kind) {
    case "stuck":
      return { question: "Try once more, or stop here?", choices: [
        { id: "retry_narrow", kind: "retry_narrow", label: "Try again, narrower", does: "One more try with a narrower brief. You can say what to narrow it to.",
          direction: `Try ${ref} again with a narrower task.` },
        { id: "handoff", kind: "handoff", label: "Hand to the coordinator", does: "The coordinator decides how to finish it and tells you.",
          direction: `Hand ${ref} to the coordinator to finish.` },
        { id: "drop", kind: "drop", label: "Drop it", does: "Closes the ticket and its branch. Nothing merges; you can reopen it later.",
          direction: `Drop ${ref}: close the ticket and its branch.` },
      ] };
    case "failed_run":
      return { question: "Run it again, or pause the job?", choices: [
        { id: "run_again", kind: "run_again", label: "Run it again", does: `Starts ${job} once more, now.`, direction: `Run the ${job} job again now.` },
        { id: "pause_job", kind: "pause_job", label: "Pause the job", does: `Stops ${job}'s runs until you resume it.`, direction: `Pause the ${job} job.` },
      ] };
    case "intake":
    case "proposal":
      return { question: "Take this on?", choices: [
        { id: "accept", kind: "accept", label: "Accept", does: "Moves it into the work: a ghost picks it up.", direction: `Accept ${ref}.` },
        { id: "decline", kind: "decline", label: "Decline", does: "Closes the proposal. You can say why.", direction: `Decline ${ref}.` },
      ] };
    default:
      return null;
  }
}
