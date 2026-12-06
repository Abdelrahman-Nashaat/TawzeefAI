"use strict";

(function attachOcrFormOptions(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.TawzeefAIOcrFormOptions = api;
})(typeof window === "undefined" ? globalThis : window, () => {
  function supportsOcr(filename) {
    return typeof filename === "string" && filename.toLowerCase().endsWith(".pdf");
  }

  function controlState(filename, checked) {
    const supported = supportsOcr(filename);
    const selected = supported && checked === true;
    return {supported, checked: selected, languageDisabled: !selected};
  }

  function requestParameters(filename, useOcr, language) {
    if (!useOcr) return null;
    if (!supportsOcr(filename)) throw new Error("OCR is available only for PDF files.");
    return {ocr: "true", ocr_language: language};
  }

  return {supportsOcr, controlState, requestParameters};
});
