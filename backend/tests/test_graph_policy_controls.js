"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const {reviewGuardState} = require("../../frontend/graph-review-guards.js");

const base = {
  intent: "semantic_review",
  plan: ["parser", "matching", "semantic", "policy", "human_review"],
  semantic_suggestions: {status: "current", criteria: []},
  policy: {status: "source_refs_v2"},
};

test("stale required policy blocks confirmation while preserving discard", () => {
  const result = reviewGuardState(base);
  assert.equal(result.stalePolicy, true);
  assert.equal(result.staleReadOnly, true);
  assert.equal(result.approvalDisabled, true);
  assert.equal(result.declineDisabled, false);
});

test("policy abstention is reviewable, while an answer requires at least one source", () => {
  assert.equal(reviewGuardState({...base, policy: {status: "abstain"}}).stalePolicy, false);
  assert.equal(reviewGuardState({...base, policy: {
    status: "answer", answer: "Synthetic answer", sources: [{id: "source-1"}],
  }}).stalePolicy, false);
  assert.equal(reviewGuardState({...base, policy: {
    status: "answer", answer: "Synthetic answer", sources: [],
  }}).stalePolicy, true);
});

test("stale semantic evidence and plans block action approval", () => {
  const state = {...base, intent: "adaptive", plan: ["parser", "semantic", "human_review"],
    semantic_suggestions: {status: "stale"}, policy: {status: "abstain"}};
  const result = reviewGuardState(state);
  assert.equal(result.staleSemantic, true);
  assert.equal(result.staleReadOnly, true);
  assert.equal(result.approvalDisabled, true);
  assert.equal(result.declineDisabled, false);
});

test("discard-only and stale-plan controls keep their distinct behavior", () => {
  const current = {...base, policy: {status: "abstain"}};
  assert.deepEqual(reviewGuardState(current, {discardOnly: true}), {
    stalePolicy: false, staleSemantic: false, staleReadOnly: false,
    approvalDisabled: true, declineDisabled: false,
  });
  const stalePlan = reviewGuardState({...current, plan_stale: true});
  assert.equal(stalePlan.approvalDisabled, true);
  assert.equal(stalePlan.declineDisabled, true);
});
