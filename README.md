# Seonbong and Lenin Kichi

Open [the local reader](viewer/index.html) in a desktop or mobile browser with the repository folders together. The reader uses local files and works offline. The first release covers six pilot scans. [Pilot findings](reports/pilot.md) explain the sample, timing and limits.

## Reading and checking the text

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

Coordinates use integer pixels from the top left of the released image as `[x, y, width, height]`. Each page JSON links to its source and image. Regions follow reading order, including headlines, notices and captions. Mark offsets count Unicode code points from zero within the passage. Region texts are separated by a blank line in page text. Issue and newspaper text use form feeds between pages. They cover only the reviewed sample. No absent pages have been inferred.

## Continue a reviewed batch

The pilot is awaiting review. The remaining scans have only been inventoried. Use the following workflow after the pilot decision. The local tools require Python 3, Pillow for image handling and Node for search tests. Image release is specific to this Mac. The reader itself requires no installation.

1. Work in date and issue order. Use `python3 -IB tools/prepare.py inspect` or `release` for the pilot. After approval, name the tracked files explicitly with `python3 -IB tools/prepare.py release --approved-batch <paths...>`. Never pass originals to the reader or OCR sessions. Stop on failed checks and retain the failure record. Multiple TIFF frames and unfamiliar image profiles require a separate format review.
2. Inspect the approved overview with `python3 -IB tools/crop.py <id> --max 1500`. In `reviews/<id>/layout.json`, list reading-order regions with a unique id, bbox, kind and direction. Use `nontext` for photos without text. Supported directions are `horizontal-tb`, `vertical-rl` and `vertical-lr`.
3. Assign two independent Codex vision sessions to each region. Neither reads the other transcript before completing its pass. Use `python3 -IB tools/crop.py <id> --region r01 --pad 16 --output .work/<unique-name>.png`. Split dense areas with `x y width height` in place of the region option. The optional contrast and scale settings affect inspection crops only. Include overlapping margins for checking boundaries and transcribe each printed line once.
4. Save each reading separately as `a/r01.txt` and `b/r01.txt`. Run `python3 -IB tools/compare.py <id>` to compare them. Recheck differences against the pixels. Save `final/r01.txt` and a specific `notes/r01.txt` for any departure from either pass. Record damage or printed numbering issues in `observations.json` using the February page as an example.
5. Run `python3 -IB tools/corpus.py build` for progress and exports. Check the full scan again for missing text, duplicate boundaries and reading order. Run `python3 -IB tools/corpus.py verify <id> --note 'coverage findings'` only after that check, then rebuild. A changed layout, reading, note or observation invalidates the previous coverage check. Edit the review inputs, as the builder protects manually changed text exports.
6. Refresh the comparison with `python3 -IB tools/metrics.py`. Run `python3 -B -m unittest discover -s tests -v` and `node --test viewer/search.test.js`. Check search, image links and the review list against the new pages. Resume from the missing per-region files if interrupted.
