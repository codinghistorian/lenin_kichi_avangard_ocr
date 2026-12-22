# Six-page OCR pilot

All six selected scans have a reconciled transcription and a coverage check. The other 323 scans are inventoried and await the pilot decision. [Open the reader](../viewer/index.html) or [see a search example](viewer-preview.png).

| Newspaper | Scans read | Text regions | Printed lines | Tentative readings | Unreadable characters | Unreadable spans |
|---|---:|---:|---:|---:|---:|---:|
| [Seonbong](../ocr/seonbong/seonbong.txt) | 3 | 87 | 1,018 | 64 | 4 | 7 |
| [Lenin Kichi](../ocr/lenin_kichi/lenin_kichi.txt) | 3 | 56 | 938 | 13 | 0 | 0 |
| **Total** | **6** | **143** | **1,956** | **77** | **4** | **7** |

The reader uses the original spelling and line breaks. Select **Fit passage** after choosing a passage to compare it with the print. The uncertainty counter steps through each mark. The [review list](uncertainty.md) gives the region and line of all 88 marks.

## Examples to review

- [Seonbong, January 10, 1932](../viewer/index.html#seonbong-1932-01-10-1/r03) has a tear down the left edge. Five line beginnings have unknown lengths. The transcription keeps surviving characters and marks the gaps.
- [Seonbong, February 8](../viewer/index.html#seonbong-1932-02-08-2/r01) appears to show a printed 3. Its source name ends in -2. The page filter follows the filename. In region r06, searching for 불만한심각화 with spacing ignored finds 불만한심 and 각화 on successive lines.
- [Seonbong, April 18](../viewer/index.html#seonbong-1932-04-18-4/r26) has losses at the right edge. The page also includes a poem, a Russian imprint and two article continuations separated by a horizontal rule. The lower continuation follows r17 as r17b.
- [Lenin Kichi, January 3, 1952](../viewer/index.html#lenin_kichi-1952-01-03-1/r19) includes a photograph and an eight-line caption. The image is classified separately from the caption.
- [Lenin Kichi, March 5, 1952](../viewer/index.html#lenin_kichi-1952-03-05-3/r03) prints the continuation marker in the title. Historical forms such as 하엿다 are retained where visible.
- [Lenin Kichi, March 6, 1953](../viewer/index.html#lenin_kichi-1953-03-06-5/r07) contains a large headline, portrait and separately signed bulletins. The source filename ends in -05. Other pages for the same date are absent from this repository.

## What the checks establish

Codex vision produced two readings per text region in separate sessions. Neither reader consulted the other pass before finishing its own. Each disagreement was checked against the print. Both readings and the editorial decisions are in [reviews](../reviews/). Processing scripts handled image preparation, comparisons, coordinates, exports and search. They performed no character recognition.

Of 143 paired passages, 114 differed in at least one character or space. After spacing and punctuation-width adjustments for comparison, the initial texts differed by 844 edits over 24,342 comparison positions, or 3.47%. That is a **disagreement measure**. A shared misreading can survive both passes. There is no human-verified reference sample for an accuracy estimate. See the [per-page comparison](comparison.md) and [coverage table](progress.md).

All six PNG handoffs were reproduced with matching hashes. Inspecting the areas outside the region boxes revealed borders, page wear and column rules with no additional readable passages. Browser checks covered the six images, selection in both directions for all 143 passages, all 88 uncertainty markers, mixed-script search, filters and zoom. Desktop and phone-sized layouts were checked through a local loopback preview. The browser test tool blocks direct file navigation, so the double-click launch path was not exercised there. The [image review record](image-review.md) documents the source and limits of the offline checks.

## Effort and next batch

The interval from the first saved layout to the final coverage check was 18 minutes 33 seconds on December 22, 2026, with four concurrent Codex sessions. This included interleaved tool development and comparison work. Inspection setup and final browser tests were outside that interval. The sample yielded 286 individual region readings plus 143 reconciliations.

At the same throughput, the remaining 323 scans would take roughly **17 hours of active work with similar concurrency**. This is a simple extrapolation from six selected images. It excludes queue delays, user review, unusual image formats and time spent resolving new layout problems. No unattended run has been scheduled.

After review, continue by issue date, skipping the six completed pages. Start with Seonbong, January 10, pages 2–4, and Lenin Kichi, January 1, 1952, pages 1, 3 and 4. Keep a separate record of missing filename numbers. The [workflow](../README.md) describes how to resume, verify and regenerate the files.
