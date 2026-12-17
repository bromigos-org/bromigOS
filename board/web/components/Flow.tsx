// Flow on the Lab board (#room/flow): every company's work in motion (docs/shift.md, "Flow").
//
// One line a company, its stations in the order work meets them (Queued, Picked up, Coding, Checks,
// Review, Merge, Pin, Live). Each piece of work is a train: its ghost's face at the station it has
// reached, with a ring that fills as its GitHub Actions jobs finish. What stopped waits on the
// siding under the line. Above the lines, the week per company (started, merged, live) and the
// runner sets with their running and queued runs; under them, every Actions run going on now in the
// companies' repositories, each job with its steps done.
//
// The picture is bromigos_homelab.flowline's answer, the same one the desktop's Flow panel draws.
// Motion means something, and nothing else moves: a train glides to its next station when the
// store says it moved, a job's ring fills when a step finishes, a day's bar grows when work starts,
// and a slow pulse runs along the Checks track only while Actions runs are going. Reduced motion
// turns all of it off; the picture is complete without it.
import { useEffect, useMemo, useRef, useState } from "react";
import type { MergeEntry, MergeEvent, MergeRepo, MergeRun } from "@/lib/api/types";
import * as echarts from "echarts/core";
import { BarChart, ScatterChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { Icon } from "@/components/ui";
import { castGhost, monogram } from "@/lib/ghosts";
import type { FlowJob, FlowLine, FlowLineCompany, FlowRun, FlowStationId, FlowTrain, OvCompany, RunState } from "@/lib/api/types";

echarts.use([BarChart, ScatterChart, GridComponent, TooltipComponent, CanvasRenderer]);

const tok = (name: string, or = "#39ff14") => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || or;
const reduced = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const STATION_ICON: Record<FlowStationId, string> = {
  queued: "s-wait", picked: "i-ghost", coding: "i-creation", checks: "i-job", review: "i-find", merge: "i-layers", pin: "i-pin", live: "s-ok",
};
const STATE_WORD: Record<RunState, string> = { running: "running", queued: "queued", passed: "passed", failed: "failed", skipped: "skipped", unknown: "unknown" };
const MAX_FACES = 3;
const MAX_GROUPS = 9;

/** How long since an ISO time, in the board's short words ("4m", "2h 5m"). */
function since(iso: string | null, now: number): string {
  if (!iso) return "";
  const s = Math.max(0, Math.round((now - Date.parse(iso)) / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  return h < 48 ? `${h}h ${m % 60}m` : `${Math.floor(h / 24)}d`;
}

const hrefOf = (open: string | null) => (open ? `#${open.replace(/^\//, "")}` : undefined);

/** A progress ring as an SVG arc (Argo Workflows' node icon: start at the top, clamp 5–95% so a
 *  started job always shows a sliver and an unfinished one never looks done). */
function Ring({ done, total, state, size = 22 }: { done: number; total: number; state: RunState; size?: number }) {
  const r = size / 2 - 2, c = 2 * Math.PI * r;
  const f = state === "passed" || state === "failed" || state === "skipped" ? 1 : total ? Math.max(0.05, Math.min(0.95, done / total)) : 0;
  return (
    <svg className={`fl-ring fl-${state}`} width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
      <circle className="fl-ring-bg" cx={size / 2} cy={size / 2} r={r} />
      <circle className="fl-ring-fg" cx={size / 2} cy={size / 2} r={r} strokeDasharray={c} strokeDashoffset={c * (1 - f)}
        transform={`rotate(-90 ${size / 2} ${size / 2})`} />
    </svg>
  );
}

function Face({ ghost, size, tone }: { ghost: string | null; size: number; tone: string }) {
  const known = castGhost(ghost);
  return (
    <span className={`gx-face gx-${tone}`} style={{ width: size, height: size }} aria-hidden="true">
      {known?.portrait ? <img src={`/ghosts/${known.id}-128.webp`} alt="" width={size} height={size} />
        : known ? <span className="gx-job" data-icon={known.icon}>{monogram(known)}</span> : <span className="gx-mark">◇</span>}
    </span>
  );
}

function trainHint(t: FlowTrain, now: number): string {
  const who = castGhost(t.ghost)?.callsign ?? "No ghost named";
  const parts = [t.title, `${who}: ${t.word}${t.since ? ` for ${since(t.since, now)}` : ""}`];
  if (t.attempt && t.attempt > 1) parts.push(`try ${t.attempt}`);
  if (t.checks) parts.push(`checks ${t.checks.state}: ${t.checks.jobs_done} of ${t.checks.jobs_total} jobs, ${t.checks.steps_done} of ${t.checks.steps_total} steps`
    + (t.checks.failed.length ? `; failed: ${t.checks.failed.join(", ")}` : ""));
  if (t.why) parts.push(t.why);
  parts.push(t.open ? "Click to open its page" : "");
  return parts.filter(Boolean).join(". ");
}

/** One train: the ghost's face, a ring for its checks, and its position on the line as a CSS
 *  variable, so a move to the next station is a transition of that variable alone. */
function Train({ t, x, y, k, now }: { t: FlowTrain; x: number; y: number; k: number; now: number }) {
  const tone = t.phase === "stuck" ? "red" : t.phase === "asks" ? "amber" : t.word === "Live" ? "done" : t.word === "Queued" ? "idle" : "accent";
  const body = (
    <>
      <Face ghost={t.ghost} size={34} tone={tone} />
      {t.checks && <Ring done={t.checks.jobs_done} total={t.checks.jobs_total} state={t.checks.state} size={42} />}
    </>
  );
  const style = { ["--x" as string]: x, ["--y" as string]: y, ["--k" as string]: k };
  return t.open ? (
    <a className="fl-train" style={style} href={hrefOf(t.open)} title={trainHint(t, now)} aria-label={trainHint(t, now)}>{body}</a>
  ) : (
    <span className="fl-train" style={style} title={trainHint(t, now)} role="img" aria-label={trainHint(t, now)}>{body}</span>
  );
}

function Line({ c, co, stations, now }: { c: FlowLineCompany; co: OvCompany | undefined; stations: FlowLine["stations"]; now: number }) {
  const n = stations.length;
  // the trains in one layer, keyed by their session, so a train that changes station keeps its element and glides
  // at most three faces a station, then a "+N" chip that names the rest; each stack centred on its station
  const placed = c.stations.flatMap((s) => {
    const i = stations.findIndex((x) => x.id === s.id);
    const k = Math.min(s.trains.length, MAX_FACES) + (s.count > MAX_FACES ? 1 : 0);
    return s.trains.slice(0, MAX_FACES).map((t, y) => ({ t, x: i, y, k, key: t.open ?? `${s.id}-${t.short_id}-${y}` }));
  });
  const more = c.stations.filter((s) => s.count > MAX_FACES).map((s) => {
    const i = stations.findIndex((x) => x.id === s.id), st = stations[i];
    const rest = s.trains.slice(MAX_FACES), unseen = s.count - MAX_FACES - rest.length;
    const names = rest.map((t) => `${t.title}${castGhost(t.ghost) ? ` (${castGhost(t.ghost)!.callsign})` : ""}`);
    return { id: s.id, x: i, n: s.count - MAX_FACES,
      hint: `${s.count - MAX_FACES} more at ${st.label}: ${names.join("; ")}${unseen > 0 ? `; and ${unseen} more` : ""}` };
  });
  const offLine = c.runs_running - c.runs_on_line;
  const checking = c.runs_on_line > 0;
  const total = c.stations.reduce((a, s) => a + (s.id === "live" ? 0 : s.count), 0);
  return (
    <section className="fl-line" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})`, ["--n" as string]: n }}
      aria-label={`${co?.name ?? c.company}: ${total} in motion, ${c.siding_count} stopped`}>
      <header className="fl-line-head">
        <span className="ov-co" title={`${co?.name ?? c.company}: this line is its work`}><span className="ov-co-dot" aria-hidden="true" />{co?.name ?? c.company}</span>
        <span className="fl-line-sum" title="Work on the line now (the live station counts this week's)">{total} in motion</span>
        {c.runs_running > 0 && (
          <span className={`fl-line-sum${c.runs_on_line ? " fl-live" : ""}`}
            title={`GitHub Actions in ${co?.name ?? c.company}'s repositories now: ${c.runs_on_line} runs for work on this line`
              + (offLine ? `, and ${offLine} for pull requests no ghost on this line opened (listed under Checks running now)` : "")}>
            <Icon id="i-job" size={16} /> {c.runs_on_line} of {c.runs_running} runs for this work
          </span>
        )}
      </header>
      <div className="fl-track">
        <div className={`fl-rail${checking ? " fl-checking" : ""}`} aria-hidden="true"><span className="fl-pulse" /></div>
        {c.stations.map((s) => {
          const st = stations.find((x) => x.id === s.id)!;
          const why = s.id === "checks"
            ? `. ${c.runs_on_line} Actions runs going for work on this line`
              + (offLine ? `; the company's other ${offLine} are for pull requests no ghost on this line opened, under Checks running now` : "")
            : "";
          return (
            <div key={s.id} className={`fl-stop${s.count ? " on" : ""} fl-${s.id}`} title={`${st.label}: ${s.count}. ${st.hint}${why}`}>
              <span className="fl-node"><Icon id={STATION_ICON[s.id]} size={16} /></span>
              <span className="fl-count">{s.count}</span>
              <span className="fl-label">{st.label}</span>
            </div>
          );
        })}
        <div className="fl-trains">
          {placed.map((p) => <Train key={p.key} t={p.t} x={p.x} y={p.y} k={p.k} now={now} />)}
          {more.map((m) => (
            <span key={`more-${m.id}`} className="fl-train fl-more" tabIndex={0} role="img" title={m.hint} aria-label={m.hint}
              style={{ ["--x" as string]: m.x, ["--y" as string]: MAX_FACES, ["--k" as string]: MAX_FACES + 1 }}>+{m.n}</span>
          ))}
        </div>
      </div>
      {c.siding_count > 0 && (
        <div className="fl-siding" title="Stopped: stuck after its tries, or a ghost asking you. Each one opens its page">
          <span className="fl-siding-label"><Icon id="i-alert" size={16} /> {c.siding_count} stopped</span>
          {c.siding.map((t) => (
            <a key={t.open ?? t.short_id} className={`fl-side ${t.phase}`} href={hrefOf(t.open)} title={trainHint(t, now)}>
              <Face ghost={t.ghost} size={24} tone={t.phase === "stuck" ? "red" : "amber"} />
              <span>{t.title}</span>
            </a>
          ))}
        </div>
      )}
    </section>
  );
}

