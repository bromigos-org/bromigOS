# Decision records

One decision per file, in the decider's words, so that a ghost, the reviewer and a person read the same judgement before changing the area it covers. The code says what bromigOS does; a record says what someone decided it should do.

- The file is `<id>-<slug>.md`, its first line `# <id> — <the decision>`; the id is the UTC time it was written, `YYYYMMDD-HHMMSS`.
- A `Status:` line says who decided and when: `accepted (<role>, YYYY-MM-DD)`, or `superseded by <id> (<role>, YYYY-MM-DD)`. A role, never a private name.
- A changed decision gets a new record with `Supersedes: <old id>`; the old one changes only its status line.

The ghosts that work here read these before they change the area a record covers, and the reviewer is shown the ones in force.
