// A founder's Connect from the board (docs/board.md, "Acting from the board"): the service hands it
// to the lab's follower, which asks the lab's connections receiver to start Google's sign-in under
// the owner's own sign-in, and the receipt carries Google's page to open. Nothing secret reaches
// the page: the receiver keeps the sign-in's verifier, and Google sends the browser back to it.
import { api, ApiError } from "@/lib/api/client";

const EVERY_MS = 1_000;
const GIVE_UP_MS = 60_000;

/** Google's consent address and the words to show beside it; throws an Error with the lab's words. */
export async function startConnect(company: string, customerData: Record<string, unknown>,
  sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))): Promise<{ url: string; words: string }> {
  let got;
  try {
    got = await api().shiftConnect(company, "google", customerData);
  } catch (e) {
    throw new Error(e instanceof ApiError ? e.message : "The board couldn't ask the lab.");
  }
  const end = Date.now() + GIVE_UP_MS;
  while (got.status === "queued") {
    if (Date.now() > end) throw new Error("The lab's follower hasn't asked yet, so it may not go.");
    await sleep(EVERY_MS);
    try {
      got = await api().actReceipt(got.id);
    } catch {
      // a lost answer is asked again, until it gives up
    }
  }
  if (got.status === "failed" || !got.auth_url) throw new Error(got.words || "The lab didn't start it.");
  return { url: got.auth_url, words: got.words };
}
