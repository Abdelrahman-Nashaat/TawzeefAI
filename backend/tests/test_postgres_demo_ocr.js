"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const ocr = require("../../frontend/postgres-demo/ocr-form-options.js");

test("PDF OCR controls and request parameters stay aligned", () => {
  assert.deepEqual(ocr.controlState("resume.PDF", true), {
    supported: true, checked: true, languageDisabled: false,
  });
  assert.deepEqual(ocr.requestParameters("resume.PDF", true, "eng+ara"), {
    ocr: "true", ocr_language: "eng+ara",
  });
});

test("non-PDF uploads clear and disable OCR and omit its request parameters", () => {
  assert.deepEqual(ocr.controlState("resume.docx", true), {
    supported: false, checked: false, languageDisabled: true,
  });
  assert.equal(ocr.requestParameters("resume.docx", false, "eng"), null);
  assert.throws(() => ocr.requestParameters("resume.docx", true, "eng"), /only for PDF/);
});

test("unchecked PDF uploads leave OCR disabled for the request", () => {
  assert.deepEqual(ocr.controlState("resume.pdf", false), {
    supported: true, checked: false, languageDisabled: true,
  });
  assert.equal(ocr.requestParameters("resume.pdf", false, "eng"), null);
});
