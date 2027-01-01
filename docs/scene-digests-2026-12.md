# Why the scene digests counted 0 of 3 on 29 December 2026

Goal O7 tracks whether bromigOS receives all three desktop research digests each week.
All three jobs wrote reports within the seven days before the check showed zero.
The evidence points to missing input to the count. The schedule needs no change for
this incident.

## Where the reports are kept

Open the company's Dossiers and search for each report by title. The version history
marks these entries as written by the corresponding run. The times below are report
publication times in UTC. The last column is current as of 31 December 2026.

| Job | Dossier | Latest before the 29 Dec 15:00 check | Latest report |
|---|---|---|---|
| `os-scout` | OS scout | 29 Dec 14:54, v19 | 31 Dec 15:01, v21 |
| `rice-watch` | Rice watch | 29 Dec 14:39, v18 | 31 Dec 14:47, v20 |
| `tool-coverage` | Tool coverage | 28 Dec 18:46, v6 | 30 Dec 16:44, v7 |

Tool coverage v6 reports that it could not read its baseline. The report confirms
that the job produced output that week, with part of the comparison missing.

## Why the check showed zero

**Goal keeper v18** (29 Dec, 15:00 UTC) reports O7 at 0 of 3 and says its
snapshot held no digest records for the three jobs. **Model comparison v18**
(29 Dec, 16:13 UTC), under the tool coverage trial, reports that the digest list
was absent after the snapshot could not read its source. The input to the count
is where the fix belongs. A failed read should surface as unavailable data
instead of a measured zero.

**Goal keeper v20** (31 Dec, 14:49 UTC) reports O7 at 3 of 3.
Unverified: what restored the count, the individual digest filings, and the
exact run start and end times. The Dossier histories show publication of the
reports. The original filings and run ledger were unavailable for this review.

90% sure of the diagnosis; what would raise it: compare the inputs to the
29 December O7 check with the three jobs' original digest filing records.
