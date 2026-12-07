"use strict";

(function attachEvidenceBundle(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.TawzeefAIEvidenceBundle = api;
})(typeof window === "undefined" ? globalThis : window, () => ({
  createReviewedPassage({sourceText, displayText, selectionStart, selectionEnd, criterionRef}) {
    if (displayText !== sourceText.replace(/\r\n?/g, "\n")) {
      throw new Error("CV display changed; reopen the rubric.");
    }
    if (selectionStart === selectionEnd || !displayText.slice(selectionStart, selectionEnd).trim()) {
      throw new Error("Select nonempty CV evidence first.");
    }

    const sourceOffset = (position) => {
      let offset = 0;
      let display = 0;
      while (display < position && offset < sourceText.length) {
        if (sourceText[offset] === "\r" && sourceText[offset + 1] === "\n") offset++;
        offset++;
        display++;
      }
      return offset;
    };
    const originalStart = sourceOffset(selectionStart);
    const originalEnd = sourceOffset(selectionEnd);
    const splitsSurrogate = (index) => index > 0 && index < sourceText.length
      && /[\uD800-\uDBFF]/.test(sourceText[index - 1])
      && /[\uDC00-\uDFFF]/.test(sourceText[index]);
    if (splitsSurrogate(originalStart) || splitsSurrogate(originalEnd)) {
      throw new Error("Select complete characters.");
    }

    const start = Array.from(sourceText.slice(0, originalStart)).length;
    const end = Array.from(sourceText.slice(0, originalEnd)).length;
    if (end - start > 500) throw new Error("Evidence exceeds 500 characters.");
    return {criterion_ref: criterionRef, start, end,
      excerpt: sourceText.slice(originalStart, originalEnd), reviewed: true};
  },
}));
