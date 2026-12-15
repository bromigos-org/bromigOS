// The room's proof shelf (docs/shift.md, "On the Lab board"): the Finished column, each row with its
// one mark of proof, opening its ticket's page (#c/<company>/s/<session>, views/Session.tsx). Its own
// module, apart from the room and the page: it needs only the company's room as the store gave it.
import { Capped } from "@/components/More";
import { Age, changedLine, clauseCut, CoChip, ColHead, Face, proofOnce, repoOf } from "@/components/ShiftParts";
import type { ShiftRoom } from "@/lib/api/types";
import { routeHash } from "@/lib/routes";

// How many finished rows show before "Show N more", so the room fits one screen
const CAP = 4;

/** Finished: one row each, its face, its title, its company, what changed when the ghost recorded
 *  it, its age, and one mark: the merge (or, without one, the strongest proof). The rest of its proof
 *  and its sealed editions are on its page, one click away; the mark's hint lists them too. */
export function ProofShelf({ room }: { room: ShiftRoom }) {
  return (
    <section className="gx-col" aria-label="Finished" title="Finished: work with the evidence the store recorded for it (a merge, a passed review, a receipt), newest first. Each row opens its page, with all its proof and its sealed editions. Nothing a worker only claimed">
      <ColHead icon="i-shares" tone="done" title="Finished" count={room.shelf.length} hint="Finished work, each with one mark of its proof" />
      {room.shelf.length === 0 ? (
        <p className="small muted gx-empty">No finished work with recorded proof yet.</p>
      ) : (
        <Capped what="finished items" cap={CAP} items={room.shelf.map((r) => {
          const proof = proofOnce(r.proof);
          const mark = proof[0];
          const label = mark ? (mark.kind === "pr" ? `merged ${mark.label.replace(/^merged\s+/, "").replace(/^[^#]*(?=#)/, "")}` : mark.label) : "";
          const eds = r.editions.length ? ` · ${r.editions.length} sealed edition${r.editions.length === 1 ? "" : "s"}` : "";
          const hint = proof.map((p) => `${p.label}${p.who ? ` (${p.who})` : ""}`).join(" · ") + eds;
          const what = changedLine(r, mark?.kind === "pr" ? label.replace(/^merged\s+/, "") : "");
          const repo = repoOf(r);
          const title = r.plain_title || r.title;
          return (
            <li key={r.id} className="gx-card rm-done">
              <span className="gx-row">
                <Face ghost={r.ghost} lane="finished" size={28} />
                <span className="gx-text">
                  <a className="rm-title rm-open" href={routeHash(r.route) ?? "#room"} title={`${title}: open its page, with all its proof${eds ? " and its sealed editions" : ""}`}>{title}</a>
                  <span className="rm-meta small">
                    <CoChip co={room.tenant} />
                    {repo && <span title="The repository the work is in">{repo}</span>}
                  </span>
                  <span className="rm-what" title={`What changed: ${what}`}>{clauseCut(what, 72)}</span>
                </span>
                <span className="rm-end">
                  {mark && (mark.url ? (
                    <a className="chip gx-ok rm-mark" href={mark.url} target="_blank" rel="noreferrer noopener" title={`${hint}: open its source`}>✓ {label}</a>
                  ) : (
                    <span className="chip gx-ok rm-mark" title={hint}>✓ {label}</span>
                  ))}
                  <Age at={r.updated_at} what="Finished" />
                </span>
              </span>
            </li>
          );
        })} />
      )}
    </section>
  );
}
