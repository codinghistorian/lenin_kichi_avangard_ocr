"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const {ranges, search, annotations, segments} = require("./search.js");

test("ignore whitespace across lines without losing source positions", () => {
  const text = "  𠮷 대\n한\t民\u3000國\n 대한民國";
  const spans = ranges(text, "대 한 民國", false);
  assert.deepEqual(spans.map(span => text.slice(...span)), ["대\n한\t民\u3000國", "대한民國"]);
  assert.deepEqual(ranges(text, "대한民國", true), [spans[1]]);
  assert.deepEqual(ranges(text, " ", false), []);
  assert.deepEqual(ranges("A.*a", ".*a", true), [[1,4]]);
  assert.deepEqual(ranges("A.*a", ".*A", false), []);
});

test("overlapping annotations and hits round-trip the complete transcript", () => {
  const text = "⟦?⟧ 한⟦글?⟧\n⟦…⟧ <b>文</b>";
  const parts = segments(text, ranges(text, "한⟦글", true), annotations(text));
  assert.equal(parts.map(x => x.value).join(""), text);
  assert.equal(parts.filter(x => x.match).map(x => x.value).join(""), "한⟦글");
  assert.equal(parts.filter(x => x.doubt).map(x => x.value).join(""), "⟦?⟧⟦글?⟧⟦…⟧");
});

test("combine all filters, list pending pages, keep matches within passages", () => {
  const first = {paper:"seonbong", year:"1932", date:"1932-02-08", page:2, regions:[{text:"가 나"}, {text:"다"}]};
  const other = {...first, page:1, regions:[]};
  const pages = [first, other];
  const filters = {paper:"seonbong", year:"1932", date:"1932-02-08", page:"2"};
  assert.deepEqual(search(pages, {}, "", false).map(x=>x.page), pages);
  assert.deepEqual(search(pages, filters, "가나", false)[0].hits.get(first.regions[0]), [[0, 3]]);
  assert.equal(search(pages, {}, "나다", false).length, 0);
  for (const key of Object.keys(filters)) assert.equal(search(pages, {...filters, [key]:"other"}, "", false).length, 0);
});