/** The week per company: started (light), merged (solid, inside it) and live (a dot), one group of
 *  bars a day. ECharts animates a bar only when its number changes. */
function Week({ fl, cos }: { fl: FlowLine; cos: Map<string, OvCompany> }) {
  const el = useRef<HTMLDivElement>(null);
  const days = useMemo(() => [...new Set(fl.companies.flatMap((c) => c.days.map((d) => d.day)))].sort(), [fl]);
  useEffect(() => {
    if (!el.current) return;
    const chart = echarts.init(el.current, undefined, { renderer: "canvas" });
    const draw = () => {
      const ink3 = tok("--ink3", "#7e927e"), ink = tok("--ink", "#e8ffe0"), ring = tok("--line-soft", "#334"), s1 = tok("--s2", "#152814"), done = tok("--done", "#58ce44");
      const label = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString([], { weekday: "short" });
      const series: echarts.EChartsCoreOption[] = [];
      fl.companies.forEach((c) => {
        const color = tok(`--co-${cos.get(c.company)?.color ?? 0}`, "#3fe0c5");
        const at = (d: string) => c.days.find((x) => x.day === d);
        const name = cos.get(c.company)?.name ?? c.company;
        series.push({ type: "bar", name: `${name} started`, data: days.map((d) => at(d)?.started ?? null), barGap: "20%", barMaxWidth: 22,
          itemStyle: { color: /^#[0-9a-f]{6}$/i.test(color) ? `${color}55` : color, borderRadius: [4, 4, 0, 0] } });
        series.push({ type: "bar", name: `${name} merged`, data: days.map((d) => at(d)?.merged ?? null), barGap: "-100%", barMaxWidth: 22,
          itemStyle: { color, borderRadius: [4, 4, 0, 0] } });
      });
      fl.companies.forEach((c, i) => {
        const name = cos.get(c.company)?.name ?? c.company;
        series.push({ type: "scatter", name: `${name} live`, symbolSize: 9, symbol: "circle", z: 5,
          data: days.map((d) => { const v = c.days.find((x) => x.day === d)?.live; return v ? v : null; }),
          itemStyle: { color: done, borderColor: tok("--canvas", "#060b06"), borderWidth: 2 }, symbolOffset: [(i - (fl.companies.length - 1) / 2) * 14, 0] });
      });
      chart.setOption({
        animation: !reduced(), animationDurationUpdate: 900,
        grid: { left: 34, right: 8, top: 10, bottom: 22 },
        xAxis: { type: "category", data: days, axisTick: { show: false }, axisLine: { lineStyle: { color: ring } },
          axisLabel: { color: ink3, fontFamily: "Geist, sans-serif", fontSize: 11, formatter: label } },
        yAxis: { type: "value", min: 0, splitNumber: 3, axisLabel: { color: ink3, fontFamily: "Geist Mono, monospace", fontSize: 10 },
          splitLine: { lineStyle: { color: ring, width: 1, opacity: 0.4 } } },
        tooltip: { trigger: "axis", renderMode: "richText", backgroundColor: s1, borderColor: ring,
          textStyle: { color: ink, fontFamily: "Geist, sans-serif", fontSize: 12 },
          axisPointer: { type: "shadow", shadowStyle: { color: "rgba(255,255,255,0.04)" } },
          valueFormatter: (v: unknown) => (v === null || v === undefined ? "none" : String(v)) },
        series,
      }, true);
    };
    draw();
    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(el.current);
    const mo = new MutationObserver(draw);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-world"] });
    return () => {
      ro.disconnect();
      mo.disconnect();
      chart.dispose();
    };
  }, [fl, cos, days]);
  const said = fl.companies.map((c) => {
    const sum = (k: "started" | "merged" | "live") => c.days.reduce((a, d) => a + (d[k] ?? 0), 0);
    return `${cos.get(c.company)?.name ?? c.company}: ${sum("started")} started, ${sum("merged")} merged, ${sum("live")} live this week`;
  }).join(". ");
  return (
    <figure className="fl-card fl-week" title="The week, per company and day: work a ghost started (light bar), merged (solid bar inside it) and live now (green dot). Hover a day for its numbers">
      <figcaption className="fl-h"><Icon id="i-gauge" size={16} /> This week</figcaption>
      <div className="fl-chart" ref={el} role="img" aria-label={said || "No numbers for this week yet"} />
      <p className="fl-key" aria-hidden="true">
        <span className="fl-k fl-k-started" /> started <span className="fl-k fl-k-merged" /> merged <span className="fl-k fl-k-live" /> live
      </p>
    </figure>
  );
}

function Runners({ fl, runs }: { fl: FlowLine; runs: FlowRun[] }) {
  const going = runs.filter((r) => r.state === "running").length, waiting = runs.filter((r) => r.state === "queued").length;
  return (
    <section className="fl-card fl-runners" aria-label="Runners and work slots">
      <h3 className="fl-h" title="Each runner set the ghosts start runs on: runs going and waiting, and the set's size from the lab's files"><Icon id="i-rack" size={16} /> Runners</h3>
      {fl.runners.map((r) => {
        const max = r.max ?? Math.max(r.running ?? 0, 1);
        return (
          <div key={r.label} className="fl-runner" title={`${r.label}: ${r.running ?? "?"} running${r.max !== null ? ` of ${r.max}` : " (its size isn't known)"}, ${r.queued ?? "?"} waiting for a runner`}>
            <span className="fl-runner-name">{r.label}</span>
            <span className="fl-slots" aria-hidden="true">
              {Array.from({ length: Math.min(max, 12) }, (_, i) => <i key={i} className={i < (r.running ?? 0) ? "on" : ""} />)}
            </span>
            <span className="fl-runner-q">{r.queued ? `+${r.queued} waiting` : "none waiting"}</span>
          </div>
        );
      })}
      <p className="fl-runner-foot" title="GitHub Actions runs in the companies' repositories now, as the store last read them, and the ghosts' work slots in use">
        <span><b>{going}</b> Actions running</span> · <span><b>{waiting}</b> waiting for a runner</span>
        {fl.slots.capacity !== null && <> · <span><b>{fl.slots.in_use ?? 0}</b> of {fl.slots.capacity} ghost slots</span></>}
      </p>
    </section>
  );
}

function JobChip({ j, now }: { j: FlowJob; now: number }) {
  const steps = j.steps_total ? `${j.steps_done ?? 0} of ${j.steps_total} steps` : "no steps yet";
  return (
    <span className={`fl-job fl-${j.state}`} title={`${j.name}: ${STATE_WORD[j.state]}, ${steps}${j.started_at ? `, ${since(j.started_at, j.completed_at ? Date.parse(j.completed_at) : now)}` : ""}`}>
      <Ring done={j.steps_done ?? 0} total={j.steps_total ?? 0} state={j.state} size={16} />
      <span className="fl-job-name">{j.name}</span>
    </span>
  );
}

/** Every Actions run going on now, one row per pull request (or branch): whose it is, then each
 *  run's jobs with their rings. A row opens its session's page; a run opens on GitHub. */
function Checks({ runs, cos, now }: { runs: FlowRun[]; cos: Map<string, OvCompany>; now: number }) {
  const groups = useMemo(() => {
    const by = new Map<string, FlowRun[]>();
    for (const r of runs.filter((x) => x.state === "running" || x.state === "queued" || x.state === "failed")) {
      const k = `${r.repo}#${r.pr ?? r.branch ?? r.name}`;
      by.set(k, [...(by.get(k) ?? []), r]);
    }
    return [...by.values()].sort((a, b) => Number(b.some((r) => r.state === "running")) - Number(a.some((r) => r.state === "running"))
      || Number(!!b[0].open) - Number(!!a[0].open));
  }, [runs]);
  const shown = groups.slice(0, MAX_GROUPS);
  return (
    <section className="fl-card fl-checks" aria-label="Checks running now">
      <h3 className="fl-h" title="GitHub Actions in the companies' repositories now, read by the lab's broker and kept by the session store; nothing here polls GitHub">
        <Icon id="i-job" size={16} /> Checks running now <span className="fl-n">{groups.length}</span>
      </h3>
      {!groups.length && <p className="muted small">Nothing is running in GitHub Actions now.</p>}
      <ul className="fl-runs">
        {shown.map((g) => {
          const r0 = g[0], co = cos.get(r0.company);
          const title = r0.title ?? r0.display_title ?? r0.branch ?? r0.name;
          const repo = r0.repo.split("/")[1];
          const where = r0.pr ? `${repo} #${r0.pr}` : `${repo} · ${r0.branch ?? "branch"}`;
          const started = g.map((r) => r.started_at).filter(Boolean).sort()[0] ?? null;
          const ghost = castGhost(r0.ghost);
          return (
            <li key={`${r0.repo}#${r0.pr ?? r0.branch}`} className="fl-run" style={{ ["--co" as string]: `var(--co-${co?.color ?? 0})` }}>
              {r0.ghost ? <Face ghost={r0.ghost} size={28} tone="accent" /> : <span className="fl-repo" title={`${r0.repo}: not a ghost's work`}><Icon id="i-module" size={16} /></span>}
              <div className="fl-run-text">
                {r0.open ? <a className="fl-run-title" href={hrefOf(r0.open)} title={`${title}: open its page`}>{title}</a>
                  : <span className="fl-run-title" title={title}>{title}</span>}
                <span className="fl-run-sub">
                  <span className="ov-co-dot" aria-hidden="true" /> {ghost ? `${ghost.callsign} · ` : ""}
                  {r0.pr_url ? <a href={r0.pr_url} target="_blank" rel="noreferrer" title={`The pull request on GitHub: ${r0.repo}#${r0.pr}`}>{where}</a> : where}
                  {started ? ` · ${since(started, now)}` : ""}
                </span>
                <span className="fl-run-jobs">
                  {g.map((r) => (
                    <span key={`${r.name}-${r.url}`} className={`fl-wf fl-${r.state}`}>
                      {r.url ? <a href={r.url} target="_blank" rel="noreferrer" className="fl-wf-name" title={`${r.name}: ${STATE_WORD[r.state]}${r.attempt && r.attempt > 1 ? `, try ${r.attempt}` : ""}. Open the run on GitHub`}>{r.name}</a>
                        : <span className="fl-wf-name">{r.name}</span>}
                      {r.jobs.length ? r.jobs.slice(0, 8).map((j, i) => <JobChip key={`${j.name}-${i}`} j={j} now={now} />)
                        : <span className="fl-job fl-queued" title={`${r.name}: waiting for a runner; its jobs aren't made yet`}><Ring done={0} total={0} state="queued" size={16} /><span className="fl-job-name">waiting</span></span>}
                      {r.jobs.length > 8 && <span className="fl-more">+{r.jobs.length - 8}</span>}
                    </span>
                  ))}
                </span>
              </div>
            </li>
          );
        })}
      </ul>
      {groups.length > shown.length && <p className="muted small">And {groups.length - shown.length} more pull requests or branches with checks going.</p>}
    </section>
  );
}

function duration(s: number | null) {
  if (s === null) return "—";
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  return `${Math.floor(s / 3600)} h ${String(Math.floor(s / 60) % 60).padStart(2, "0")}`;
}

function GitHub({ url, label }: { url: string | null; label: string }) {
  const hint = `Open ${label} on GitHub`;
  return url ? <a className="ml-link" href={url} target="_blank" rel="noopener noreferrer" title={hint} aria-label={hint}><Icon id="i-open" size={16} /></a> : null;
}

const verdicts = { green: "Green", red: "Red", held: "Held", pending: "Pending", nochecks: "No checks" };

function MergeCar({ item, now }: { item: MergeEntry | MergeEvent; now: number }) {
  const entry = "doing" in item ? item : null;
  const event = "what" in item ? item : null;
  const test = entry?.doing === "testing" ? entry : null;
  const out = event && event.what !== "merged";
  const done = test?.runs.filter((r) => r.status === "completed").length ?? 0;
  const failed = out || test?.verdict === "red" || test?.verdict === "held";
  const state = failed ? "failed" : test?.verdict === "green" || event ? "passed" : test?.verdict === "nochecks" ? "skipped"
    : test?.runs.some((r) => r.running) ? "running" : "queued";
  const elapsed = event ? (event.at ? `${since(event.at, now)} ago` : "") : duration(test ? test.testing_s : entry?.waited_s ?? null);
  const who = castGhost(item.ghost);
  const hint = [item.title, event?.why, test?.failing.join(", "), entry?.doing === "deferred" && "Conflicts with work ahead of it",
    item.open && "Open this session"].filter(Boolean).join(". ");
  const Body = item.open ? "a" : "span";
  return <div className={`ml-car ml-${state}`}>
    <Body className="ml-body" href={hrefOf(item.open)} title={hint}>
      {entry && <span className="ml-num">{entry.position}</span>}
      {test && <span className="ml-verdict" title={`${done} of ${test.runs.length} runs finished`}>
        <svg className="fl-ring" width="30" height="30" aria-hidden="true">
          <circle className="fl-ring-bg" cx="15" cy="15" r="13" />
          <circle className="fl-ring-fg" cx="15" cy="15" r="13" pathLength="1" strokeDasharray="1"
            strokeDashoffset={test.runs.length ? 1 - done / test.runs.length : 1} transform="rotate(-90 15 15)" />
        </svg><i className="ml-mark" aria-hidden="true" />
      </span>}
      {who && <Face ghost={item.ghost} size={28} tone="quiet" />}
      <span className="ml-copy"><strong>{item.title}</strong>
        <span className="ml-meta"><span>{who?.callsign ?? (entry ? "A person" : "")}</span>
          {entry?.front && <span className="ml-passed">Front</span>}
          {entry?.doing === "deferred" && <span className="ml-late">Deferred</span>}
          {test && <span className={`ml-${state}`}>{test.verdict ? verdicts[test.verdict] : "Unknown"} · {done}/{test.runs.length}</span>}
          {event?.shadow && <span>Watching only</span>}
          {out && <span className="ml-failed"><i className="ml-mark" aria-hidden="true" /> {event.why || "No reason given"}</span>}
          <span className="ml-num">{elapsed}</span>
        </span>
      </span>
    </Body>
    <GitHub url={item.pr_url} label={`the pull request for ${item.title}`} />
  </div>;
}

function MergeRunRow({ run }: { run: MergeRun }) {
  const state = run.running ? "running" : !run.conclusion ? "queued" : run.conclusion === "success" ? "passed"
    : ["neutral", "skipped", "cancelled"].includes(run.conclusion) ? "skipped" : "failed";
  return <div className="ml-run">
    <strong>{run.name}</strong><span className={`ml-${state}`}><i className="ml-mark" aria-hidden="true" /> {(run.conclusion || run.status || "unknown").replaceAll("_", " ")}</span>
    <span>Runner wait <span className="ml-num">{duration(run.waited_s)}</span></span>
    <span>Run time <span className="ml-num">{duration(run.ran_s)}</span></span>
    <GitHub url={run.url} label={run.name} />
  </div>;
}

function MergeTrack({ repo, now, company }: { repo: MergeRepo; now: number; company: string }) {
  const [expanded, setExpanded] = useState(false);
  const testing = repo.entries.filter((e) => e.doing === "testing");
  const waiting = repo.entries.filter((e) => e.doing !== "testing");
  const landed = repo.events.filter((e) => e.what === "merged");
  const out = repo.events.filter((e) => e.what !== "merged");
  const free = Math.min(32, Math.max(0, (repo.build ?? 0) - testing.length));
  const quiet = !expanded && !repo.entries.length;
  const snapshot = repo.as_of ? Date.parse(repo.as_of) : now;
  const car = (item: MergeEntry | MergeEvent) => <MergeCar key={`${item.number}:${"at" in item ? item.at : "entry"}`} item={item} now={snapshot} />;
  return <div className={`ml-track${quiet ? " ml-quiet" : ""}${testing.length && !repo.stale ? " ml-live" : ""}`}>
    <button type="button" className="ml-toggle" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
      title={`${expanded ? "Hide" : "Show"} runs and recent queue events for ${repo.repo}`}>
      <Icon id="i-chev" size={16} /><strong>{repo.name}</strong><span>{repo.branch}</span><span className="ml-company">{company}</span>
      {!repo.entries.length && <span>Nothing in line</span>}{repo.shadow && <span>Watching only</span>}
      {repo.stale && <span className="ml-late">Stale</span>}{repo.age_s !== null && <span className="ml-num">{duration(repo.age_s)} ago</span>}
    </button>
    {!quiet && <>
      <div className="ml-bays">
        <div><div className="ml-head"><Icon id="s-wait" size={16} />Waiting <span className="ml-num">{waiting.length}</span></div>
          {waiting.length ? waiting.map(car) : "No one waiting"}</div>
        <div><div className="ml-head"><Icon id="i-job" size={16} />Testing <span className="ml-num">{testing.length}{repo.build !== null && ` / ${repo.build}`}</span></div>
          {testing.map(car)}
          {free > 0 && <div className="ml-free">{Array.from({ length: free }, (_, i) => <span key={i} title="An open test slot">— Free</span>)}</div>}
        </div>
        <div><div className="ml-head"><Icon id="s-ok" size={16} />Landed</div>
          {landed.length ? landed.slice(0, expanded ? undefined : 3).map(car) : "No recent merges"}</div>
      </div>
      {out.length > 0 && <><div className="ml-head"><Icon id="s-warn" size={16} />Taken out</div>{out.slice(0, expanded ? undefined : 2).map(car)}</>}
      {expanded && testing.map((e) => <div key={e.number} className="ml-runs">
        <div className="ml-head">{e.title}<GitHub url={e.checks_url} label={`checks for ${e.title}`} /></div>
        {e.runs.length ? e.runs.map((run, i) => <MergeRunRow key={i} run={run} />) : "No runs reported"}
      </div>)}
    </>}
  </div>;
}

export function Flow({ fl, repos, cos, only, now }: { fl: FlowLine | null; repos: MergeRepo[]; cos: Map<string, OvCompany>; only: Set<string>; now: number }) {
  if (!fl) return <p className="muted">This lab&apos;s follower doesn&apos;t send the line yet: update bromigos-lab on the server.</p>;
  const keep = <T extends { company: string }>(rows: T[]) => (only.size ? rows.filter((r) => only.has(r.company)) : rows);
  const view = { ...fl, companies: keep(fl.companies) };
  const runs = keep(fl.runs);
  const tracks = keep(repos);
  const stale = fl.checks_as_of.filter((a) => a.stale);
  return (
    <div className="fl">
      {tracks.length > 0 && <section className="fl-card ml" aria-label="The merge line">
        <h2 className="fl-h"><Icon id="i-layers" size={16} />The merge line</h2>
        {tracks.map((r) => <MergeTrack key={`${r.company}:${r.repo}`} repo={r} company={cos.get(r.company)?.name ?? ""} now={now} />)}
      </section>}
      <div className="fl-top">
        <Week fl={view} cos={cos} />
        <Runners fl={fl} runs={runs} />
      </div>
      {fl.flow_state !== "ok" && <p className="small muted" role="status">The store doesn&apos;t say yet where merged work stands between merged and live, so Pin and Live may be empty.</p>}
      {fl.checks_state === "absent" && <p className="small muted" role="status">This session store doesn&apos;t keep live checks yet, so the Checks station shows the ghosts&apos; phase only.</p>}
      {stale.map((a) => <p key={a.company} className="small warn" role="status">{cos.get(a.company)?.name ?? a.company}: the checks were last read {a.as_of ? since(a.as_of, now) : "a while"} ago.</p>)}
      <div className="fl-lines">
        {view.companies.map((c) => <Line key={c.company} c={c} co={cos.get(c.company)} stations={fl.stations} now={now} />)}
      </div>
      <Checks runs={runs} cos={cos} now={now} />
    </div>
  );
}
