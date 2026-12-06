"use strict";

(function attachGraphReviewGuards(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.TawzeefAIGraphReviewGuards = api;
})(typeof window === "undefined" ? globalThis : window, () => {
  const POLICY_INTENTS = ["adaptive", "present_offer", "reject_application", "semantic_review",
    "semantic_advance_and_reserve_slot"];

  function reviewGuardState(state, {discardOnly = false} = {}) {
    const policy = state.policy;
    const semantic = state.semantic_suggestions;
    const policyRequired = POLICY_INTENTS.includes(state.intent) && Boolean(state.plan?.includes("policy"));
    const policyCurrent = policy?.status === "abstain"
      || (policy?.status === "answer" && typeof policy.answer === "string"
        && Array.isArray(policy.sources) && policy.sources.length > 0);
    const stalePolicy = policyRequired && !policyCurrent;
    const semanticRequired = state.intent === "semantic_advance_and_reserve_slot"
      || (state.intent === "adaptive" && Boolean(state.plan?.includes("semantic")));
    const staleSemantic = semanticRequired && semantic?.status !== "current";
    const semanticReviewRequiresCurrent = state.intent === "semantic_review"
      || (state.intent === "adaptive" && Boolean(state.plan?.includes("semantic")));
    const staleSemanticReview = semanticReviewRequiresCurrent && semantic?.status !== "current";
    const planStale = Boolean(state.plan_stale);

    return {
      stalePolicy,
      staleSemantic,
      staleReadOnly: planStale || stalePolicy || staleSemanticReview,
      approvalDisabled: discardOnly || planStale || staleSemantic || stalePolicy,
      declineDisabled: planStale,
    };
  }

  return {reviewGuardState};
});
