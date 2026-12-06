"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {createReviewedPassage} = require("../../frontend/postgres-demo/evidence-bundle.js");

function select(sourceText, selectionStart, selectionEnd, displayText = sourceText.replace(/\r\n?/g, "\n")) {
  return createReviewedPassage({sourceText, displayText, selectionStart, selectionEnd,
    criterionRef: "c-1"});
}

test("preserves exact excerpts and counts Unicode code points across CRLF", () => {
  const sourceText = "😀\r\n Python analyst";
  const passage = select(sourceText, 4, 10);
  assert.deepEqual(passage, {
    criterion_ref: "c-1", start: 4, end: 10, excerpt: "Python", reviewed: true,
  });
});

test("keeps selected leading and trailing spaces so offsets still identify the source", () => {
  const passage = select(" Python ", 0, 8);
  assert.equal(passage.excerpt, " Python ");
  assert.equal(passage.end - passage.start, 8);
});

test("rejects a changed display, an empty selection, and a selection split inside a surrogate pair", () => {
  assert.throws(() => select("source", 0, 3, "changed"), /display changed/);
  assert.throws(() => select("   ", 0, 3), /nonempty/);
  assert.throws(() => select("😀Python", 1, 2), /complete characters/);
});

test("limits reviewed evidence to 500 Unicode code points", () => {
  assert.throws(() => select("x".repeat(501), 0, 501), /exceeds 500/);
});
