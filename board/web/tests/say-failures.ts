// Prints each failure when it happens. The list reporter keeps them for the end, and a run that is stopped never gets there.
import type { Reporter, TestCase, TestResult } from "@playwright/test/reporter";

export default class SayFailures implements Reporter {
  onTestEnd(test: TestCase, result: TestResult) {
    if (result.status === test.expectedStatus || result.status === "skipped") return;
    const [, project, file, ...names] = test.titlePath();
    console.log(`FAILED now: [${project}] ${file} ${names.join(" › ")} (${Math.round(result.duration / 1000)} s)`);
    for (const e of result.errors) console.log((e.message ?? e.value ?? "no message").split("\n").slice(0, 12).join("\n") + (e.location ? `\n  at ${e.location.file.split("/").pop()}:${e.location.line}` : ""));
  }

  printsToStdio() { return false; }
}
