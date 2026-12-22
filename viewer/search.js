"use strict";

// Ranges use JS string offsets, so the display can slice the *original* text.
// Only build the offset map for passages that actually match.
const archiveSearch = (() => {
  const compact = text => text.replace(/\s+/gu, "");

  function ranges(text, query, exact) {
    const source = exact ? text : compact(text);
    const needle = exact ? query : compact(query);
    const ranges = [];
    if (!needle || !source.includes(needle)) return ranges;
    const offsets = [];
    if (!exact) {
      for (let i = 0; i < text.length; ++i) if (!/\s/u.test(text[i])) offsets.push(i);
    }
    let from = 0;
    for (;;) {
      const index = source.indexOf(needle, from);
      if (index < 0) break;
      from = index + needle.length;
      ranges.push(exact ? [index, from] : [offsets[index], offsets[from - 1] + 1]);
    }
    return ranges;
  }

  function search(pages, filters, query, exact) {
    const results = [];
    for (const page of pages) {
      if (!Object.entries(filters).every(([k, value]) => !value || String(page[k]) === value)) continue;
      const hits = new Map();
      if (query.trim()) {
        for (const region of page.regions) {
          const spans = ranges(region.text, query, exact);
          if (spans.length) hits.set(region, spans);
        }
        if (!hits.size) continue;
      }
      results.push({page, hits});
    }
    return results;
  }

  function annotations(text) {
    return Array.from(text.matchAll(/⟦[^⟧]*⟧/gu), match => [match.index, match.index + match[0].length]);
  }

  // Split at both sets of edges so overlapping doubt and search marks preserve every character.
  function segments(text, matches, doubts) {
    const cuts = [...new Set([0, text.length, ...matches.flat(), ...doubts.flat()])].sort((a, b) => a - b);
    let m = 0, d = 0;
    return cuts.slice(1).map((end, index) => {
      const start = cuts[index];
      while (matches[m] && matches[m][1] <= start) ++m;
      while (doubts[d] && doubts[d][1] <= start) ++d;
      return {value: text.slice(start, end), match: matches[m]?.[0] <= start, doubt: doubts[d]?.[0] <= start};
    });
  }
  return {ranges, search, annotations, segments};
})();
if (typeof module !== "undefined") module.exports = archiveSearch;
