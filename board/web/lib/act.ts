// Sending a card's choice as the signed-in owner (docs/board.md, "Acting from the board"): the
// service checks it against the card and hands it to the lab's follower, which sends it to the
// company's store under the owner's own sign-in. This waits for the follower's receipt and says
// what it says: "Sent to VECTOR: he'll do it and tell you here.", "Answered Q-42: …", or why not.
import { api, ApiError } from "@/lib/api/client";
import type { ActTarget, ShiftChoice } from "@/lib/api/types";

const EVERY_MS = 1_000;
const GIVE_UP_MS = 60_000;

/** The receipt's words once the choice was sent; throws an Error with the words when it wasn't. */
export async function sendChoice(target: ActTarget, choice: ShiftChoice, note: string, sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))): Promise<string> {
  let got;
  try {
    got = await api().shiftAct(target, choice.id, note.trim());
  } catch (e) {
    throw new Error(e instanceof ApiError ? e.message : "The board couldn't send it.");
  }
  const end = Date.now() + GIVE_UP_MS;
  while (got.status === "queued") {
    if (Date.now() > end) throw new Error("The lab's follower hasn't sent it yet, so it may not go.");
    await sleep(EVERY_MS);
    try {
      got = await api().actReceipt(got.id);
    } catch {
      // a lost answer is asked again, until it gives up
    }
  }
  if (got.status === "failed") throw new Error(got.words || "It wasn't sent.");
  return got.words;
}
