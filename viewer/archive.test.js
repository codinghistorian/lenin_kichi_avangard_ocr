"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const {ranges, annotations, segments, search} = require("./search.js");
const read = name => fs.readFileSync(path.join(__dirname, "..", name), "utf8");
const inventory = JSON.parse(read("reports/inventory.json"));
const data = JSON.parse(read("viewer/data.js").replace(/^window\.ARCHIVE = /, "").replace(/;\s*$/, ""));

test("viewer contains all supplied scans and only the corresponding released images", () => {
  assert.equal(data.totalFiles, 329);
  assert.deepEqual(data.pages.map(p => p.source).sort(), inventory.files.map(p => p.source).sort());
  const frames = new Map(inventory.frames.map(p => [p.id, p]));
  for (const page of data.pages) {
    const frame = frames.get(page.id);
    assert.equal(frame.source, page.source);
    assert.equal(frame.status, page.status);
    assert.equal(frame.stale, false);
    assert.equal(page.image, "../reviewed/" + page.id + ".png");
    assert.ok(fs.existsSync(path.resolve(__dirname, page.image)), page.id);
    assert.equal(page.image_sha256, frame.image_sha256);
    if (page.status === "reviewed") {
      assert.ok(page.counts.text, page.id);
      for (const k of ["a","b","final","paired"]) assert.equal(page.counts[k], page.counts.text, page.id);
    }
  }
});

test("all generated transcripts match the ledger and reviewed text matches the viewer", () => {
  for (const [file, digest] of Object.entries(inventory.generated)) {
    assert.equal(crypto.createHash("sha256").update(read(file)).digest("hex"), digest, file);
  }
  for (const p of data.pages.filter(page => page.status === "reviewed")) {
    const name = "ocr/" + p.paper + "/" + p.date.slice(0,4) + "/" + p.id;
    assert.equal(read(name + ".txt"), p.regions.map(r => r.text).join("\n\n") + "\n");
    assert.deepEqual(JSON.parse(read(name + ".json")).regions, p.regions);
  }
});

test("each passage can be found, reconstructed and reached from all its review links", () => {
  const notes = read("reports/uncertainty.md");
  const links = new Set(Array.from(notes.matchAll(/\(\.\.\/viewer\/index\.html#([\w/-]+)\)/g), m => m[1]));
  for (const p of data.pages) {
    for (const r of p.regions) {
      const key = p.id + "/" + r.id;
      const needle = Array.from(r.text.replace(/\s+/gu, "")).slice(0,12).join("");
      const hits = search([p], {}, needle, false)[0]?.hits.get(r);
      assert.ok(hits?.length, key);
      const marks = annotations(r.text);
      assert.equal(marks.length, r.marks.length, key);
      assert.deepEqual(ranges(r.text, r.text, true), [[0, r.text.length]]);
      assert.equal(segments(r.text, hits, marks).map(s => s.value).join(""), r.text);
      r.marks.forEach(({offset,mark}, i) => {
        assert.equal(r.text.slice(...marks[i]), mark, key);
        assert.equal(Array.from(r.text.slice(0,marks[i][0])).length, offset);
        assert.ok(links.delete(key + "/" + (i+1)), key);
      });
    }
  }
  assert.equal(links.size, 0);
});
