# Seonbong and Lenin Kichi

Open [the local reader](viewer/index.html) in a desktop or mobile browser with the repository folders together. The reader works offline. All 68 Seonbong and 261 Lenin Kichi scans are available. The [progress report](reports/progress.md) tracks how many have completed two readings, reconciliation and a coverage check. [Pilot findings](reports/pilot.md) describe the first six scans.

## Reading and checking the text

- Clear **Reviewed pages only** to browse the full collection. A page without a transcript can still be inspected at full resolution. Search covers transcribed text.
- Search in any printed script. Try `곡물매수`, `ЛЕНИН` or `熔鐵爐`. **Ignore spacing** joins printed lines within one passage for matching. **Exact** preserves spaces. Both modes distinguish case.
- Select a result or a printed region to move between the scan and its transcript. **Fit passage** enlarges the column. When zoomed in, the viewer estimates where to scroll from the line number. Only the passage rectangle has verified coordinates.
- Select the uncertainty count to cycle through doubtful readings. The [review list](reports/uncertainty.md) links to individual marks. A link ending in `#seonbong-1932-02-08-2/r09/1` selects the first mark in passage r09. Open the HTML locally to follow such links.
- The page number in the filters comes from the filename. The February 8, 1932 scan has a different apparent printed folio. Its transcript and viewer retain that distinction.
- The text preserves printed scripts, line divisions, unusual spellings and visible punctuation. Word gaps are transcribed by eye. Typesetting details such as margin indents, alignment and exact glyph widths are represented by the facsimile. Markers `⟦글?⟧`, `⟦?⟧` and `⟦…⟧` mean a tentative reading, one unreadable character and an unreadable span respectively.

## Files

| Location | Contents |
|---|---|
| [Inventory](reports/inventory.json) and [progress](reports/progress.md) | The 329 tracked scans and filename gaps, review counts and generated file hashes |
| [Image review](reports/image-review.md) and [release records](reports/releases/) | Source identity, offline checks, dimensions, and SHA-256 digests |
| [Reviewed scans](reviewed/) | Metadata-free, pixel-matched PNGs for OCR and the viewer |
| [Reviews](reviews/) | Ordered layout, both original readings, reconciliation, observations and coverage evidence per page |
| [Seonbong](ocr/seonbong/) and [Lenin Kichi](ocr/lenin_kichi/) | Page JSON and UTF-8 text, plus issue and newspaper text for reviewed pages only |

Coordinates use integer pixels from the top left of the released image as `[x, y, width, height]`. Each page JSON links to its source and image. Regions follow reading order, including headlines, notices and captions. Mark offsets count Unicode code points from zero within the passage. Region texts are separated by a blank line in page text. Issue and newspaper text use form feeds between pages. They cover only pages with current coverage checks. No absent pages have been inferred.

## Continue a reviewed batch

The pilot has been approved for the full run. The local tools require Python 3, Pillow for image handling and Node for search tests. Image release is specific to this Mac. The reader itself requires no installation.

1. Run `python3 -IB tools/batch.py`. It checks release hashes and live review records, resuming incomplete work first and then alternating papers in date order. Use the existing reviewed images. Never pass originals to the reader or OCR sessions. To reproduce the image review on this Mac, name the tracked files explicitly with `python3 -IB tools/prepare.py release --approved-batch <paths...>`. Stop a failed release and retain the failure record.
2. Inspect the approved overview with `python3 -IB tools/crop.py <id> --max 1500`. In `reviews/<id>/layout.json`, list reading-order regions with a unique id, bbox, kind and direction. Use `nontext` for photos without text. Supported directions are `horizontal-tb`, `vertical-rl` and `vertical-lr`.
3. Assign two independent Codex vision sessions to each region. Neither reads the other transcript before completing its pass. Use `python3 -IB tools/crop.py <id> --region r01 --pad 16 --output .work/<unique-name>.png`. Split dense areas with `x y width height` in place of the region option. The optional contrast and scale settings affect inspection crops only. Include overlapping margins for checking boundaries and transcribe each printed line once.
4. Save each reading separately as `a/r01.txt` and `b/r01.txt`. Run `python3 -IB tools/compare.py <id>` to compare them. Recheck differences against the pixels. Save `final/r01.txt` and a specific `notes/r01.txt` for any departure from either pass. Record damage or printed numbering issues in `observations.json` using the February page as an example.
5. Check the full scan again for missing text, duplicate boundaries and reading order. Inspect the margins and gutters with `python3 -IB tools/crop.py <id> --uncovered --max 1700`. Check for shared errors in historical forms such as 하엿다 and 긔자. Run `python3 -IB tools/corpus.py verify <id> --note 'coverage findings'` only after that check. A changed layout, reading, note or observation invalidates the previous coverage check. Edit the review inputs, as the builder protects manually changed text exports.
6. Run `python3 -IB tools/corpus.py build` and `python3 -IB tools/metrics.py`. Run `python3 -B -m unittest discover -s tests -v` and `node --test viewer/*.test.js`. Check the progress table, search, image links and review list against the new pages. Resume from the missing per-region files if interrupted.
7. Commit the completed review directories, affected OCR exports, viewer/data.js and updated reports for this batch. Check the staged files before committing. Push to the existing main branch and verify that the push succeeded before the next batch. A large HTTP push on this Mac succeeded with `git -c http.version=HTTP/1.1 -c http.postBuffer=209715200 -c http.followRedirects=false push origin HEAD:refs/heads/main`. Avoid force pushes.

Use `python3 -IB tools/batch.py --complete` for the final audit. It exits unsuccessfully if a source lacks a reviewed facsimile or a released page lacks a current coverage check. After the last build and tests, verify the pushed commit. Filename gaps stay documented separately.

## Continuous local review on this Mac

The local worker needs the installed, signed-in Codex CLI, both test runtimes and this checkout on main with access to the existing GitHub remote. Its vision sessions consume Codex usage. It runs until the full audit succeeds or an issue needs attention. It only processes the supplied, reviewed images. Keep the Mac awake and the user signed in.

- Run `python3 -IB tools/run_ocr.py --push` to resume. Add `--limit 1` for one new page. The worker locks its job directory and checks for unrelated changes.
- A layout session assigns regions. Two new sessions independently read the same scan in separate working directories. Only the reconciliation session receives both readings. It checks discrepant text, the scan and the uncovered margins. The worker checks the returned files, draft identities and coverage evidence before publishing. A successful program check cannot establish the accuracy of an individual glyph.
- A single commit includes one verified scan and its exports, reports and index. The worker runs Python and Node checks before committing. The next publication waits until the preceding push is confirmed. A local record tracks an interrupted commit or push.
- Check [progress](reports/progress.md), [uncertainties](reports/uncertainty.md) and the latest Git commit. The background run logs to `.work/continuous/run.log`. Active page files and stage logs live under `.work/continuous/pages/`. Private working copies are removed after a confirmed push. Retries preserve their earlier drafts outside Git.
- To request a stop after the current page, create `.work/continuous/stop`. Remove that file before resuming. A logged-out session, exhausted usage, network failure or conflicting changes can delay progress. Check the log before restarting. Keep the review files and `.work/continuous/current.json` in place if publication was interrupted.
