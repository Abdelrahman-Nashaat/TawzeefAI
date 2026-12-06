"use strict";

const $ = (id) => document.getElementById(id);
let user = null;
let noticeCursor = null;
let submissionCursor = null;
let withdrawalCursor = null;
let currentInterviews = [];
let sessionGeneration = 0;
let jobRevision = null;
let conversationId = null;
let conversationGeneration = 0;
let pdfReview = null;
let auditTimelineCursor = null;
let auditTimelineGeneration = 0;
let auditTimelineFilters = '';
let rubricAuditCursor = null;
let rubricAuditGeneration = 0;
let rubricAuditFilters = '';
class StaleSession extends Error {}
function ensureCurrent(generation) { if (generation !== sessionGeneration) throw new StaleSession(); }

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  if (tag === "pre") node.dataset.i18nSkip = "true";
  return node;
}

function localizedStatus(value) {
  const status = String(value || "");
  const translated = window.TawzeefAI18n?.translate(status);
  if (translated && translated !== status) return translated;
  if (window.TawzeefAI18n?.language === "ar" && status === "advanced") return "طلب متقدم";
  return status.replaceAll("_", " ");
}

async function loadRubricTriage(target, jobId) {
  // Keep generated copy in English so the document language observer can
  // translate it and restore it correctly when the user switches languages.
  target.replaceChildren(element("p", "Loading review priorities…"));
  try {
    const data = await api(`/api/jobs/${encodeURIComponent(jobId)}/rubric/triage`);
    if (!target.isConnected) return;
    if (!data || !Array.isArray(data.items) || !Number.isSafeInteger(data.version)) {
      throw new Error("Could not read review priorities.");
    }
    const message = element("p");
    message.setAttribute("aria-live", "polite");
    const form = element("form");
    const label = element("label", "Review-priority threshold (0–100)");
    const threshold = element("input");
    threshold.type = "number"; threshold.min = "0"; threshold.max = "100"; threshold.step = "1";
    threshold.required = true;
    if (data.threshold !== null && data.threshold !== undefined) threshold.value = String(data.threshold);
    label.append(threshold);
    const save = element("button", "Save threshold"); save.type = "submit";
    form.append(label, save);
    const reload = button("Refresh recommendations", () => loadRubricTriage(target, jobId));
    const listing = element("div");
    const recommendationLabels = {
      threshold_not_configured: "No threshold is configured for this job.",
      unknown: "Assessment is missing or outdated; review required",
      priority_review: "Priority for human review",
      needs_review: "Needs human review",
      inconclusive: "The score range overlaps the threshold; outcome is unresolved.",
      finalized: "Closed application; excluded from priority list",
    };
    const priorityOrder = {priority_review: 0, inconclusive: 1, unknown: 2,
      threshold_not_configured: 3, needs_review: 4, finalized: 5};
    for (const item of [...data.items].sort((left, right) =>
      (priorityOrder[left.recommendation] ?? 5) - (priorityOrder[right.recommendation] ?? 5))) {
      const card = element("article");
      const status = String(item.application_status || "").replaceAll("_", " ");
      card.append(element("h4", `Application #${item.application_id}`),
        element("p", `Application status: ${status}`),
        element("p", recommendationLabels[item.recommendation] || "Recommendation unavailable; review the application."));
      if (item.assessment_status === "outdated") {
        card.append(element("p", "Assessment is outdated and needs a new review."));
      } else if (item.assessment_status === "not_assessed") {
        card.append(element("p", "No assessment is saved for this application."));
      }
      if (item.bounds) {
        card.append(element("p", `Assessment range: ${item.bounds.minimum}–${item.bounds.maximum} / 100 · coverage: ${item.bounds.coverage_percent}%`));
      }
      listing.append(card);
    }
    if (!data.items.length) listing.append(element("p", "No applications for this job."));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const value = Number(threshold.value);
      if (threshold.value === "" || !Number.isInteger(value) || value < 0 || value > 100) {
        message.textContent = "Enter a whole number from 0 to 100.";
        return;
      }
      save.disabled = true; threshold.disabled = true; reload.disabled = true;
      let uncertain = false;
      try {
        await api(`/api/jobs/${encodeURIComponent(jobId)}/rubric/triage-threshold`,
          jsonPut({threshold: value, expected_version: data.version}));
        if (target.isConnected) await loadRubricTriage(target, jobId);
      } catch (error) {
        uncertain = error instanceof TypeError;
        if (!isStale(error) && target.isConnected) {
          message.textContent = (uncertain
            ? "Could not connect. Refresh recommendations to verify before retrying."
            : error.message);
        }
      } finally {
        save.disabled = uncertain; threshold.disabled = uncertain; reload.disabled = false;
      }
    });
    target.replaceChildren(element("h4", "Review application priorities"),
      element("p", data.notice), message, form, reload, listing);
  } catch (error) {
    if (!isStale(error) && target.isConnected) {
      target.replaceChildren(element("p", error instanceof TypeError
        ? "Could not connect to the server." : error.message));
    }
  }
}

async function loadProvisionalQueue(target, jobId, after = 0, previousItems = []) {
  const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
  target.replaceChildren(element("p", translate("Loading provisional screening queue…")));
  try {
    const data = await api(`/api/jobs/${encodeURIComponent(jobId)}/provisional-queue?after=${encodeURIComponent(after)}`);
    if (!target.isConnected) return;
    if (!data || !Array.isArray(data.items) || !Number.isSafeInteger(data.version)) {
      throw new Error(translate("Could not read the provisional screening queue."));
    }
    const message = element("p"); message.setAttribute("aria-live", "polite");
    const form = element("form");
    const label = element("label", translate("Keyword-review threshold (0–100)"));
    const threshold = element("input");
    threshold.type = "number"; threshold.min = "0"; threshold.max = "100"; threshold.step = "1";
    threshold.required = true;
    if (data.threshold !== null && data.threshold !== undefined) threshold.value = String(data.threshold);
    label.append(threshold);
    const save = element("button", translate("Save threshold")); save.type = "submit";
    form.append(label, save);
    const notice = element("p", data.notice);
    const listing = element("div");
    const labels = {
      not_screened: translate("Not screened; HR review required"),
      pending: translate("Pending; waiting for worker or HR review"),
      stale: translate("Stale automatic result; refresh or review manually"),
      mask_review_required: translate("HR résumé-mask review required"),
      manual_review_required: translate("Manual HR review required"),
      threshold_not_configured: translate("Threshold not configured"),
      priority_review: translate("Priority for human review"),
      needs_review: translate("Needs human review"),
      finalized: translate("Closed application; excluded from priority"),
      review_record_invalid: translate("Screening record is invalid; inspect history"),
    };
    const rank = {priority_review: 0, not_screened: 1, mask_review_required: 2,
      manual_review_required: 3, pending: 4, stale: 5, review_record_invalid: 6,
      threshold_not_configured: 7, needs_review: 8, finalized: 9};
    const items = [...previousItems, ...data.items].sort((a, b) =>
      (rank[a.recommendation] ?? 6) - (rank[b.recommendation] ?? 6)
      || (b.score ?? -1) - (a.score ?? -1));
    for (const item of items) {
      const card = element("article");
      card.append(element("h4", `Application #${item.application_id}`),
        element("p", `${translate("Application status:")} ${translate(String(item.application_status || "").replaceAll("_", " "))}`),
        element("p", labels[item.recommendation] || translate("Recommendation unavailable; review the application manually.")));
      if (item.automatic_state) card.append(element("p", translate(`Automatic worker: ${item.automatic_state}.`)));
      const origin = item.origin === "system_worker" ? translate("Automatic worker")
        : item.origin === "hr" ? translate("HR refresh") : translate("not yet scored");
      card.append(element("p", `${translate("Result source:")} ${origin}.`));
      if (item.score !== null && item.score !== undefined) {
        card.append(element("p", translate(`Local keyword mentions: ${item.score}% (${item.required_mentioned}/${item.required_total} required skills)`)));
      }
      if (item.recommendation !== "finalized") {
        const refresh = button(translate("Refresh provisional result"), async () => {
          refresh.disabled = true;
          try {
            await api(`/api/applications/${encodeURIComponent(item.application_id)}/provisional-screening`,
              jsonPost({expected_snapshot_id: item.snapshot_id}));
            if (target.isConnected) await loadProvisionalQueue(target, jobId);
          } catch (error) {
            if (!isStale(error) && target.isConnected) message.textContent =
              translate("Refresh failed. Review the mask and current application manually, or reload the queue.");
            refresh.disabled = false;
          }
        });
        card.append(refresh);
      }
      listing.append(card);
    }
    if (!items.length) listing.append(element("p", translate("No applications for this job.")));
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const value = Number(threshold.value);
      if (threshold.value === "" || !Number.isInteger(value) || value < 0 || value > 100) {
        message.textContent = translate("Enter a whole number from 0 to 100."); return;
      }
      save.disabled = true; threshold.disabled = true;
      try {
        await api(`/api/jobs/${encodeURIComponent(jobId)}/provisional-threshold`,
          jsonPut({threshold: value, expected_version: data.version}));
        if (target.isConnected) await loadProvisionalQueue(target, jobId);
      } catch (error) {
        if (!isStale(error) && target.isConnected) message.textContent = error.message;
      } finally { save.disabled = false; threshold.disabled = false; }
    });
    const content = [element("h4", translate("Provisional keyword screening")),
      element("p", translate(data.worker?.note || "Worker status is unavailable.")),
      element("p", translate(data.notice)), message, form, listing];
    if (data.next_after !== null && data.next_after !== undefined) {
      const more = button(translate("Load more applications"), async () => {
        more.disabled = true;
        try { await loadProvisionalQueue(target, jobId, data.next_after, items); }
        finally { more.disabled = false; }
      });
      content.push(more);
    }
    target.replaceChildren(...content);
  } catch (error) {
      if (!isStale(error) && target.isConnected) target.replaceChildren(element("p", translate(error.message)));
  }
}

const workflowStepLabels = {
  screen: "Screen résumé",
  human_review: "Human review",
  schedule_interview: "Schedule an interview",
  await_interview: "Wait for the interview",
  confirm_interview: "Confirm the interview",
  review_interview: "Review interview details",
  prepare_offer: "Prepare an offer",
  await_offer_response: "Wait for the offer response",
  finalize_hire: "Finalize the hiring decision",
  review_offer: "Review the offer status",
  complete: "Complete",
};

function rawElement(tag, text, className) {
  const node = element(tag, text, className);
  node.dataset.i18nSkip = "true";
  return node;
}

function setupScreeningHistory(target, applicationId) {
  const heading = element("h4", "Screening history");
  const notice = element("p", "Historical keyword screening results may contain partially redacted résumé excerpts. They are not verified qualifications or hiring decisions.");
  const list = element("div");
  const load = element("button", "Load screening history");
  const refresh = element("button", "Refresh history");
  let cursor = null;
  refresh.type = "button";
  refresh.addEventListener("click", () => {
    cursor = null;
    list.replaceChildren();
    load.hidden = false;
    load.disabled = false;
    load.click();
  });
  load.type = "button";
  load.addEventListener("click", async () => {
    load.disabled = true;
    refresh.disabled = true;
    try {
      const generation = sessionGeneration;
      const query = cursor === null ? "" : `?before=${encodeURIComponent(cursor)}`;
      const page = await api(`/api/applications/${encodeURIComponent(applicationId)}/screening-history${query}`);
      ensureCurrent(generation);
      for (const entry of page.entries || []) {
        const record = element("section");
        record.append(element("p", `Screening #${entry.audit_event_id} · ${entry.created_at} · reviewer #${entry.actor_id}`));
        if (entry.status === "available" && entry.result) {
          record.append(element("p", `Required skill mentions: ${entry.result.score}%`));
          record.append(element("p", `Evidence status: ${entry.result.evidence_status || "unknown"}`));
          const details = element("details");
          details.append(element("summary", "Show retained screening result"), rawElement("pre", JSON.stringify(entry.result, null, 2)));
          record.append(details);
        } else {
          record.append(element("p", entry.status === "integrity_error"
            ? "The retained result could not be verified."
            : "No historical result was retained for this screening."));
        }
        list.append(record);
      }
      if (!page.entries?.length && cursor === null) list.append(element("p", "No screening history is available."));
      cursor = page.next_before;
      if (cursor === null) load.hidden = true;
      else { load.textContent = "Load older screenings"; load.disabled = false; }
    } catch (error) {
      if (!(error instanceof StaleSession)) list.append(element("p", "Unable to load screening history."));
      load.disabled = false;
    } finally {
      refresh.disabled = false;
    }
  });
  target.replaceChildren(heading, notice, load, refresh, list);
}

function message(text) { $("message").textContent = text; }
function updateResumeOcrControls() {
  const file = $("resume").files?.[0];
  const state = window.TawzeefAIOcrFormOptions.controlState(file?.name, $("resume-ocr").checked);
  $("resume-ocr").disabled = !state.supported;
  $("resume-ocr").checked = state.checked;
  $("resume-ocr-language").disabled = state.languageDisabled;
}
function signedOut() {
  sessionGeneration++;
  user = null;
  noticeCursor = null;
  submissionCursor = null;
  withdrawalCursor = null;
  conversationId = null;
  conversationGeneration++;
  currentInterviews = [];
  $("more-submissions").hidden = true;
  $("workspace").hidden = true;
  $("login-panel").hidden = false;
  $("logout").hidden = true;
  $("password").value = "";
  $("resume").value = "";
  $("resume-ocr").checked = false;
  $("resume-ocr-language").value = "eng";
  updateResumeOcrControls();
  $("slot-form").reset();
  $("hr-job-form").reset(); $("hr-job-id").disabled = false; jobRevision = null;
  for (const id of ["applications", "interviews", "notices", "submission-notices", "withdrawal-notices", "dashboard-results", "evaluation-results", "capstone-evaluation-results", "knowledge-results", "knowledge-documents", "hr-job-list"]) $(id).replaceChildren();
  $("more-withdrawals").hidden = true;
  $("admin-panel").hidden = true; $("admin-users").replaceChildren(); $("admin-audit").replaceChildren();
  $("knowledge-form").reset(); $("knowledge-add").reset(); $("knowledge-pdf").reset();
  pdfReview = null; $("knowledge-pdf-preview").replaceChildren(); $("knowledge-pdf-import").disabled = true;
  $("conversation-form").reset(); $("conversation-form").hidden = true;
  $("conversation-delete").hidden = true;
  $("conversation-current").textContent = "No conversation selected.";
  $("conversation-list-results").replaceChildren(); $("conversation-turns").replaceChildren();
}

async function api(path, options = {}) {
  const generation = sessionGeneration;
  let response, data;
  try {
    response = await fetch(path, { credentials: "same-origin", ...options });
    data = response.status === 204 ? null : await response.json();
  } catch (error) {
    if (generation !== sessionGeneration) throw new StaleSession();
    throw error;
  }
  if (generation !== sessionGeneration) throw new StaleSession();
  if (!response.ok) {
    if (response.status === 401) signedOut();
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : detail?.message || `Request failed (${response.status})`);
  }
  return data;
}

function jsonPost(body) {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

async function reviewDecisionReference(applicationId) {
  const preview = await api(`/api/applications/${applicationId}/hr-review-preview`, jsonPost({}));
  const requirements = [
    ...(preview.job?.required_skills || []),
    ...(preview.job?.preferred_skills || []),
    ...(preview.job?.responsibilities || [])
  ].join("\n• ");
  const message = `Review the current application before deciding.\nJob: ${preview.job?.title || preview.job_id}\nStatus: ${preview.status}\nMask status: ${preview.source_status}\n\nJob requirements:\n• ${requirements || "No requirements listed"}\n\nMasked résumé:\n${preview.source}\n\n${preview.notice}\n\nContinue only after reviewing this current material.`;
  return window.confirm(message) ? preview.reference : null;
}

function jsonPut(body) {
  return { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

async function action(button, work) {
  button.disabled = true;
  message("");
  try { await work(); } catch (error) { if (!(error instanceof StaleSession)) message(error.message || "Request failed"); }
  finally { button.disabled = false; }
}

function button(text, work) {
  const node = element("button", text);
  node.type = "button";
  node.addEventListener("click", () => action(node, work));
  return node;
}

function date(value) {
  const locale = window.TawzeefAI18n?.language === "ar" ? "ar-EG" : "en-US";
  return new Date(value).toLocaleString(locale);
}

async function showSlots(application, container) {
  const generation = sessionGeneration;
  const slots = await api(`/api/slots?application_id=${encodeURIComponent(application.id)}`);
  ensureCurrent(generation);
  const list = element("div");
  if (!slots.length) list.append(element("p", "No available slots."));
  for (const slot of slots) {
    const line = element("p", `${date(slot.start_at)} - ${date(slot.end_at)} | ${slot.interviewer} `);
    line.append(button("Book", async () => {
      const generation = sessionGeneration;
      await api(`/api/slots/${slot.id}/book`, jsonPost({ application_id: application.id }));
      ensureCurrent(generation); await refresh(); ensureCurrent(generation); message("Interview booked locally.");
    }));
    list.append(line);
  }
  container.replaceChildren(list);
}

async function showPrivateSlots(application, container) {
  const generation = sessionGeneration;
  const slots = await api(`/api/applications/${application.id}/private-slots`);
  ensureCurrent(generation);
  const list = element("div");
  if (!slots.length) list.append(element("p", "No upcoming reserved slots."));
  for (const slot of slots) {
    const line = element("p", `${date(slot.start_at)} - ${date(slot.end_at)} | ${slot.interviewer} `);
    if (slot.booked) line.append(element("span", "Booked; cancel the interview before withdrawing."));
    else line.append(button("Withdraw reservation", async () => {
      const current = sessionGeneration;
      await api(`/api/slots/${slot.id}/withdraw`, {method: "POST"});
      ensureCurrent(current); await showPrivateSlots(application, container);
      ensureCurrent(current); message("Reservation withdrawn.");
    }));
    list.append(line);
  }
  container.replaceChildren(list);
}

async function showOffers(application, container) {
  const generation = sessionGeneration;
  const role = user.role;
  const offers = await api(`/api/applications/${application.id}/offers`);
  ensureCurrent(generation);
  const list = element("div");
  if (!offers.length) list.append(element("p", "No offers yet."));
  for (const offer of offers) {
    const card = element("article");
    card.append(element("p", `Offer ${offer.id} - ${offer.status}`));
    card.append(element("pre", offer.details));
    if (offer.status === "presented" && role === "candidate" && application.status === "offered") {
      for (const decision of ["accepted", "declined"]) {
        card.append(button(decision === "accepted" ? "Accept offer" : "Decline offer", async () => {
          const current = sessionGeneration;
          await api(`/api/offers/${offer.id}/respond`, jsonPost({ decision }));
          ensureCurrent(current); await refresh(); ensureCurrent(current); message(`Offer ${decision}.`);
        }));
      }
    }
    if (offer.status === "presented" && role === "hr" && application.status === "offered") {
      card.append(button("Withdraw offer", async () => {
        const current = sessionGeneration;
        await api(`/api/offers/${offer.id}/withdraw`, { method: "POST" });
        ensureCurrent(current); await refresh(); ensureCurrent(current); message("Offer withdrawn.");
      }));
    }
    if (offer.status === "accepted" && role === "hr" && application.status === "offered") {
      card.append(button("Record hire", async () => {
        const current = sessionGeneration;
        await api(`/api/applications/${application.id}/decision`, jsonPost({ decision: "hire" }));
        ensureCurrent(current); await refresh(); ensureCurrent(current); message("Hiring decision recorded.");
      }));
    }
    list.append(card);
  }
  container.replaceChildren(list);
}

async function showResumeMask(application, container) {
  const generation = sessionGeneration;
  const endpoint = `/api/applications/${application.id}/resume/mask`;
  const review = await api(endpoint);
  ensureCurrent(generation);
  const panel = element("div");
  panel.append(element("p", `${review.notice} Only additional HR-selected spans are applied; check the entire preview for remaining identifiers.`));
  const state = element("p", `Mask review: ${review.status}; revision ${review.revision}. Offsets use Unicode characters.`);
  const source = element("textarea");
  source.readOnly = true; source.rows = 12; source.value = review.source;
  source.setAttribute("aria-label", "Partially masked résumé for HR identity review");
  panel.append(state, source);
  let spans = review.spans.map((span) => ({start: span.start, end: span.end}));
  const spanList = element("div");
  const renderSpans = () => {
    spanList.replaceChildren(element("h4", "Selected spans"));
    if (!spans.length) spanList.append(element("p", "No additional spans selected."));
    spans.forEach((span, index) => {
      const line = element("p", Array.from(review.source).slice(span.start, span.end).join(""));
      line.dataset.i18nSkip = "true";
      line.append(button("Remove", async () => { spans.splice(index, 1); renderSpans(); }));
      spanList.append(line);
    });
  };
  const select = button("Mask selected text", async () => {
    ensureCurrent(generation);
    const shown = review.source.replace(/\r\n?/g, "\n");
    if (source.value !== shown) throw new Error("The preview changed; reopen the mask review.");
    const start = source.selectionStart, end = source.selectionEnd;
    if (start === end || !source.value.slice(start, end).trim()) throw new Error("Select nonempty identifying text first.");
    const sourceOffset = (position) => {
      let offset = 0, display = 0;
      while (display < position && offset < review.source.length) {
        if (review.source[offset] === "\r" && review.source[offset + 1] === "\n") offset++;
        offset++; display++;
      }
      return offset;
    };
    const utf16Start = sourceOffset(start), utf16End = sourceOffset(end);
    const splitsSurrogate = (i) => i > 0 && i < review.source.length &&
      /[\uD800-\uDBFF]/.test(review.source[i - 1]) && /[\uDC00-\uDFFF]/.test(review.source[i]);
    if (splitsSurrogate(utf16Start) || splitsSurrogate(utf16End)) throw new Error("Select complete characters.");
    const next = {start: Array.from(review.source.slice(0, utf16Start)).length,
      end: Array.from(review.source.slice(0, utf16End)).length};
    if (spans.some((item) => next.start < item.end && item.start < next.end)) throw new Error("Selected spans cannot overlap.");
    spans.push(next); spans.sort((left, right) => left.start - right.start); renderSpans();
  });
  const save = button("Save reviewed mask", async () => {
    ensureCurrent(generation);
    const result = await api(endpoint, jsonPut({source_sha256: review.source_sha256,
      expected_source_revision: review.source_revision, expected_revision: review.revision, spans}));
    ensureCurrent(generation);
    application.score = null;
    message(`Résumé mask revision ${result.mask_revision} saved. Previous screening scores were archived; screen again. This is not anonymization.`);
    await refresh(); ensureCurrent(generation);
  });
  const history = element("div");
  const historyButton = button("View archived screening scores", async () => {
    ensureCurrent(generation);
    const result = await api(`${endpoint}/prior-scores`);
    ensureCurrent(generation);
    const rows = [element("p", result.notice)];
    for (const item of result.entries) {
      rows.push(element("h4", `Mask revision ${item.mask_revision} - ${date(item.archived_at)}`));
      rows.push(element("pre", item.result ? JSON.stringify(item.result, null, 2) : "Archived score is invalid."));
    }
    if (!result.entries.length) rows.push(element("p", "No screening scores were archived."));
    history.replaceChildren(...rows);
  });
  renderSpans(); panel.append(select, spanList, save, historyButton, history); container.replaceChildren(panel);
}

async function showResumeFieldReview(application, container) {
  const generation = sessionGeneration;
  const endpoint = `/api/applications/${application.id}/resume/field-review`;
  container.replaceChildren(element("p", "Loading structured field review..."));
  const review = await api(endpoint);
  ensureCurrent(generation);
  const panel = element("section");
  const message = element("p");
  message.setAttribute("aria-live", "polite");
  const sourceLabel = element("label", "Partially redacted résumé source ");
  const source = element("textarea");
  source.readOnly = true; source.rows = 10; source.value = review.source; sourceLabel.append(source);
  const section = element("select"), sectionLabel = element("label", "Section ");
  for (const [value, title] of [["experience", "Experience"], ["education", "Education"], ["projects", "Projects"]]) {
    const option = element("option", title); option.value = value; section.append(option);
  }
  sectionLabel.append(section);
  const field = element("select"), fieldLabel = element("label", "Field "); fieldLabel.append(field);
  const choices = {
    experience: [["role", "Role"], ["organization", "Organization"], ["period", "Period"]],
    education: [["qualification", "Qualification"], ["institution", "Institution"], ["period", "Period"]],
    projects: [["name", "Name"], ["role", "Role"], ["technologies", "Technologies"], ["period", "Period"]],
  };
  const updateFields = () => {
    field.replaceChildren();
    for (const [value, title] of choices[section.value]) {
      const option = element("option", title); option.value = value; field.append(option);
    }
  };
  section.addEventListener("change", updateFields); updateFields();
  const recordLabel = element("label", "Record number within section "), record = element("input");
  record.type = "number"; record.min = "1"; record.max = "100"; record.value = "1"; recordLabel.append(record);
  const list = element("ul");
  let draft = (review.fields || []).map(({record_ref, section: group, field: name, start, end}) =>
    ({record_ref, section: group, field: name, start, end}));
  let locked = false;
  const points = Array.from(review.source);
  const renderDraft = () => {
    list.replaceChildren();
    if (!draft.length) list.append(element("li", "No reviewed fields saved."));
    draft.forEach((item, index) => {
      const row = element("li");
      row.append(element("p", `${item.section} · ${item.record_ref} · ${item.field}: ${points.slice(item.start, item.end).join("")}`));
      const remove = button("Remove", async () => { if (!locked) { draft.splice(index, 1); renderDraft(); } });
      remove.disabled = locked; row.append(remove); list.append(row);
    });
  };
  const add = button("Add selected text", async () => {
    const startUtf16 = source.selectionStart, endUtf16 = source.selectionEnd, number = Number(record.value);
    const splitsPair = (index) => index > 0 && index < source.value.length &&
      /[\uD800-\uDBFF]/.test(source.value[index - 1]) && /[\uDC00-\uDFFF]/.test(source.value[index]);
    if (startUtf16 === endUtf16 || splitsPair(startUtf16) || splitsPair(endUtf16) ||
        !Number.isInteger(number) || number < 1 || number > 100) {
      message.textContent = "Select a valid span and a record number from 1 to 100."; return;
    }
    const rawOffset = (position) => {
      let offset = 0, display = 0;
      while (display < position && offset < review.source.length) {
        if (review.source[offset] === "\r" && review.source[offset + 1] === "\n") offset++;
        offset++; display++;
      }
      return offset;
    };
    const rawStart = rawOffset(startUtf16), rawEnd = rawOffset(endUtf16);
    const start = Array.from(review.source.slice(0, rawStart)).length;
    const end = Array.from(review.source.slice(0, rawEnd)).length;
    const record_ref = `r-${section.value}-${number}`;
    if (draft.some((item) => item.record_ref === record_ref && item.field === field.value)) {
      message.textContent = "This field already exists in the record. Remove it before replacing it."; return;
    }
    draft.push({record_ref, section: section.value, field: field.value, start, end});
    renderDraft(); message.textContent = "Added to the unsaved review.";
  });
  const save = button("Save field review", async () => {
    locked = true; renderDraft(); add.disabled = true; save.disabled = true;
    try {
      await api(endpoint, jsonPut({source_sha256: review.source_sha256,
        expected_source_context: review.source_context, expected_version: review.version, fields: draft}));
      ensureCurrent(generation); await showResumeFieldReview(application, container);
    } catch (error) {
      if (!(error instanceof StaleSession)) message.textContent = error instanceof TypeError
        ? "Connection lost. Reload the review to check whether it was saved." : error.message;
      locked = error instanceof TypeError; add.disabled = locked; save.disabled = locked; renderDraft();
    }
  });
  const reload = button("Reload field review", async () => showResumeFieldReview(application, container));
  const history = review.status === "stale"
    ? "The résumé or its redaction changed. Reload and select the spans again before saving."
    : review.status === "current"
      ? `Saved review version ${review.version}, by HR user ${review.reviewed_by}, at ${review.reviewed_at}.`
      : "No field review has been saved yet.";
  panel.append(element("p", review.notice),
    element("p", "Selected values are human-reviewed excerpts, not verified qualifications or hiring decisions."),
    element("p", `Source revision context: ${review.source_context}. Offset unit: Unicode code points.`),
    element("p", history), message, sourceLabel, sectionLabel, fieldLabel, recordLabel, add, list, save, reload);
  container.replaceChildren(panel); renderDraft();
}

async function showRubric(application, container) {
  const generation = sessionGeneration;
  const source = await api(`/api/applications/${application.id}/rubric-source`);
  ensureCurrent(generation);
  const savedEvidence = await api(`/api/applications/${application.id}/rubric/evidence`);
  ensureCurrent(generation);
  if (!Array.isArray(savedEvidence)) throw new Error("Could not load current résumé evidence.");
  const availableEvidence = [...savedEvidence];
  const evidenceSelectors = [];
  const panel = element("div");
  const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
  const pendingEvidence = [];
  panel.append(element("p", "Assess each job criterion as met, missing from the available source, or unknown. HR must review every judgment. Missing means not demonstrated in this source, not inability. Masking is incomplete; evidence does not verify qualifications."));
  panel.append(element("pre", JSON.stringify(source.job, null, 2)));
  const cv = element("textarea");
  cv.readOnly = true; cv.value = source.resume_text; cv.rows = 12;
  cv.setAttribute("aria-label", "Partially masked CV for evidence selection");
  panel.append(cv);
  const semanticResults = element("div");
  panel.append(button("Suggest local skill evidence", async () => {
    ensureCurrent(generation);
    if (!window.confirm("Use a local model on this partially masked synthetic CV to suggest evidence for job skills? Masking is incomplete; suggestions are unverified.")) return;
    ensureCurrent(generation);
    semanticResults.replaceChildren(element("p", "Checking local evidence suggestions…"));
    let result;
    try {
      result = await api(`/api/applications/${application.id}/semantic-skill-suggestions`, jsonPost({confirmed:true}));
      ensureCurrent(generation);
      if (result.source_digest !== source.source_digest) throw new Error("The CV or job changed; reopen the rubric.");
    } catch (error) {
      if (generation === sessionGeneration) semanticResults.replaceChildren(element("p", "Suggestions unavailable. Reopen the rubric and try again."));
      throw error;
    }
    const rows = [element("p", result.notice)];
    for (const criterion of result.criteria) {
      rows.push(element("p", `${criterion.category}: ${criterion.label}`));
      if (!criterion.candidates.length) rows.push(element("p", "No suggestion; this does not prove absence."));
      for (const item of criterion.candidates) rows.push(rawElement("p", `${item.retrieval_method}: ${item.excerpt}`));
    }
    semanticResults.replaceChildren(...rows);
  }), semanticResults);
  const form = element("form");
  const labels = {mandatory: "Mandatory", preferred: "Preferred", experience: "Experience", projects: "Projects", education: "Education"};
  const fields = [];
  function selectEvidence(criterionRef) {
    ensureCurrent(generation);
    return window.TawzeefAIEvidenceBundle.createReviewedPassage({
      sourceText: source.resume_text,
      displayText: cv.value,
      selectionStart: cv.selectionStart,
      selectionEnd: cv.selectionEnd,
      criterionRef,
    });
  }
  for (const criterion of source.criteria || []) {
    const row = element("div");
    row.append(element("strong", `${labels[criterion.category] || criterion.category} · ${criterion.label} `));
    const statusLabel = element("label", "Assessment ");
    const status = element("select");
    for (const [value, text] of [["unknown", "Unknown"], ["met", "Met"], ["missing", "Not demonstrated"]]) {
      const option = element("option", text); option.value = value; status.append(option);
    }
    statusLabel.append(status);
    const evidence = element("span", "No evidence selected");
    const evidenceRefs = [];
    const pendingForCriterion = [];
    const savedEvidenceLabel = element("label", "Attach a saved excerpt ");
    const savedEvidenceSelect = element("select");
    savedEvidenceSelect.setAttribute("aria-label", `Saved evidence for ${criterion.label}`);
    function refreshSavedEvidence() {
      const placeholder = element("option", "Choose current evidence");
      placeholder.value = "";
      savedEvidenceSelect.replaceChildren(placeholder, ...availableEvidence.map((item) => {
        const option = element("option", `${item.evidence_ref}: ${item.excerpt}`);
        option.value = item.evidence_ref;
        return option;
      }));
      savedEvidenceSelect.value = "";
    }
    refreshSavedEvidence();
    evidenceSelectors.push(refreshSavedEvidence);
    savedEvidenceLabel.append(savedEvidenceSelect);
    const attachSavedEvidence = button("Attach saved evidence", () => {
      const selected = availableEvidence.find((item) => item.evidence_ref === savedEvidenceSelect.value);
      if (!selected || evidenceRefs.includes(selected.evidence_ref) || evidenceRefs.length >= 20) return;
      evidenceRefs.push(selected.evidence_ref);
      evidence.textContent = `${evidenceRefs.length} evidence reference(s); latest: ${selected.excerpt}`;
      savedEvidenceSelect.value = "";
    });
    const attestationLabel = element("label", "I reviewed the available source for absence ");
    const absenceAttestation = element("input"); absenceAttestation.type = "checkbox";
    attestationLabel.prepend(absenceAttestation);
    attestationLabel.hidden = true;
    status.addEventListener("change", () => { attestationLabel.hidden = status.value !== "missing"; });
    row.append(statusLabel, button("Queue selected evidence", async () => {
      if (pendingEvidence.length >= 30) throw new Error("Select no more than 30 excerpts in one evidence bundle.");
      const queued = selectEvidence(criterion.criterion_ref);
      if (pendingForCriterion.some((item) => item.start === queued.start && item.end === queued.end)) {
        throw new Error("This excerpt is already queued for this criterion.");
      }
      pendingEvidence.push(queued); pendingForCriterion.push(queued); renderPendingEvidence();
      evidence.textContent = `${pendingForCriterion.length} excerpt(s) queued; save the bundle to attach them.`;
    }), savedEvidenceLabel, attachSavedEvidence, evidence, attestationLabel);
    fields.push({criterion, status, evidenceRefs, absenceAttestation, evidence, pendingForCriterion}); form.append(row);
  }
  const bundleStatus = element("p", translate("Pending excerpts are not saved until the evidence bundle is committed."));
  const bundleList = element("ul");
  function renderPendingEvidence() {
    bundleList.replaceChildren(...pendingEvidence.map((item, index) => {
      const criterion = (source.criteria || []).find((candidate) => candidate.criterion_ref === item.criterion_ref);
      const row = element("li", `${criterion?.label || item.criterion_ref}: ${item.excerpt}`);
      row.append(button("Remove", () => {
        pendingEvidence.splice(index, 1);
        const owner = fields.find((field) => field.criterion.criterion_ref === item.criterion_ref);
        if (owner) {
          const itemIndex = owner.pendingForCriterion.indexOf(item);
          if (itemIndex >= 0) owner.pendingForCriterion.splice(itemIndex, 1);
          owner.evidence.textContent = owner.pendingForCriterion.length
            ? `${owner.pendingForCriterion.length} excerpt(s) queued; save the bundle to attach them.`
            : (owner.evidenceRefs.length ? `${owner.evidenceRefs.length} evidence reference(s) selected` : "No evidence selected");
        }
        renderPendingEvidence();
      }));
      return row;
    }));
    bundleStatus.textContent = pendingEvidence.length
      ? translate(`Queued excerpts: ${pendingEvidence.length}`)
      : translate("Pending excerpts are not saved until the evidence bundle is committed.");
    bundleSave.disabled = pendingEvidence.length === 0;
  }
  const bundleSave = element("button", "Save selected evidence bundle");
  bundleSave.type = "button";
  bundleSave.addEventListener("click", () => action(bundleSave, async () => {
    ensureCurrent(generation);
    if (!pendingEvidence.length || pendingEvidence.length > 30) {
      throw new Error("Select between 1 and 30 reviewed excerpts.");
    }
    const result = await api(`/api/applications/${application.id}/rubric/evidence-bundle`,
      jsonPost({snapshot: source.source_digest, items: pendingEvidence}));
    ensureCurrent(generation);
    for (const item of result.items || []) {
      if (!availableEvidence.some((saved) => saved.evidence_ref === item.evidence.evidence_ref)) {
        availableEvidence.push(item.evidence);
      }
      const owner = fields.find((field) => field.criterion.criterion_ref === item.criterion_ref);
      if (owner && !owner.evidenceRefs.includes(item.evidence.evidence_ref)) {
        owner.evidenceRefs.push(item.evidence.evidence_ref);
        owner.evidence.textContent = `${owner.evidenceRefs.length} evidence reference(s); latest: ${item.evidence.excerpt}`;
      }
    }
    evidenceSelectors.forEach((refresh) => refresh());
    pendingEvidence.length = 0;
    for (const field of fields) field.pendingForCriterion.length = 0;
    renderPendingEvidence();
    bundleStatus.textContent = translate("Evidence bundle saved; no judgment or score was changed.");
  }).finally(() => { bundleSave.disabled = pendingEvidence.length === 0; }));
  bundleSave.disabled = true;
  form.append(bundleStatus, bundleList, bundleSave);
  if (!fields.length) form.append(element("p", "No criteria are configured for this job. Add job requirements before applicants are submitted."));
  const submit = element("button", "Save HR rubric review"); submit.type = "submit"; form.append(submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    action(event.submitter, async () => {
      ensureCurrent(generation);
      if (!fields.length) throw new Error("This job has no rubric criteria.");
      if (pendingEvidence.length) throw new Error("Save the pending evidence bundle before submitting the assessment.");
      const judgments = fields.map(({criterion, status, evidenceRefs, absenceAttestation}) => ({
        criterion_ref: criterion.criterion_ref, status: status.value, evidence_refs: evidenceRefs,
        reviewed_by_hr: status.value !== "unknown",
        absence_review_attested: status.value === "missing" && absenceAttestation.checked
      }));
      const review = await api(`/api/applications/${application.id}/rubric-assessment`, jsonPost({source_digest: source.source_digest, judgments}));
      ensureCurrent(generation);
      const result = element("div");
      result.append(element("p", `HR assessment range: ${review.lower} - ${review.upper}. This is not an automatic decision.`));
      if (Number.isInteger(review.audit_event_id) && judgments.some((item) => item.status !== "unknown")) {
        const feedbackForm = element("form");
        const feedbackLabel = element("label", "Candidate-facing explanation ");
        const feedback = element("textarea"); feedback.required = true; feedback.maxLength = 2000;
        feedbackLabel.append(feedback);
        const detailLabel = element("label", "Also share category scores and selected evidence");
        detailLabel.className = "inline-checkbox";
        const includeDetails = element("input"); includeDetails.type = "checkbox"; detailLabel.prepend(includeDetails);
        const share = element("button", "Share explanation and score range"); share.type = "submit";
        feedbackForm.append(element("p", "Review your explanation before sharing it with the candidate. Private rubric judgments and CV excerpts stay hidden unless the optional box is checked."), detailLabel, feedbackLabel, share);
        feedbackForm.addEventListener("submit", (event) => {
          event.preventDefault();
          action(event.submitter, async () => {
            ensureCurrent(generation);
            const explanation = feedback.value.trim();
            if (!explanation) throw new Error("Enter an explanation to share.");
            await api(`/api/applications/${application.id}/candidate-feedback`, jsonPost({audit_event_id: review.audit_event_id,
              explanation, include_details: includeDetails.checked}));
            ensureCurrent(generation); feedback.value = ""; message("Assessment feedback shared with candidate.");
          });
        });
        result.append(feedbackForm, button("Retract candidate feedback", async () => {
          ensureCurrent(generation);
          await api(`/api/applications/${application.id}/candidate-feedback`, { method: "DELETE" });
          ensureCurrent(generation); message("Candidate feedback retracted.");
        }));
        result.append(button("Advance using this review", async () => {
          ensureCurrent(generation);
          const reviewReference = await reviewDecisionReference(application.id);
          ensureCurrent(generation);
          if (!reviewReference) return;
          await api(`/api/applications/${application.id}/decision`, jsonPost({decision: "advance", rubric_event_id: review.audit_event_id, review_reference: reviewReference}));
          ensureCurrent(generation); await refresh(); ensureCurrent(generation); message("Application advanced by HR using this review.");
        }));
      }
      container.replaceChildren(result);
    });
  });
  panel.append(form); container.replaceChildren(panel);
}

async function manageFeedback(application, container) {
  const generation = sessionGeneration;
  const history = await api(`/api/applications/${application.id}/rubric-history?limit=1`);
  ensureCurrent(generation);
  const panel = element("div");
  const current = history.items[0];
  panel.append(button("Retract candidate feedback", async () => {
    ensureCurrent(generation);
    await api(`/api/applications/${application.id}/candidate-feedback`, { method: "DELETE" });
    ensureCurrent(generation); message("Candidate feedback retracted.");
  }));
  if (!current || current.is_stale) {
    panel.append(element("p", "A current HR rubric review is required before sharing feedback."));
  } else {
    panel.append(element("p", `The candidate will see score range ${current.lower} - ${current.upper} and your explanation. Private rubric judgments and CV excerpts are not shared automatically.`));
    const form = element("form"); const label = element("label", "Candidate-facing explanation ");
    const explanation = element("textarea"); explanation.required = true; explanation.maxLength = 2000; label.append(explanation);
    const detailLabel = element("label", "Also share category scores and selected evidence");
    detailLabel.className = "inline-checkbox";
    const includeDetails = element("input"); includeDetails.type = "checkbox"; detailLabel.prepend(includeDetails);
    const submit = element("button", "Share feedback"); submit.type = "submit"; form.append(label, submit);
    form.prepend(detailLabel, element("p", "Private rubric judgments and CV excerpts stay hidden unless the optional box is checked."));
    form.addEventListener("submit", (event) => {
      event.preventDefault(); action(event.submitter, async () => {
        ensureCurrent(generation);
        const text = explanation.value.trim(); if (!text) throw new Error("Enter an explanation to share.");
        await api(`/api/applications/${application.id}/candidate-feedback`, jsonPost({audit_event_id: current.audit_event_id,
          explanation: text, include_details: includeDetails.checked}));
        ensureCurrent(generation); explanation.value = ""; message("Assessment feedback shared with candidate.");
      });
    });
    panel.append(form);
  }
  container.replaceChildren(panel);
}

function renderApplications(applications, jobs) {
  const target = $("applications"); target.replaceChildren();
  if (!applications.length) target.append(element("p", "No applications yet."));
  const compareSelection = [];
  if (user.role === "hr" && applications.length >= 2) {
    const generation = sessionGeneration;
    const results = element("div");
    target.append(element("p", "Select 2–20 applications for the same job with current HR reviews."));
    target.append(button("Compare HR reviews", async () => {
      ensureCurrent(generation);
      const selected = compareSelection.filter((item) => item.checkbox.checked).map((item) => item.id);
      if (selected.length < 2 || selected.length > 20) throw new Error("Select 2–20 applications.");
      const comparison = await api("/api/hr/rubric-comparison", jsonPost({ application_ids: selected }));
      ensureCurrent(generation);
      const content = [element("p", comparison.notice)];
      for (const review of comparison.reviews) content.push(element("p", `Application ${review.application_id}: ${review.lower}–${review.upper}`));
      for (const pair of comparison.pairs) content.push(element("p", pair.higher_range === null
        ? `Applications ${pair.application_ids.join(" and ")}: ranges overlap; order indeterminate.`
        : `Applications ${pair.application_ids.join(" and ")}: application ${pair.higher_range} has the higher range.`));
      results.replaceChildren(...content);
    }), results);
  }
  for (const application of applications) {
    const card = element("article");
    const title = jobs.find((job) => job.id === application.job_id)?.title || application.job_id;
    card.append(element("h3", `${title} - application ${application.id}`));
    card.append(element("p", `${window.TawzeefAI18n?.translate("Status:") || "Status:"} ${localizedStatus(application.status)}`));
    if (user.role === "candidate") {
      if (["submitted", "advanced", "offered"].includes(application.status)) {
        card.append(button("Withdraw application", async () => {
          if (!window.confirm("Withdraw this application? Future interviews and unanswered offers will be cancelled locally. No cancellation email will be sent. Contact HR if you have accepted an offer.")) return;
          const generation = sessionGeneration;
          const result = await api(`/api/applications/${application.id}/withdraw`, jsonPost({confirmed: true}));
          ensureCurrent(generation); await refresh(); ensureCurrent(generation);
          message(result.confirmation_email_sent ? "Application withdrawn locally. A prior confirmation email was sent; no cancellation email or calendar update was sent. Contact HR." : "Application withdrawn locally. No email or calendar update was sent.");
        }));
      }
      const progress = element("p");
      card.append(button("View current stage", async () => {
        const generation = sessionGeneration;
        const result = await api(`/api/workflows/${application.id}/progress`);
        ensureCurrent(generation);
        progress.textContent = `${window.TawzeefAI18n?.translate("Current stage:") || "Current stage:"} ${localizedStatus(result.stage)}`;
      }), progress);
      const feedback = element("div");
      card.append(button("View published assessment", async () => {
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/candidate-assessment`);
        ensureCurrent(generation);
        if (result.status !== "current") { feedback.replaceChildren(element("p", window.TawzeefAI18n?.translate("No current feedback has been shared.") || "No current feedback has been shared.")); return; }
        const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
        const content = [element("p", translate(`HR assessment range: ${result.bounds.minimum} - ${result.bounds.maximum}`)),
          rawElement("p", result.explanation), element("p", translate(result.notice))];
        for (const item of result.categories || []) {
          const category = element("section");
          const labels = {mandatory_skills: "Required skills", preferred_skills: "Preferred skills",
            experience: "Experience", projects: "Projects", education: "Education"};
          category.append(element("h4", `${translate(labels[item.category] || item.category)} (${item.weight}%)`));
          if (Array.isArray(item.criteria)) {
            category.append(element("p", `${translate("Evidence-supported range")}: ${item.minimum_points} - ${item.maximum_points}`));
            for (const criterion of item.criteria) {
              const detail = element("div");
              const statusLabels = {met: "Met", missing: "Not demonstrated", unknown: "Unknown"};
              detail.append(element("strong", `${criterion.criterion}: ${translate(statusLabels[criterion.status] || criterion.status)}`));
              for (const excerpt of criterion.evidence || []) detail.append(element("p", `${translate("Evidence")}:`), rawElement("p", excerpt));
              category.append(detail);
            }
            content.push(category);
            continue;
          }
          const reviewerScore = item.reviewer_score === null ? translate("Unknown / not reviewed") : `${item.reviewer_score}/100`;
          const scoreLine = element("p");
          scoreLine.append(element("span", translate("Reviewer score:")), document.createTextNode(` ${reviewerScore}`));
          category.append(scoreLine);
          if (item.evidence) category.append(element("p", `${translate("Evidence")}:`), rawElement("p", item.evidence));
          content.push(category);
        }
        feedback.replaceChildren(...content);
      }), feedback);
      const screeningPreview = element("div");
      card.append(button("Preview keyword match", async () => {
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/candidate-screening`);
        ensureCurrent(generation);
        const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
        const content = [element("p", translate(`Required skills mentioned: ${result.score}%`)),
          element("p", translate(result.notice))];
        for (const [label, items] of [["Required skills", result.required], ["Preferred skills", result.preferred]]) {
          const section = element("section");
          section.append(element("h4", translate(label)));
          for (const item of items || []) {
            const row = element("p");
            row.append(rawElement("strong", item.skill), element("span", ` — ${translate(item.mentioned ? "Mentioned" : "No mention found")}`));
            section.append(row);
            for (const excerpt of item.evidence || []) section.append(rawElement("p", excerpt));
          }
          content.push(section);
        }
        screeningPreview.replaceChildren(...content);
      }), screeningPreview);
    }
    const offers = element("div");
    card.append(button("View offers", () => showOffers(application, offers)), offers);
    if (user.role === "candidate" && application.status === "advanced") {
      const slots = element("div");
      card.append(button("Find available slots", () => showSlots(application, slots)), slots);
    }
    if (user.role === "hr") {
      card.append(element("p", `Candidate ${application.candidate_id}`));
      const workflowPanel = element("div");
      async function loadWorkflowStatus(runNextStep) {
        const generation = sessionGeneration;
        workflowPanel.replaceChildren(element("p", "Loading workflow status..."));
        try {
          const workflow = await api(`/api/workflows/${application.id}`,
            runNextStep ? {method: "POST"} : {});
          ensureCurrent(generation);
          const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
          const step = workflowStepLabels[workflow.next_step] || workflow.next_step;
          workflowPanel.replaceChildren(
            element("p", translate(`Next step: ${step}`)),
            element("p", translate("HR decisions remain manual; this status summarizes saved records.")),
          );
        } catch (error) {
          if (error instanceof StaleSession) throw error;
          workflowPanel.replaceChildren(element("p", "Could not load workflow status. Refresh and try again."));
          throw error;
        }
      }
      card.append(button("View workflow status", () => loadWorkflowStatus(false)),
        button("Run next workflow step", () => loadWorkflowStatus(true)), workflowPanel);
      const aiReviewPanel = element("div");
      card.append(button("Prepare read-only AI review", async () => {
        const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
        if (!window.confirm(translate("Send job requirements, workflow status, and de-identified skill indicators to Groq for read-only preparation? No résumé text or hiring decision is sent."))) return;
        const generation = sessionGeneration;
        aiReviewPanel.replaceChildren(element("p", translate("Preparing AI-assisted review…")));
        const result = await api(`/api/agent/${application.id}/review`, {method: "POST"});
        ensureCurrent(generation);
        const content = [element("p", translate(result.notice)),
          element("p", `${translate("Preparation status:")} ${translate(result.status)}`)];
        if (result.answer) content.push(element("p", translate(result.answer)));
        for (const name of result.tool_trace || []) {
          content.push(element("h4", translate(name)), element("p", JSON.stringify(result.evidence[name])));
        }
        aiReviewPanel.replaceChildren(...content);
      }), aiReviewPanel);
      const auditPanel = element("div");
      const auditRows = element("div");
      let auditCursor = null;
      let auditGeneration = 0;
      async function loadAudit(append) {
        const generation = sessionGeneration;
        const view = append ? auditGeneration : ++auditGeneration;
        const query = append && auditCursor !== null ? `?before=${encodeURIComponent(auditCursor)}` : "";
        const result = await api(`/api/applications/${application.id}/audit${query}`);
        ensureCurrent(generation);
        if (view !== auditGeneration) return;
        const rows = result.items.map(item => element("p", `${item.created_at} · ${item.action}${item.decision ? `: ${item.decision}` : ""} · actor ${item.actor_id}`));
        if (append) auditRows.append(...rows); else auditRows.replaceChildren(...rows);
        if (!append && !rows.length) auditRows.append(element("p", "No audit events."));
        auditCursor = result.next_before; moreAudit.hidden = auditCursor === null;
      }
      const moreAudit = button("Load older audit events", () => loadAudit(true));
      moreAudit.hidden = true;
      auditPanel.append(element("p", "Event metadata only; assessment details are not shown."), auditRows, moreAudit);
      card.append(button("View audit timeline", () => loadAudit(false)), auditPanel);
      const duplicatesPanel = element("div");
      let duplicatesGeneration = 0;
      card.append(button("Check exact CV duplicates", async () => {
        const generation = sessionGeneration, view = ++duplicatesGeneration;
        duplicatesPanel.replaceChildren(element("p", "Checking…"));
        const result = await api(`/api/applications/${application.id}/duplicates`);
        ensureCurrent(generation);
        if (view !== duplicatesGeneration) return;
        const rows = [element("p", "Only exact normalized extracted CV text is checked. A match is not proof of fraud.")];
        if (!result.matches.length) rows.push(element("p", "No exact matches found."));
        for (const match of result.matches) {
          rows.push(element("p", `Application ${match.application_id} · Candidate ${match.candidate_id} · Job ${match.job_id} · ${match.status}`));
        }
        if (result.truncated) rows.push(element("p", "Only the first 50 matches are shown."));
        if (result.scan_truncated) rows.push(element("p", "Only the newest 2,000 applications were checked."));
        duplicatesPanel.replaceChildren(...rows);
      }), duplicatesPanel);
      const graphForm = element("form");
      const graphLabel = element("label", "Optional policy question ");
      const graphQuestion = element("input");
      graphQuestion.maxLength = 2000; graphLabel.append(graphQuestion);
      const previewLabel = element("label", "Include local keyword-matching preview in adaptive review ");
      const previewOption = element("input"); previewOption.type = "checkbox"; previewLabel.append(previewOption);
      const graphSubmit = element("button", "Run read-only specialist review");
      graphSubmit.type = "submit";
      const graphOutput = element("pre");
      graphForm.append(graphLabel, previewLabel, graphSubmit, graphOutput);
      graphForm.addEventListener("submit", (event) => {
        event.preventDefault();
        const generation = sessionGeneration;
        action(event.submitter, async () => {
          const result = await api(`/api/applications/${application.id}/graph-review`, jsonPost({policy_question: graphQuestion.value}));
          ensureCurrent(generation);
          graphOutput.textContent = JSON.stringify(result, null, 2);
        });
      });
      card.append(graphForm);
      const draftPanel = element("div");
      const draftGeneration = sessionGeneration;
      let draftViewGeneration = 0;
      function ensureDraftView(session, view) {
        ensureCurrent(session);
        if (view !== draftViewGeneration) throw new StaleSession();
      }
      const slotDraftForm = element("form");
      const draftStartLabel = element("label", "Proposed interview start (local time) "), draftStart = element("input");
      const draftEndLabel = element("label", "Proposed interview end (local time) "), draftEnd = element("input");
      const draftInterviewerLabel = element("label", "Proposed interviewer "), draftInterviewer = element("input");
      draftStart.type = draftEnd.type = "datetime-local";
      draftStart.required = draftEnd.required = draftInterviewer.required = true;
      draftInterviewer.maxLength = 120;
      draftStartLabel.append(draftStart); draftEndLabel.append(draftEnd); draftInterviewerLabel.append(draftInterviewer);
      const proposeSlot = element("button", "Propose advancement and private slot"); proposeSlot.type = "submit";
      const resumableSlot = element("button", "Start resumable advancement and private slot"); resumableSlot.type = "submit";
      const reserveSlot = element("button", "Start resumable private slot proposal"); reserveSlot.type = "submit";
      slotDraftForm.append(draftStartLabel, draftEndLabel, draftInterviewerLabel,
        element("p", "The candidate must book the slot after HR approves the proposal."));
      if (application.status === "submitted") slotDraftForm.append(proposeSlot, resumableSlot);
      if (application.status === "advanced") slotDraftForm.append(reserveSlot);
      slotDraftForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (proposeSlot.disabled || resumableSlot.disabled || reserveSlot.disabled) return;
        const submitter = event.submitter || (application.status === "advanced" ? reserveSlot : proposeSlot);
        proposeSlot.disabled = resumableSlot.disabled = reserveSlot.disabled = true;
        const generation = sessionGeneration;
        action(submitter, async () => {
          ensureCurrent(draftGeneration);
          const view = ++draftViewGeneration;
          const from = new Date(draftStart.value), to = new Date(draftEnd.value);
          if (!draftStart.value || !draftEnd.value || Number.isNaN(from.valueOf()) || Number.isNaN(to.valueOf())) throw new Error("Enter valid slot times.");
          const resumable = submitter === resumableSlot || submitter === reserveSlot;
          const endpoint = resumable ? "graph-review-preparations" : "graph-review-drafts";
          const result = await api(`/api/applications/${application.id}/${endpoint}`, jsonPost({
            policy_question: graphQuestion.value, intent: submitter === reserveSlot ? "reserve_slot" : "advance",
            slot: {start_at: from.toISOString(), end_at: to.toISOString(), interviewer: draftInterviewer.value}
          }));
          ensureDraftView(generation, view); slotDraftForm.reset(); graphQuestion.value = "";
          draftPanel.replaceChildren(element("p", resumable
            ? `Proposal ${result.id} started. Open saved reviews to continue preparation.`
            : `Saved proposal ${result.id}. Reopen to review and approve or discard.`));
        }).finally(() => { proposeSlot.disabled = resumableSlot.disabled = reserveSlot.disabled = false; });
      });
      async function startAdaptiveReview(modelPlan) {
        ensureCurrent(draftGeneration);
        if (modelPlan && !window.confirm("Send only the application stage and assessment status to Groq to choose review steps? Use synthetic data only.")) return;
        ensureCurrent(draftGeneration);
        const view = ++draftViewGeneration;
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/adaptive-review-preparations`,
          jsonPost({policy_question: graphQuestion.value, model_plan: modelPlan,
            ...(previewOption.checked ? {keyword_preview: true} : {})}));
        ensureDraftView(generation, view); graphQuestion.value = "";
        draftPanel.replaceChildren(element("p", `Adaptive review ${result.id} started. Plan: ${result.plan.join(", ")}. Source: ${result.plan_source}. Open saved reviews to continue preparation.`));
      }
      card.append(button("Start adaptive review", () => startAdaptiveReview(false)),
        button("Start AI-planned adaptive review", () => startAdaptiveReview(true)),
        button("Start resumable review", async () => {
        ensureCurrent(draftGeneration);
        const view = ++draftViewGeneration;
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/graph-review-preparations`, jsonPost({policy_question: graphQuestion.value}));
        ensureDraftView(generation, view); graphQuestion.value = "";
        draftPanel.replaceChildren(element("p", `Review ${result.id} started. Open saved reviews to continue preparation.`));
      }), button("Start resumable advancement proposal", async () => {
        ensureCurrent(draftGeneration);
        const view = ++draftViewGeneration;
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/graph-review-preparations`, jsonPost({policy_question: graphQuestion.value, intent: "advance"}));
        ensureDraftView(generation, view); graphQuestion.value = "";
        draftPanel.replaceChildren(element("p", `Proposal ${result.id} started. Open saved reviews to continue preparation.`));
      }), button("Save supervised review", async () => {
        ensureCurrent(draftGeneration);
        const view = ++draftViewGeneration;
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/graph-review-drafts`, jsonPost({policy_question: graphQuestion.value}));
        ensureDraftView(generation, view); graphQuestion.value = "";
        draftPanel.replaceChildren(element("p", `Saved review ${result.id}. Reopen it to acknowledge or discard.`));
      }), button("Propose advancement for HR approval", async () => {
        ensureCurrent(draftGeneration);
        const view = ++draftViewGeneration;
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/graph-review-drafts`, jsonPost({policy_question: graphQuestion.value, intent: "advance"}));
        ensureDraftView(generation, view); graphQuestion.value = "";
        draftPanel.replaceChildren(element("p", `Saved proposal ${result.id}. Reopen to review and approve or discard.`));
      }), button("Open saved reviews", async () => {
        ensureCurrent(draftGeneration);
        const listView = ++draftViewGeneration;
        const generation = sessionGeneration;
        const drafts = await api(`/api/applications/${application.id}/graph-review-drafts`);
        ensureDraftView(generation, listView);
        const list = element("div");
        if (!drafts.length) list.append(element("p", "No saved reviews."));
        for (const draft of drafts) {
          const row = element("div"); row.append(element("p", `Review ${draft.id}: ${draft.status}`));
          row.append(button("Open review", async () => {
            ensureCurrent(generation);
            const viewGeneration = ++draftViewGeneration;
            const current = sessionGeneration;
            async function renderReview() {
            const opened = await api(`/api/graph-review-drafts/${draft.id}`);
            ensureDraftView(current, viewGeneration);
            const view = element("div");
            if (opened.plan) view.append(element("p", `Adaptive plan: ${opened.plan.join(", ")}. Source: ${opened.plan_source}.`));
            view.append(element("pre", opened.stale ? "Sources or availability changed; start a new review." : JSON.stringify(opened.result, null, 2)));
            if (!opened.stale && opened.slot) {
              view.append(element("p", `Proposed private slot (UTC): ${opened.slot.start_at} to ${opened.slot.end_at}; interviewer: ${opened.slot.interviewer}`),
                element("p", opened.intent === "reserve_slot" ? "Approval reserves this slot; the candidate must still book it." : "Approval advances the application and reserves this slot; the candidate must still book it."));
            }
            if (!opened.stale && opened.intent === "present_offer") {
              view.append(element("p", "Proposed offer terms (review before approval):"), element("pre", opened.offer_details));
              view.append(element("p", "Approval presents these terms locally; the candidate must respond."));
            }
            if (opened.status === "pending") {
              if (!opened.stale && opened.preparation && !opened.preparation.ready) {
                view.append(element("p", `Preparation complete: ${opened.preparation.completed.join(", ")}. Next: ${opened.preparation.next}.`));
                view.append(button("Continue preparation", async () => {
                  ensureDraftView(current, viewGeneration);
                  await api(`/api/graph-review-drafts/${draft.id}/prepare`, {method: "POST"});
                  ensureDraftView(current, viewGeneration);
                  await renderReview();
                }));
                view.append(button("Complete remaining preparation", async () => {
                  ensureDraftView(current, viewGeneration);
                  try { await api(`/api/graph-review-drafts/${draft.id}/prepare-all`, {method: "POST"}); }
                  catch (error) {
                    ensureDraftView(current, viewGeneration);
                    draftPanel.replaceChildren(element("p", "Preparation stopped. Reopen the review to inspect saved progress."));
                    throw error;
                  }
                  ensureDraftView(current, viewGeneration);
                  await renderReview();
                }));
              }
              if (!opened.stale && opened.preparation?.ready) {
                const labels = {
                  review_advance: "Review whether to advance the application",
                  review_rubric: "Review the applicant's assessment",
                  candidate_can_book: "Candidate can choose an available interview slot",
                  review_interview_schedule: "Review interview scheduling",
                  review_scheduled_interview: "Review the scheduled interview",
                  review_offer_or_next_interview: "Review an offer or another interview",
                  review_offer_status: "Review the offer and candidate response",
                  review_closed_application: "Review the closed application",
                  review_application_status: "Review the application status"
                };
                view.append(element("p", `Suggested next step: ${labels[opened.preparation.suggested_step] || "Review the application"}. HR must decide.`));
                if (opened.plan && opened.plan.includes("matching")) {
                  const semanticEvidence = element("div");
                  view.append(button("Suggest semantic evidence for this review", async () => {
                    ensureDraftView(current, viewGeneration);
                    if (!window.confirm("Use a local model on this partially masked synthetic CV to suggest evidence for job skills? Masking is incomplete; suggestions are unverified.")) return;
                    ensureDraftView(current, viewGeneration);
                    semanticEvidence.replaceChildren(element("p", "Checking local evidence suggestions…"));
                    try {
                      const result = await api(`/api/applications/${application.id}/semantic-skill-suggestions`, jsonPost({confirmed:true}));
                      ensureDraftView(current, viewGeneration);
                      const latest = await api(`/api/graph-review-drafts/${draft.id}`);
                      ensureDraftView(current, viewGeneration);
                      if (latest.stale || latest.status !== "pending" || !latest.preparation?.ready || !latest.plan?.includes("matching")) {
                        throw new Error("Review changed; reopen it before requesting evidence.");
                      }
                      const rows = [element("p", result.notice), element("p", "These optional leads are not saved in the review or used for approval.")];
                      for (const criterion of result.criteria) {
                        rows.push(element("p", `${criterion.category}: ${criterion.label}`));
                        if (!criterion.candidates.length) rows.push(element("p", "No suggestion; this does not prove absence."));
                        for (const item of criterion.candidates) rows.push(element("p", `${item.retrieval_method}: ${item.excerpt}`));
                      }
                      semanticEvidence.replaceChildren(...rows);
                    } catch (error) {
                      if (current === sessionGeneration && viewGeneration === draftViewGeneration) semanticEvidence.replaceChildren(element("p", "Evidence unavailable or the review changed. Reopen the review and try again."));
                      throw error;
                    }
                  }), semanticEvidence);
                }
                if (!opened.plan) view.append(button("Ask AI for a review suggestion", async () => {
                  ensureDraftView(current, viewGeneration);
                  if (!window.confirm("Send only the application stage, assessment status, interview status, and slot availability to Groq? Use synthetic data only.")) return;
                  const result = await api(`/api/graph-review-drafts/${draft.id}/ai-suggestion`, {method: "POST"});
                  ensureDraftView(current, viewGeneration);
                  view.append(element("p", `AI suggestion: ${labels[result.suggested_step] || "Review the application"}. ${result.notice}`));
                }));
              }
              for (const reviewed of (opened.stale || (opened.preparation && !opened.preparation.ready) ? [false] : [true, false])) {
                view.append(button(reviewed ? (opened.intent === "present_offer" ? "Approve offer" : opened.intent === "reserve_slot" ? "Approve private slot" : opened.intent === "advance" ? (opened.slot ? "Approve advancement and private slot" : "Approve advancement") : "Acknowledge review") : "Discard review", async () => {
                  ensureDraftView(current, viewGeneration);
                  const active = sessionGeneration;
                  try { await api(`/api/graph-review-drafts/${draft.id}/resume`, jsonPost({reviewed})); }
                  catch (error) {
                    ensureDraftView(active, viewGeneration);
                    draftPanel.replaceChildren(element("p", "The review could not be completed. Reopen it before trying again."));
                    throw error;
                  }
                  ensureDraftView(active, viewGeneration);
                  const confirmation = reviewed ? (opened.intent === "present_offer" ? "Offer presented locally. The candidate must respond." : opened.intent === "reserve_slot" ? "Private slot reserved. The candidate must book it." : opened.intent === "advance" ? (opened.slot ? "Application advanced and private slot reserved. The candidate must book it." : "Application advanced by HR.") : "Review acknowledged. No decision made.") : "Review discarded.";
                  if (reviewed && ["advance", "reserve_slot", "present_offer"].includes(opened.intent)) {
                    try { await refresh(); ensureDraftView(active, viewGeneration); }
                    catch (error) {
                      ensureDraftView(active, viewGeneration);
                      message(`${confirmation} Refresh the page to update the displayed status.`);
                      return;
                    }
                    message(confirmation);
                  } else draftPanel.replaceChildren(element("p", confirmation));
                }));
              }
            }
            draftPanel.replaceChildren(view);
            }
            await renderReview();
          })); list.append(row);
        }
        draftPanel.replaceChildren(list);
      }), slotDraftForm, draftPanel);
      if (application.status === "advanced") {
        const offerReviewForm = element("form");
        const offerReviewLabel = element("label", "Proposed offer terms ");
        const offerReviewInput = element("textarea");
        offerReviewInput.required = true; offerReviewInput.maxLength = 4000;
        offerReviewLabel.append(offerReviewInput);
        const offerReviewSubmit = element("button", "Start resumable offer review"); offerReviewSubmit.type = "submit";
        offerReviewForm.append(offerReviewLabel, element("p", "HR must review and approve these terms before they are presented."), offerReviewSubmit);
        offerReviewForm.addEventListener("submit", event => {
          event.preventDefault();
          action(event.submitter || offerReviewSubmit, async () => {
            ensureCurrent(draftGeneration);
            const generation = sessionGeneration, view = ++draftViewGeneration;
            const details = offerReviewInput.value.trim();
            if (!details) throw new Error("Enter offer terms.");
            const result = await api(`/api/applications/${application.id}/graph-review-preparations`,
              jsonPost({intent: "present_offer", offer_details: details, policy_question: graphQuestion.value}));
            ensureDraftView(generation, view); offerReviewForm.reset(); graphQuestion.value = "";
            draftPanel.replaceChildren(element("p", `Offer review ${result.id} started. Open saved reviews to continue preparation.`));
          });
        });
        card.append(offerReviewForm);
      }
      const feedback = element("div");
      card.append(button("Manage candidate feedback", () => manageFeedback(application, feedback)), feedback);
      const maskPanel = element("div");
      card.append(button("Review résumé identity mask", () => showResumeMask(application, maskPanel)), maskPanel);
      const fieldReviewPanel = element("div");
      card.append(button("Review structured résumé fields", () => showResumeFieldReview(application, fieldReviewPanel)), fieldReviewPanel);
      const label = element("label", "Select for HR comparison ");
      const checkbox = element("input"); checkbox.type = "checkbox";
      label.append(checkbox); card.append(label); compareSelection.push({ id: application.id, checkbox });
      if (["submitted", "advanced", "offered"].includes(application.status)) {
        const rejectionForm = element("form");
        const reasonLabel = element("label", "Reason for rejection ");
        const reason = element("textarea");
        reason.required = true; reason.maxLength = 2000;
        reasonLabel.append(reason);
        const reject = element("button", "Reject application");
        reject.type = "submit";
        rejectionForm.append(reasonLabel,
          element("p", "Rejecting cancels future interviews and withdraws any pending offer. It does not send a cancellation email; notify the recipient separately."), reject);
        rejectionForm.addEventListener("submit", (event) => {
          event.preventDefault();
          action(event.submitter, async () => {
            const generation = sessionGeneration;
            const note = reason.value.trim();
            if (!note) throw new Error("Enter a reason for rejection.");
            if (note.length > 1000) throw new Error("The rejection reason is too long.");
            const reviewReference = await reviewDecisionReference(application.id);
            ensureCurrent(generation);
            if (!reviewReference) return;
            const result = await api(`/api/applications/${application.id}/decision`, jsonPost({ decision: "reject", note, review_reference: reviewReference }));
            ensureCurrent(generation); reason.value = ""; await refresh(); ensureCurrent(generation);
            message(result.confirmation_email_sent ? "Application rejected. A prior confirmation email was sent; no cancellation email was sent. Notify the recipient separately." : "Application rejected by HR. No cancellation email was sent.");
          });
        });
        card.append(rejectionForm);
      }
      if (application.status === "advanced") {
        const reservationForm = element("form");
        const startLabel = element("label", "Reserved start "), start = element("input");
        const endLabel = element("label", "Reserved end "), end = element("input");
        const interviewerLabel = element("label", "Interviewer "), interviewer = element("input");
        start.type = end.type = "datetime-local"; start.required = end.required = interviewer.required = true;
        interviewer.maxLength = 120;
        startLabel.append(start); endLabel.append(end); interviewerLabel.append(interviewer);
        const reserve = element("button", "Reserve slot for this candidate"); reserve.type = "submit";
        const reservations = element("div");
        reservationForm.append(startLabel, endLabel, interviewerLabel, reserve);
        reservationForm.addEventListener("submit", (event) => {
          event.preventDefault();
          action(event.submitter, async () => {
            const generation = sessionGeneration;
            const from = new Date(start.value), to = new Date(end.value);
            if (Number.isNaN(from.valueOf()) || Number.isNaN(to.valueOf())) throw new Error("Enter valid slot times.");
            await api(`/api/applications/${application.id}/private-slots`, jsonPost({start_at: from.toISOString(), end_at: to.toISOString(), interviewer: interviewer.value}));
            ensureCurrent(generation); reservationForm.reset(); await showPrivateSlots(application, reservations);
            ensureCurrent(generation); message("Slot reserved locally for this candidate.");
          });
        });
        card.append(reservationForm, button("View reserved slots", () => showPrivateSlots(application, reservations)), reservations);
        const offerForm = element("form");
        const label = element("label", "Offer details ");
        const input = element("textarea");
        input.required = true; input.maxLength = 4000;
        label.append(input);
        const submit = element("button", "Present offer");
        submit.type = "submit";
        offerForm.append(label, submit);
        offerForm.addEventListener("submit", (event) => {
          event.preventDefault();
          action(event.submitter, async () => {
            const current = sessionGeneration;
            await api(`/api/applications/${application.id}/offers`, jsonPost({ details: input.value }));
            ensureCurrent(current); input.value = ""; await refresh(); ensureCurrent(current); message("Offer presented locally.");
          });
        });
        card.append(offerForm);
      }
      const details = element("details"); details.append(element("summary", "Review CV and provisional screening"));
      details.append(element("h4", "Extracted CV"), element("pre", application.resume_text));
      details.append(element("h4", "Provisional screening"), element("pre", application.score ? JSON.stringify(application.score, null, 2) : "Not screened"));
      card.append(details);
      const structuredResume = element("div");
      const history = element("div");
      setupScreeningHistory(history, application.id);
      card.append(history);
      card.append(button("View structured CV sections", async () => {
        const generation = sessionGeneration;
        const result = await api(`/api/applications/${application.id}/resume/structured`);
        ensureCurrent(generation);
        const content = [element("p", result.notice),
          element("p", `Mask review: ${result.mask_review_status}; source revision ${result.source_revision}, mask revision ${result.mask_revision}. Reload after any source or mask change.`),
          element("p", "Identity masking is partial. Review the source manually; extracted text may omit or misorder content.")];
        const skills = result.skill_candidates;
        if (skills && Array.isArray(skills.items)) {
          const group = element("section");
          group.append(element("h4", "Individual skills-section mentions"),
            element("p", "These are unverified mentions from the current partially masked source, not proof of skill. Review the CV and select supporting evidence in the rubric."));
          for (const item of skills.items) group.append(rawElement("p", `${item.text} — source characters ${item.start}–${item.end}`));
          if (!skills.items.length) group.append(element("p", "No unambiguous skills mentions were extracted; inspect the CV manually."));
          if (skills.truncated || skills.skipped_lines_or_fragments) group.append(element("p", "Some content was skipped or omitted as ambiguous or over the extraction limit; inspect the source manually."));
          content.push(group);
        }
        const labels = {skills: "Skills", experience: "Experience", education: "Education", projects: "Projects", languages: "Languages"};
        for (const [key, label] of Object.entries(labels)) {
          const section = result.sections?.[key];
          content.push(element("h4", label));
          if (!section?.items?.length) {
            content.push(element("p", "Unknown from the recognized headings and extracted text."));
            continue;
          }
          for (const item of section.items) content.push(rawElement("p", `${item.text} — source characters ${item.start}–${item.end}`));
          if (section.truncated) content.push(element("p", "Some section content was shortened or omitted by the extraction limit."));
        }
        structuredResume.replaceChildren(...content);
      }), structuredResume);
      const guide = element("div");
      card.append(button("Show suggested interview questions", async () => {
        const generation = sessionGeneration;
        guide.replaceChildren();
        const result = await api(`/api/applications/${application.id}/interview-guide`);
        ensureCurrent(generation);
        const content = [element("p", result.notice)];
        for (const item of result.questions) {
          const block = element("section");
          block.append(element("h4", `${item.category}: ${item.criterion}`), element("p", item.question));
          block.append(element("p", item.reviewed
            ? `Reviewed category evidence offsets: ${item.evidence_offsets.start}–${item.evidence_offsets.end} in the masked CV.`
            : "No reviewed evidence for this category."));
          content.push(block);
        }
        if (result.omitted_count) content.push(element("p", `${result.omitted_count} criteria were omitted by the safety or size filter.`));
        if (!result.questions.length) content.push(element("p", "No suggested questions are available."));
        guide.replaceChildren(...content);
      }), guide);
      if (application.status === "submitted") {
        const rubric = element("div");
        card.append(button("Review weighted rubric", () => showRubric(application, rubric)), rubric);
        card.append(button("Run provisional screening", async () => {
          const generation = sessionGeneration;
          await api(`/api/applications/${application.id}/screen`, { method: "POST" });
          ensureCurrent(generation); await refresh(); ensureCurrent(generation); message("Screening recorded for HR review.");
        }));
        if (application.score) card.append(button("Advance to scheduling", async () => {
          const generation = sessionGeneration;
          const reviewReference = await reviewDecisionReference(application.id);
          ensureCurrent(generation);
          if (!reviewReference) return;
          await api(`/api/applications/${application.id}/decision`, jsonPost({ decision: "advance", review_reference: reviewReference }));
          ensureCurrent(generation); await refresh(); ensureCurrent(generation); message("Application advanced by HR.");
        }));
      }
    }
    target.append(card);
  }
}

function googleCalendarControls(interview) {
  const panel = element("div");
  const details = element("div");
  const endpoint = `/api/google/interviews/${encodeURIComponent(interview.id)}/calendar`;
  let revision = 0;

  function showDelivery(delivery) {
    const rows = [element("p", `Google Calendar state: ${delivery.state}`),
      element("p", `Event ID: ${delivery.event_id}`),
      element("p", `Start: ${delivery.start_at}`), element("p", `End: ${delivery.end_at}`)];
    if (delivery.context_changed) rows.push(element("p", "The interview context changed during delivery. Review the event and interview."));
    if (["sending", "uncertain", "removing", "removal_uncertain"].includes(delivery.state)) {
      rows.push(element("p", "The provider outcome is unresolved. Check the calendar and contact an administrator; do not assume the event was created or removed."));
    }
    if (delivery.state === "rejected") rows.push(element("p", "The attempt was rejected. This delivery cannot be retried here."));
    if (delivery.state === "removed") rows.push(element("p", "The event was removed. The local interview is still scheduled unless separately cancelled."));
    const request = (suffix, verb) => async () => {
      const generation = sessionGeneration;
      const reviewed = `${verb} Google Calendar event ${delivery.event_id}?\nStart: ${delivery.start_at}\nEnd: ${delivery.end_at}\nThis does not send an email or cancel the local interview.`;
      if (!window.confirm(reviewed)) return;
      ensureCurrent(generation);
      const view = ++revision;
      // A network failure may follow an accepted provider action. Hide action
      // buttons until HR explicitly reloads the authoritative delivery state.
      details.replaceChildren(element("p", "Request in progress. If it fails, check the delivery status before taking further action."));
      try {
        const updated = await api(`${endpoint}/${suffix}`, jsonPost({ confirmed: true, event_id: delivery.event_id }));
        ensureCurrent(generation);
        if (view === revision) showDelivery(updated);
      } catch (error) {
        if (generation === sessionGeneration && view === revision) {
          details.replaceChildren(element("p", "The request failed or its result is unknown. Check Google Calendar status before taking further action."));
        }
        throw error;
      }
    };
    if (delivery.state === "pending") rows.push(button("Create Google Calendar event", request("send", "Create")));
    if (delivery.state === "confirmed") rows.push(button("Remove Google Calendar event", request("remove", "Remove")));
    if (["uncertain", "removal_uncertain"].includes(delivery.state)) {
      rows.push(element("p", "Inspection checks whether the exact private event exists; a missing event remains unresolved."));
      rows.push(button("Inspect uncertain Google Calendar event", request("reconcile", "Inspect")));
    }
    details.replaceChildren(...rows);
  }

  const load = (prepare) => async () => {
    const generation = sessionGeneration, view = ++revision;
    details.replaceChildren(element("p", prepare ? "Preparing calendar review…" : "Checking calendar status…"));
    try {
      const result = await api(endpoint, prepare ? jsonPost({ confirmed: true }) : {});
      ensureCurrent(generation);
      if (view === revision) showDelivery(result);
    } catch (error) {
      if (generation === sessionGeneration && view === revision) {
        details.replaceChildren(element("p", "Unable to load calendar status. Review the error and try checking the status again."));
      }
      throw error;
    }
  };
  panel.append(element("p", "Google Calendar: explicit HR review only. No invitations or emails are sent."));
  if (interview.status === "scheduled" && !interview.completed && new Date(interview.start_at) > new Date()) {
    panel.append(button("Prepare Google Calendar review", load(true)));
  }
  panel.append(button("Check Google Calendar status", load(false)), details);
  return panel;
}

function googleEmailControls(interview) {
  const panel = element("div"), details = element("div"), label = element("label", "Recipient email (verify independently) ");
  const recipient = element("input"); recipient.type = "email"; recipient.maxLength = 254;
  label.append(recipient);
  const endpoint = `/api/google/interviews/${encodeURIComponent(interview.id)}/email`;
  let revision = 0;
  async function investigate(delivery) {
    const generation = sessionGeneration, view = ++revision;
    async function render() {
      const result = await api(`${endpoint}/investigation`);
      ensureCurrent(generation);
      if (view !== revision) return;
      if (result.delivery_id !== delivery.id || result.generation !== delivery.generation || result.state !== delivery.state) {
        details.replaceChildren(element("p", "Delivery state changed. Check email status again."));
        return;
      }
      const rows = [element("p", `Investigation for delivery ${result.delivery_id}, generation ${result.generation}, state ${result.state}.`),
        element("p", "These are unverified operator reports. They do not establish delivery, release the cancellation block, or permit retry."),
        element("p", "Check the appropriate mailbox and contact an administrator. A sending worker may still be active.")];
      const labels = {
        investigating: "Investigation started",
        reported_message_found: "Operator reports finding a message",
        reported_message_not_found: "Operator reports finding no message",
        escalated: "Escalation recorded"
      };
      for (const event of result.events) rows.push(element("p", `${event.created_at} · ${labels[event.observation] || "Unknown report"} · HR ${event.actor_id} · ${event.observed_state}`));
      for (const [observation, label] of Object.entries(labels)) rows.push(button(`Record: ${label}`, async () => {
        ensureCurrent(generation);
        if (!window.confirm(`Record "${label}" as an unverified operator report? This does not change delivery status or permit retry.`)) return;
        ensureCurrent(generation);
        await api(`${endpoint}/investigation`, jsonPost({confirmed:true,delivery_id:delivery.id,
          expected_generation:delivery.generation,expected_state:delivery.state,observation}));
        ensureCurrent(generation);
        if (view === revision) await render();
      }));
      details.replaceChildren(...rows);
    }
    await render();
  }
  function show(delivery) {
    const rows = [element("p", `Email state: ${delivery.state}`),
      element("p", `Recipient (unverified): ${delivery.recipient}`),
      element("p", `Start: ${delivery.start_at}`), element("p", `End: ${delivery.end_at}`),
      element("p", `Subject: ${delivery.subject}`), element("pre", delivery.body)];
    if (delivery.attempts?.length) {
      rows.push(element("p", "Email attempts:"));
      for (const attempt of delivery.attempts) {
        rows.push(element("p", `#${attempt.id} · ${attempt.state} · ${attempt.created_at}`));
      }
    }
    if (delivery.context_changed) rows.push(element("p", "The interview context changed during delivery. Review the interview and message."));
    if (["sending", "uncertain"].includes(delivery.state)) {
      rows.push(element("p", "Check the authorized Gmail account outside this app before recording the outcome. The HR attestation is not provider proof."));
      const attempt = delivery.last_attempt;
      for (const [outcome, label] of [["sent", "Record verified sent"], ["not_sent", "Record verified not sent"]]) {
        rows.push(button(label, async () => {
          if (!attempt) return;
          const generation = sessionGeneration;
          if (!window.confirm(`Check the authorized Gmail account before recording the outcome.\n\nAttempt #${attempt.id}: ${outcome === "sent" ? "Sent" : "Not sent"}. This is an HR attestation, not provider proof.`)) return;
          ensureCurrent(generation);
          const view = ++revision;
          try {
            await api(`/api/google/email-attempts/${encodeURIComponent(attempt.id)}/resolve`,
              jsonPost({confirmed:true, outcome}));
            const updated = await api(endpoint);
            ensureCurrent(generation);
            if (view === revision) show(updated);
          } catch (error) {
            if (generation === sessionGeneration && view === revision) details.replaceChildren(element("p", "Unable to record verification. Check the current email status."));
            throw error;
          }
        }));
      }
      rows.push(element("p", "An active send cannot be resolved concurrently; if this remains unresolved after the request ends, check Gmail and record the verified result."));
      rows.push(button("Open delivery investigation", () => investigate(delivery)));
    }
    if (delivery.state === "rejected" && delivery.last_attempt?.state !== "verified_not_sent") rows.push(element("p", "The attempt was rejected. You may review and revise this draft before a new send attempt."));
    if (delivery.last_attempt?.state === "verified_not_sent") rows.push(element("p", "HR verified that the previous attempt was not sent. Review and revise the draft before trying again."));
    if (delivery.last_attempt?.state === "verified_sent") rows.push(element("p", "HR recorded that the message was sent after checking Gmail."));
    if (delivery.state === "confirmed") rows.push(element("p", "Confirmation sent. Cancelling the interview will not send a cancellation email."));
    if (delivery.state === "pending") rows.push(button("Send reviewed Gmail confirmation", async () => {
      const generation = sessionGeneration;
      const text = `Send this email to ${delivery.recipient}?\nRecipient is unverified; the sender account is not bound to this draft.\nStart: ${delivery.start_at}\nEnd: ${delivery.end_at}\nSubject: ${delivery.subject}\n\n${delivery.body}`;
      if (!window.confirm(text)) return;
      ensureCurrent(generation);
      const view = ++revision;
      details.replaceChildren(element("p", "Sending. If the result is unknown, check status before doing anything else."));
      try {
        const result = await api(`${endpoint}/send`, jsonPost({confirmed:true,delivery_id:delivery.id,recipient:delivery.recipient,generation:delivery.generation}));
        ensureCurrent(generation);
        if (view === revision) show(result);
      } catch (error) {
        if (generation === sessionGeneration && view === revision) details.replaceChildren(element("p", "The send failed or its result is unknown. Check email status; do not retry blindly."));
        throw error;
      }
    }));
    if (["pending", "rejected"].includes(delivery.state)) {
      const reviseLabel = element("label", "Correct recipient (verify independently) ");
      const revisedRecipient = element("input"); revisedRecipient.type = "email"; revisedRecipient.maxLength = 254;
      revisedRecipient.value = delivery.recipient; reviseLabel.append(revisedRecipient);
      rows.push(reviseLabel, button("Revise Gmail confirmation draft", async () => {
        const generation = sessionGeneration;
        if (!window.confirm(`Revise this ${delivery.state} draft for ${revisedRecipient.value}? No email will be sent. Verify the recipient independently.`)) return;
        ensureCurrent(generation);
        const view = ++revision;
        details.replaceChildren(element("p", "Revising draft…"));
        try {
          const result = await api(`${endpoint}/revise`, jsonPost({confirmed:true,delivery_id:delivery.id,
            expected_generation:delivery.generation,recipient:revisedRecipient.value}));
          ensureCurrent(generation);
          if (view === revision) show(result);
        } catch (error) {
          if (generation === sessionGeneration && view === revision) details.replaceChildren(element("p", "Unable to revise draft. Check email status before trying again."));
          throw error;
        }
      }));
    }
    details.replaceChildren(...rows);
  }
  async function load(prepare) {
    const generation = sessionGeneration;
    if (prepare && !window.confirm(`Prepare an email for ${recipient.value}? Verify the recipient independently; it is not linked to the candidate account.`)) return;
    ensureCurrent(generation);
    const view = ++revision;
    details.replaceChildren(element("p", prepare ? "Preparing email review…" : "Checking email status…"));
    try {
      const result = await api(endpoint, prepare ? jsonPost({confirmed:true,recipient:recipient.value}) : {});
      ensureCurrent(generation);
      if (view === revision) { recipient.value = ""; show(result); }
    } catch (error) {
      if (generation === sessionGeneration && view === revision) details.replaceChildren(element("p", "Unable to load email status. Review the error and check status again."));
      throw error;
    }
  }
  panel.append(element("p", "Gmail: the recipient is unverified and the sender account is not bound to this draft. Verify both independently. Synthetic data only."));
  if (interview.status === "scheduled" && !interview.completed && new Date(interview.start_at) > new Date()) {
    panel.append(label, button("Prepare Gmail confirmation review", () => load(true)));
  }
  panel.append(button("Check Gmail confirmation status", () => load(false)), details);
  return panel;
}

function cancellationEmailControls(interview) {
  const panel = element("div"), details = element("div");
  const endpoint = `/api/google/interviews/${encodeURIComponent(interview.id)}/cancellation-email`;
  let revision = 0;
  function show(data) {
    const translate = (value) => window.TawzeefAI18n?.translate(value) || value;
    const rows = [element("p", `${translate("Cancellation email state:")} ${data.state ? localizedStatus(data.state) : translate("Not sent")}`),
      element("p", `${translate("Original recipient (unverified):")} ${data.recipient}`),
      element("p", `${translate("Start:")} ${data.start_at}`), element("p", `${translate("End:")} ${data.end_at}`),
      element("p", `${translate("Subject:")} ${data.subject}`), element("pre", data.body), element("p", data.notice)];
    if (data.last_delivery) rows.push(element("p", `${translate("Most recent attempt:")} #${data.last_delivery.id}`));
    if (data.state === "sending" || data.state === "uncertain") {
      rows.push(element("p", translate("Check Gmail outside this app before recording the outcome. This attestation is not provider proof.")));
      for (const [outcome, label] of [["sent", translate("Record verified sent")], ["not_sent", translate("Record verified not sent")]]) {
        rows.push(button(label, async () => {
          const deliveryId = data.last_delivery?.id;
          if (!deliveryId) return;
          if (!window.confirm(`${translate("Check the authorized Gmail account before recording the outcome.")}\n\n${translate("Attempt")} #${deliveryId}: ${translate(outcome === "sent" ? "Sent" : "Not sent")}. ${translate("This attestation is not provider proof.")}`)) return;
          const generation = sessionGeneration;
          ensureCurrent(generation);
          const view = ++revision;
          try {
            await api(`/api/google/cancellation-emails/${encodeURIComponent(deliveryId)}/resolve`,
              jsonPost({confirmed:true, outcome}));
            const updated = await api(endpoint);
            ensureCurrent(generation);
            if (view === revision) show(updated);
          } catch (error) {
            if (generation === sessionGeneration && view === revision) details.replaceChildren(element("p", translate("Unable to record the verification. Check the current email status.")));
            throw error;
          }
        }));
      }
    }
    if (data.can_send) rows.push(button("Send reviewed cancellation email", async () => {
      const generation = sessionGeneration;
      if (!window.confirm(`Send this cancellation email to ${data.recipient}?\nThe recipient is unverified and the sender account may differ from the confirmation.\nStart: ${data.start_at}\nEnd: ${data.end_at}\nSubject: ${data.subject}\n\n${data.body}`)) return;
      ensureCurrent(generation);
      const view = ++revision;
      details.replaceChildren(element("p", "Sending. If the result is unknown, check the status; do not retry blindly."));
      try {
        const updated = await api(endpoint, jsonPost({confirmed:true, fingerprint:data.fingerprint}));
        ensureCurrent(generation);
        if (view === revision) show(updated);
      } catch (error) {
        if (generation === sessionGeneration && view === revision) details.replaceChildren(element("p", "The request failed or its result is unknown. Check the status before taking further action."));
        throw error;
      }
    }));
    details.replaceChildren(...rows);
  }
  panel.append(button("Review cancellation email", async () => {
    const generation = sessionGeneration, view = ++revision;
    details.replaceChildren(element("p", "Loading cancellation email…"));
    const data = await api(endpoint);
    ensureCurrent(generation);
    if (view === revision) show(data);
  }), details);
  return panel;
}

function renderInterviews(interviews) {
  currentInterviews = interviews;
  const target = $("interviews"); target.replaceChildren();
  if (!interviews.length) target.append(element("p", "No interviews yet."));
  for (const interview of interviews) {
    const card = element("article");
    card.append(element("p", `Application ${interview.application_id}: ${date(interview.start_at)} - ${date(interview.end_at)} | ${interview.interviewer}`));
    card.append(element("p", `${window.TawzeefAI18n?.translate("Status:") || "Status:"} ${localizedStatus(interview.completed ? "completed" : interview.status)}`));
    if (user.role === "hr") {
      card.append(googleCalendarControls(interview), googleEmailControls(interview));
      if (interview.status === "cancelled") card.append(cancellationEmailControls(interview));
    }
    if (interview.status === "scheduled") {
      const calendar = element("a", "Download calendar file");
      calendar.href = `/api/interviews/${encodeURIComponent(interview.id)}/calendar`;
      calendar.download = `interview-${interview.id}.ics`;
      card.append(calendar, element("p", "A saved calendar file does not update if the interview changes or is cancelled."));
    }
    if (interview.status === "scheduled" && !interview.completed && new Date(interview.start_at) > new Date()) {
      const suffix = user.role === "hr" ? "cancel" : "candidate-cancel";
      card.append(button("Cancel interview", async () => {
        if (!window.confirm("Cancel this interview locally? No cancellation email will be sent. Contact the other party separately.")) return;
        const generation = sessionGeneration;
        const result = await api(`/api/interviews/${interview.id}/${suffix}`, { method: "POST" });
        ensureCurrent(generation); await refresh(); ensureCurrent(generation);
        message(result.confirmation_email_sent ? "Interview cancelled locally. A prior confirmation email was sent; no cancellation email was sent. Contact the other party." : "Interview cancelled locally. No cancellation email was sent.");
      }));
    }
    if (user.role === "hr" && interview.status === "scheduled" && !interview.completed && new Date(interview.end_at) <= new Date()) {
      card.append(button("Confirm interview took place", async () => {
        const generation = sessionGeneration;
        await api(`/api/interviews/${interview.id}/complete`, { method: "POST" });
        ensureCurrent(generation); await refresh(); ensureCurrent(generation); message("Interview completion recorded.");
      }));
    }
    target.append(card);
  }
}

document.addEventListener("tawzeefai-language-changed", () => {
  if (user) renderInterviews(currentInterviews);
});

async function loadNotices(append = false) {
  const generation = sessionGeneration;
  const base = user.role === "hr" ? "/api/hr/interview-cancellations" : "/api/candidate/interview-cancellations";
  const query = append && noticeCursor ? `?before=${noticeCursor}` : "";
  const data = await api(base + query);
  ensureCurrent(generation);
  const target = $("notices");
  if (!append) target.replaceChildren();
  if (!append && !data.items.length) target.append(element("p", "No cancellation notices."));
  for (const item of data.items) {
    const card = element("article");
    card.append(element("p", `Application ${item.application_id}, interview ${date(item.start_at)}: ${item.is_read ? "Read" : "Unread"}`));
    if (!item.is_read) card.append(button("Mark read", async () => {
      const generation = sessionGeneration;
      await api(`${base}/${item.id}/read`, { method: "POST" });
      ensureCurrent(generation); await loadNotices(); ensureCurrent(generation); message("Notice marked read.");
    }));
    target.append(card);
  }
  noticeCursor = data.next_before;
  $("more-notices").hidden = !noticeCursor;
}

async function loadSubmissionNotices(append = false) {
  const generation = sessionGeneration;
  const query = append && submissionCursor ? `?before=${submissionCursor}` : "";
  const data = await api(`/api/hr/notifications${query}`);
  ensureCurrent(generation);
  const target = $("submission-notices");
  if (!append) target.replaceChildren();
  if (!append && data.notice) target.append(element("p", data.notice));
  if (!append && !data.items.length) target.append(element("p", "No new application notices."));
  for (const item of data.items) {
    const card = element("article");
    const summary = element("p");
    summary.append(element("span", `Application ${item.application_id}, job ${item.current_job_id}`),
      element("span", " ("), element("span", item.current_status),
      element("span", "): "), element("span", item.is_read ? "Read" : "Unread"));
    card.append(summary);
    if (!item.is_read) card.append(button("Mark read", async () => {
      const current = sessionGeneration;
      await api(`/api/hr/notifications/${item.id}/read`, {method: "POST"});
      ensureCurrent(current); await loadSubmissionNotices(); ensureCurrent(current); message("Notice marked read.");
    }));
    target.append(card);
  }
  submissionCursor = data.next_before;
  $("more-submissions").hidden = !submissionCursor;
}

async function loadWithdrawalNotices(append = false) {
  const generation = sessionGeneration;
  const query = append && withdrawalCursor ? `?before=${withdrawalCursor}` : "";
  const data = await api(`/api/hr/application-withdrawals${query}`); ensureCurrent(generation);
  const target = $("withdrawal-notices");
  if (!append) target.replaceChildren();
  if (!append && !data.items.length) target.append(element("p", "No application withdrawals."));
  for (const item of data.items) {
    const card = element("article");
    card.append(element("p", `Application ${item.application_id}: ${item.is_read ? "Read" : "Unread"}`));
    if (!item.is_read) card.append(button("Mark read", async () => {
      const current = sessionGeneration;
      await api(`/api/hr/application-withdrawals/${item.id}/read`, {method: "POST"});
      ensureCurrent(current); await loadWithdrawalNotices(); ensureCurrent(current); message("Notice marked read.");
    }));
    target.append(card);
  }
  withdrawalCursor = data.next_before; $("more-withdrawals").hidden = !withdrawalCursor;
}

async function refresh() {
  const generation = sessionGeneration;
  const [jobs, applications, interviews] = await Promise.all([api("/api/jobs"), api("/api/applications"), api("/api/interviews")]);
  ensureCurrent(generation);
  const select = $("job"); select.replaceChildren();
  for (const job of jobs) { const option = rawElement("option", job.title); option.value = job.id; select.append(option); }
  renderApplications(applications, jobs);
  renderConversationApplications(user.role === 'candidate' ? applications : []);
  syncConversationMode(); renderInterviews(interviews); await loadNotices();
}

async function loadAdminUsers() {
  const generation = sessionGeneration;
  const users = await api('/api/admin/users'); ensureCurrent(generation);
  const rows = [];
  for (const account of users) {
    const card = element('article');
    card.append(rawElement('h3', account.display_name + ' (' + account.username + ')'));
    const role = element('select');
    for (const value of ['candidate', 'employee', 'hr']) {
      const option = element('option', value); option.value = value; option.selected = account.role === value; role.append(option);
    }
    const roleLabel = element('label', 'Role '); roleLabel.append(role);
    const active = element('input'); active.type = 'checkbox'; active.checked = account.active;
    const activeLabel = element('label', 'Active '); activeLabel.append(active);
    const admin = element('input'); admin.type = 'checkbox'; admin.checked = account.is_admin;
    const adminLabel = element('label', 'Account administrator '); adminLabel.append(admin);
    const save = button('Save account changes', async () => {
      const changes = {};
      if (role.value !== account.role) changes.role = role.value;
      if (active.checked !== account.active) changes.active = active.checked;
      if (admin.checked !== account.is_admin) changes.is_admin = admin.checked;
      if (!Object.keys(changes).length) return;
      const current = sessionGeneration;
      if (!window.confirm('Save account changes for ' + account.username + '? This ends the account current sessions.')) return;
      await api('/api/admin/users/' + account.id, {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify(changes)});
      ensureCurrent(current);
      if (account.id === user.id) { signedOut(); message('Your account changed. Sign in again.'); return; }
      await loadAdminUsers(); ensureCurrent(current); message('Account updated.');
    });
    const reset = element('form'); reset.setAttribute('aria-label', 'Reset password for ' + account.username);
    const password = element('input'); password.type = 'password'; password.minLength = 12; password.maxLength = 256;
    password.autocomplete = 'new-password'; password.required = true;
    const passwordLabel = element('label', 'New password '); passwordLabel.append(password);
    const resetButton = element('button', 'Reset password'); resetButton.type = 'submit';
    reset.append(passwordLabel, resetButton);
    reset.addEventListener('submit', (event) => {
      event.preventDefault();
      action(resetButton, async () => {
        const current = sessionGeneration;
        if (!window.confirm('Reset the password for ' + account.username + '? This ends the account current sessions.')) return;
        await api('/api/admin/users/' + account.id + '/password', jsonPost({password:password.value})); ensureCurrent(current);
        password.value = '';
        if (account.id === user.id) { signedOut(); message('Your password changed. Sign in again.'); return; }
        message('Password reset.');
      });
    });
    card.append(roleLabel, activeLabel, adminLabel, save, reset); rows.push(card);
  }
  if (!rows.length) rows.push(element('p', 'No accounts found.'));
  $('admin-users').replaceChildren(...rows);
}

async function loadAdminAudit() {
  const generation = sessionGeneration;
  const events = await api('/api/admin/audit'); ensureCurrent(generation);
  const rows = events.map((event) => element('p', event.created_at + ' - ' + event.action + ' - user ' + event.target_id + ' - ' + JSON.stringify(event.details)));
  $('admin-audit').replaceChildren(...(rows.length ? rows : [element('p', 'No account changes recorded.')]));
}

async function loadRecruitmentAudit(append = false) {
  const generation = sessionGeneration;
  const view = append ? auditTimelineGeneration : ++auditTimelineGeneration;
  const query = new URLSearchParams();
  for (const [key, id] of [['application_id', 'audit-application-filter'],
    ['job_id', 'audit-job-filter'], ['action', 'audit-action-filter']]) {
    const value = $(id).value.trim();
    if (value) query.set(key, value);
  }
  const filterKey = query.toString();
  if (append && filterKey !== auditTimelineFilters) return loadRecruitmentAudit(false);
  if (append && auditTimelineCursor !== null) query.set('before', String(auditTimelineCursor));
  const panel = $('audit-timeline');
  if (!append) {
    auditTimelineFilters = filterKey; auditTimelineCursor = null;
    $('more-audit-timeline').hidden = true;
    panel.replaceChildren(element('p', 'Loading audit timeline…'));
  }
  const result = await api(`/api/audit/timeline?${query.toString()}`);
  ensureCurrent(generation);
  if (view !== auditTimelineGeneration) return;
  const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
  const events = (result.events || []).map((item) => {
    const row = element('article');
    row.append(element('p', translate(`#${item.id} · ${item.created_at} · ${item.action} · application ${item.application_id} · job ${item.job_id} · actor ${item.actor_id}`)));
    if (item.summary && Object.keys(item.summary).length) {
      row.append(element('p', translate(`Allowlisted summary: ${JSON.stringify(item.summary)}`)));
    }
    return row;
  });
  if (append) panel.append(...events); else panel.replaceChildren(...events);
  if (!append && !events.length) panel.append(element('p', 'No matching audit events.'));
  auditTimelineCursor = result.next_before;
  $('more-audit-timeline').hidden = auditTimelineCursor === null;
}

async function loadRubricAudit(append = false) {
  const generation = sessionGeneration;
  const view = append ? rubricAuditGeneration : ++rubricAuditGeneration;
  const query = new URLSearchParams();
  for (const [key, id] of [['application_id', 'audit-application-filter'], ['job_id', 'audit-job-filter']]) {
    const value = $(id).value.trim();
    if (value) query.set(key, value);
  }
  const filterKey = query.toString();
  if (append && filterKey !== rubricAuditFilters) return loadRubricAudit(false);
  if (append && rubricAuditCursor !== null) query.set('before', String(rubricAuditCursor));
  const panel = $('rubric-audit-timeline');
  if (!append) {
    rubricAuditFilters = filterKey; rubricAuditCursor = null;
    $('more-rubric-audit').hidden = true;
    panel.replaceChildren(element('p', window.TawzeefAI18n?.translate('Loading rubric audit…') || 'Loading rubric audit…'));
  }
  const result = await api(`/api/audit/rubric?${query.toString()}`);
  ensureCurrent(generation);
  if (view !== rubricAuditGeneration) return;
  const events = (result.events || []).map((item) => element('p',
    window.TawzeefAI18n?.translate(`Rubric audit: #${item.id} · ${item.created_at} · ${item.action} · application ${item.application_id ?? 'job-level'} · job ${item.job_id ?? '—'} · actor ${item.actor_id} · reference ${item.reference_id ?? '—'}`)
      || `Rubric audit: #${item.id} · ${item.created_at} · ${item.action} · application ${item.application_id ?? 'job-level'} · job ${item.job_id ?? '—'} · actor ${item.actor_id} · reference ${item.reference_id ?? '—'}`));
  if (append) panel.append(...events); else panel.replaceChildren(...events);
  if (!append && !events.length) panel.append(element('p', window.TawzeefAI18n?.translate('No rubric events recorded.') || 'No rubric events recorded.'));
  rubricAuditCursor = result.next_before;
  $('more-rubric-audit').hidden = rubricAuditCursor === null;
}

async function openWorkspace(account) {
  const generation = sessionGeneration;
  user = account;
  if (!["candidate", "employee", "hr"].includes(user.role)) {
    await api("/api/auth/logout", { method: "POST" }); ensureCurrent(generation); signedOut();
    throw new Error("This demo interface supports candidate and HR accounts only.");
  }
  $("login-panel").hidden = true; $("workspace").hidden = false; $("logout").hidden = false;
  const adminAccess = await api('/api/admin/access'); ensureCurrent(generation);
  const canManageContent = user.role === "hr" || adminAccess.is_admin;
  $("admin-panel").hidden = !adminAccess.is_admin;
  $("candidate-upload").hidden = user.role !== "candidate"; $("hr-slots").hidden = user.role !== "hr";
  $("hr-dashboard").hidden = user.role !== "hr";
  $("hr-evaluation").hidden = user.role !== "hr";
  $("submission-notices-panel").hidden = user.role !== "hr";
  $("withdrawal-notices-panel").hidden = user.role !== "hr";
  $("hr-audit-panel").hidden = user.role !== "hr";
  $("hr-jobs").hidden = !canManageContent;
  $("knowledge-add").hidden = !canManageContent;
  $("knowledge-pdf").hidden = !canManageContent;
  $("knowledge-docx").hidden = !canManageContent;
  $("knowledge-management").hidden = !canManageContent;
  $("sample-policy-setting").hidden = user.role !== "hr";
  if (user.role === "hr") {
    const setting = await api('/api/knowledge/settings'); ensureCurrent(generation);
    $("include-sample-policies").checked = setting.include_sample_policies;
  }
  if (user.role !== "hr") {
    for (const select of [$("knowledge-collection"), $("knowledge-pdf-collection"), $("knowledge-docx-collection")]) {
      for (const option of select.options) if (option.value === "past_hire_patterns") option.disabled = true;
    }
  }
  for (const id of ["applications-panel", "interviews-panel", "notices-panel"]) $(id).hidden = user.role === "employee";
  $("welcome").textContent = `Welcome, ${user.display_name}`;
  $("role-description").textContent = user.role === "hr" ? "Review applications and manage interview slots." :
    user.role === "employee" ? "Search the documents available to employees." : "Apply and manage your interviews.";
  if (user.role !== "employee") await refresh();
}

$("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    sessionGeneration++;
    const generation = sessionGeneration;
    const account = await api("/api/auth/login", jsonPost({ username: $("username").value, password: $("password").value }));
    ensureCurrent(generation); $("password").value = ""; await openWorkspace(account); ensureCurrent(generation); message("Signed in.");
  });
});
$('admin-load').addEventListener('click', () => action($('admin-load'), loadAdminUsers));
$('admin-audit-load').addEventListener('click', () => action($('admin-audit-load'), loadAdminAudit));
$('admin-create-form').addEventListener('submit', (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration;
    await api('/api/admin/users', jsonPost({username:$('admin-new-username').value.trim(),
      display_name:$('admin-new-display-name').value.trim(), password:$('admin-new-password').value,
      role:$('admin-new-role').value, is_admin:$('admin-new-is-admin').checked}));
    ensureCurrent(generation); $('admin-create-form').reset(); await loadAdminUsers(); ensureCurrent(generation);
    message('Account created.');
  });
});
$("logout").addEventListener("click", () => action($("logout"), async () => { const generation = ++sessionGeneration; await api("/api/auth/logout", { method: "POST" }); ensureCurrent(generation); signedOut(); message("Signed out."); }));
$("refresh").addEventListener("click", () => action($("refresh"), async () => { const generation = sessionGeneration; if (user.role !== "employee") await refresh(); ensureCurrent(generation); message("Refreshed."); }));
$("knowledge-form").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration;
    const generate = event.submitter?.value === 'generate';
    if (generate && !window.confirm('Send this question and matching excerpts to Groq for an AI-generated answer? Use synthetic data only.')) return;
    const result = await api('/api/knowledge/answer', jsonPost({question: $("knowledge-question").value,
      collection: $("knowledge-collection-filter").value || null, job_id: $("knowledge-job-filter").value.trim() || null, section: $("knowledge-section-filter").value.trim() || null,
      experimental_hybrid: event.submitter?.value === 'hybrid', generate_answer: generate}));
    ensureCurrent(generation);
    const nodes = [element('p', result.notice)];
    if (result.answer) nodes.push(element('p', result.answer));
    if (!result.sources.length) nodes.push(element('p', result.suggestions?.length ?
      'No lexical match found. Contact HR for an answer.' : 'No relevant source found. Contact HR.'));
    for (const source of result.sources) {
      const item = element('article');
      item.append(element('h3', `${source.id ? `[${source.id}] ` : ''}${source.title}${source.collection ? ` - ${source.collection}` : ''}${source.page ? ` - page ${source.page}` : ''}${source.job_id ? ` - job ${source.job_id}` : ''}${source.section ? ` - ${source.section}` : ''}`), element('pre', source.text));
      nodes.push(item);
    }
    if (result.suggestions?.length) nodes.push(element('p', 'Unverified semantic leads: review the sources; they may not answer the question.'));
    for (const source of result.suggestions || []) {
      const item = element('article');
      item.append(element('h3', `${source.title}${source.collection ? ` - ${source.collection}` : ''}${source.page ? ` - page ${source.page}` : ''}${source.job_id ? ` - job ${source.job_id}` : ''}${source.section ? ` - ${source.section}` : ''}`), element('pre', source.text));
      nodes.push(item);
    }
    $("knowledge-results").replaceChildren(...nodes);
  });
});
function showConversationTurns(items) {
  const turns = [];
  for (const item of items) {
    const block = element('article');
    block.append(element('h4', `Question: ${item.question}`));
    if (item.collection_filter) block.append(element('p', `Collection: ${item.collection_filter}`));
    if (item.mode === 'source_unavailable') block.append(element('p', 'A saved source is no longer available.'));
    else if (item.mode === 'abstain') block.append(element('p', 'No supporting excerpt found.'));
    if (item.mode === 'application_status') {
      block.append(element('p', 'Current application stage: ' + localizedStatus(item.stage)));
      if (item.notice) block.append(element('p', item.notice));
      turns.push(block);
      continue;
    }
    if (item.mode === 'status_unavailable') {
      block.append(element('p', item.answer));
      turns.push(block);
      continue;
    }
    if (item.mode === 'groq' && item.answer) {
      block.append(element('p', 'Generated answer: verify each claim against its source.'), element('p', item.answer));
    }
    for (const source of item.sources || []) {
      block.append(element('h4', `${source.title}${source.collection ? ` - ${source.collection}` : ''}${source.page ? ` - page ${source.page}` : ''}${source.job_id ? ` - job ${source.job_id}` : ''}${source.section ? ` - ${source.section}` : ''}`), element('pre', source.text));
    }
    if (item.suggestions_unavailable) block.append(element('p', 'A saved semantic suggestion is no longer available.'));
    if (item.suggestions?.length) block.append(element('p', 'Unverified semantic suggestions; these are not supporting evidence.'));
    for (const source of item.suggestions || []) {
      block.append(element('h4', `${source.title}${source.collection ? ` - ${source.collection}` : ''}${source.page ? ` - page ${source.page}` : ''}${source.job_id ? ` - job ${source.job_id}` : ''}${source.section ? ` - ${source.section}` : ''}`), element('pre', source.text));
    }
    turns.push(block);
  }
  $("conversation-turns").replaceChildren(...turns);
}
async function selectConversation(id) {
  const session = sessionGeneration, view = ++conversationGeneration;
  conversationId = null; $("conversation-form").hidden = true;
  $("conversation-delete").hidden = true;
  $("conversation-form").reset(); $("conversation-turns").replaceChildren();
  $("conversation-current").textContent = 'Loading conversation...';
  const result = await api(`/api/knowledge/conversations/${id}/turns`);
  ensureCurrent(session); if (view !== conversationGeneration) return;
  conversationId = id; $("conversation-current").textContent = `Conversation ${id}`;
  $("conversation-delete").hidden = false;
  $("conversation-form").hidden = false; syncConversationMode(); showConversationTurns(result.items);
}
function syncConversationMode() {
  const mode = $('conversation-mode');
  const statusOption = mode.querySelector('option[value="application_status"]');
  statusOption.disabled = user?.role !== 'candidate';
  if (statusOption.disabled && mode.value === 'application_status') mode.value = 'knowledge';
  const isStatus = mode.value === 'application_status';
  $('conversation-application').required = isStatus;
  $('conversation-application-label').hidden = !isStatus;
  $('conversation-knowledge-filters').hidden = isStatus;
  $('conversation-hybrid-label').hidden = isStatus;
  $('conversation-generate').hidden = isStatus;
}
function renderConversationApplications(applications) {
  const select = $('conversation-application');
  select.replaceChildren();
  for (const application of applications) {
    const option = rawElement('option', 'Application ' + application.id + ' - ' + localizedStatus(application.status));
    option.value = application.id;
    select.append(option);
  }
  if (!applications.length) {
    const option = rawElement('option', 'No applications available'); option.value = ''; option.disabled = true;
    select.append(option);
  }
}
$('conversation-mode').addEventListener('change', syncConversationMode);
$("conversation-new").addEventListener('click', () => action($("conversation-new"), async () => {
  const session = sessionGeneration, view = ++conversationGeneration;
  conversationId = null; $("conversation-form").hidden = true;
  $("conversation-delete").hidden = true;
  $("conversation-form").reset(); $("conversation-turns").replaceChildren();
  $("conversation-current").textContent = 'Creating conversation...';
  const result = await api('/api/knowledge/conversations', {method: 'POST'});
  ensureCurrent(session); if (view !== conversationGeneration) return;
  conversationId = result.id; $("conversation-current").textContent = `Conversation ${result.id}`;
  $("conversation-delete").hidden = false;
  $("conversation-form").hidden = false; syncConversationMode();
}));
$("conversation-delete").addEventListener('click', () => action($("conversation-delete"), async () => {
  const session = sessionGeneration, view = conversationGeneration, id = conversationId;
  if (id === null || !window.confirm('Delete this conversation and all its saved questions?')) return;
  await api(`/api/knowledge/conversations/${id}`, {method: 'DELETE'});
  ensureCurrent(session);
  if (view === conversationGeneration && id === conversationId) {
    conversationGeneration++; conversationId = null;
    $("conversation-form").reset(); $("conversation-form").hidden = true;
    $("conversation-delete").hidden = true; $("conversation-turns").replaceChildren();
    $("conversation-current").textContent = 'No conversation selected.';
  }
  $("conversation-list-results").replaceChildren();
  message('Conversation deleted.');
}));
$("conversation-list").addEventListener('click', () => action($("conversation-list"), async () => {
  const session = sessionGeneration;
  const result = await api('/api/knowledge/conversations'); ensureCurrent(session);
  const rows = result.items.map(item => button(`Conversation ${item.id}`, () => selectConversation(item.id)));
  $("conversation-list-results").replaceChildren(...(rows.length ? rows : [element('p', 'No saved conversations.')]));
}));
$("conversation-form").addEventListener('submit', event => {
  event.preventDefault();
  action(event.submitter, async () => {
    const session = sessionGeneration, view = conversationGeneration, id = conversationId;
    if (id === null) throw new Error('Select a conversation first.');
    const mode = $('conversation-mode').value;
    if (mode === 'application_status') {
      const applicationId = Number($('conversation-application').value);
      if (!Number.isSafeInteger(applicationId) || applicationId < 1) throw new Error('Select one of your applications.');
      const saved = await api('/api/knowledge/conversations/' + id + '/turns', jsonPost({
        question: $('conversation-question').value, mode, application_id: applicationId,
      }));
      ensureCurrent(session); if (view !== conversationGeneration || id !== conversationId) return;
      $('conversation-form').reset(); syncConversationMode(); await selectConversation(id);
      ensureCurrent(session); if (conversationId === id) message(saved.notice);
      return;
    }
    const generate = event.submitter?.value === 'generate';
    if (generate && !window.confirm('Send this question, the previous question in this conversation, and authorized excerpts to Groq? Use synthetic data only.')) return;
    const saved = await api(`/api/knowledge/conversations/${id}/turns`, jsonPost({question: $("conversation-question").value, collection: $("conversation-collection-filter").value || null, job_id: $("conversation-job-filter").value.trim() || null, section: $("conversation-section-filter").value.trim() || null, generate_answer: generate, experimental_hybrid: $("conversation-hybrid").checked === true}));
    ensureCurrent(session); if (view !== conversationGeneration || id !== conversationId) return;
    $("conversation-form").reset(); await selectConversation(id);
    ensureCurrent(session); if (conversationId === id) message(saved.notice);
  });
});
$("knowledge-add").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration, page = $("knowledge-page").value;
    await api('/api/knowledge/documents/text', jsonPost({title: $("knowledge-title").value, text: $("knowledge-text").value,
      audience: $("knowledge-audience").value, collection: $("knowledge-collection").value, page: page ? Number(page) : null,
      job_id: $("knowledge-job-id").value.trim() || null, section: $("knowledge-section").value.trim() || null}));
    ensureCurrent(generation); $("knowledge-add").reset(); message('Synthetic document added.');
  });
});
$("knowledge-docx").addEventListener("submit", event => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration, file = $("knowledge-docx-file").files[0];
    if (!file) throw new Error('Select a DOCX file first.');
    const params = new URLSearchParams({filename: file.name, title: $("knowledge-docx-title").value,
      audience: $("knowledge-docx-audience").value, collection: $("knowledge-docx-collection").value});
    if ($("knowledge-docx-job").value.trim()) params.set('job_id', $("knowledge-docx-job").value.trim());
    const result = await api(`/api/knowledge/documents?${params}`, {method: 'POST', body: file});
    ensureCurrent(generation); $("knowledge-docx").reset();
    message(`Imported ${result.segments} DOCX text segments.`);
  });
});
$("knowledge-pdf-file").addEventListener('change', () => {
  pdfReview = null; $("knowledge-pdf-preview").replaceChildren(); $("knowledge-pdf-import").disabled = true;
});
$("knowledge-pdf-preview-button").addEventListener('click', () => action($("knowledge-pdf-preview-button"), async () => {
  const generation = sessionGeneration, file = $("knowledge-pdf-file").files[0];
  if (!file) throw new Error('Select a PDF first.');
  pdfReview = null; $("knowledge-pdf-import").disabled = true; $("knowledge-pdf-preview").replaceChildren();
  const result = await api(`/api/knowledge/documents/pdf-preview?filename=${encodeURIComponent(file.name)}`, {method: 'POST', body: file});
  ensureCurrent(generation);
  if ($("knowledge-pdf-file").files[0] !== file) return;
  const container = $("knowledge-pdf-preview");
  for (const page of result.pages) {
    const group = element('fieldset'); group.append(element('legend', `Page ${page.page}`));
    page.lines.forEach((line, index) => {
      const row = element('div');
      if (line.trim() && line.trim().length <= 200 && !/[\x00-\x1f]/.test(line.trim())) {
        const input = document.createElement('input'); input.type = 'checkbox'; input.dataset.page = page.page; input.dataset.line = index;
        const label = element('label'); label.append(input, document.createTextNode(` ${line}`)); row.append(label);
      } else row.textContent = line;
      group.append(row);
    });
    container.append(group);
  }
  pdfReview = {file, digest: result.digest}; $("knowledge-pdf-import").disabled = false;
}));
$("knowledge-pdf").addEventListener('submit', event => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration, review = pdfReview;
    if (!review || $("knowledge-pdf-file").files[0] !== review.file) throw new Error('Preview the PDF first.');
    const marks = [...$("knowledge-pdf-preview").querySelectorAll('input:checked')].map(input => ({page: Number(input.dataset.page), line: Number(input.dataset.line)}));
    const params = new URLSearchParams({filename: review.file.name, title: $("knowledge-pdf-title").value, audience: $("knowledge-pdf-audience").value,
      collection: $("knowledge-pdf-collection").value, digest: review.digest, marks: JSON.stringify(marks)});
    if ($("knowledge-pdf-job").value.trim()) params.set('job_id', $("knowledge-pdf-job").value.trim());
    const result = await api(`/api/knowledge/documents/pdf?${params}`, {method: 'POST', body: review.file});
    ensureCurrent(generation); pdfReview = null; $("knowledge-pdf").reset(); $("knowledge-pdf-preview").replaceChildren();
    $("knowledge-pdf-import").disabled = true; message(`Imported ${result.segments} reviewed text segments.`);
  }).finally(() => { if (!pdfReview) $("knowledge-pdf-import").disabled = true; });
});
async function loadKnowledgeDocuments() {
  const generation = sessionGeneration;
  const result = await api('/api/knowledge/documents');
  ensureCurrent(generation);
  const nodes = [];
  if (!result.items.length) nodes.push(element('p', 'No active documents.'));
  for (const document of result.items) {
    const row = element('p', `${document.title} - ${document.collection} - ${document.audience}${document.page ? ` - page ${document.page}` : ''}${document.job_id ? ` - job ${document.job_id}` : ''}${document.section ? ` - ${document.section}` : ''} `);
    row.append(button('Deactivate', async () => {
      ensureCurrent(generation);
      await api(`/api/knowledge/documents/${document.id}/deactivate`, {method: 'POST'});
      ensureCurrent(generation);
      await loadKnowledgeDocuments();
      ensureCurrent(generation);
      $("knowledge-results").replaceChildren();
      message('Document deactivated.');
    }));
    nodes.push(row);
  }
  $("knowledge-documents").replaceChildren(...nodes);
}
$("knowledge-list").addEventListener("click", () => action($("knowledge-list"), loadKnowledgeDocuments));
$("include-sample-policies").addEventListener("change", event => action(event.currentTarget, async () => {
  const generation = sessionGeneration;
  const result = await api('/api/knowledge/settings', jsonPost({include_sample_policies: event.currentTarget.checked}));
  ensureCurrent(generation); event.currentTarget.checked = result.include_sample_policies;
  $("knowledge-results").replaceChildren(); message('Sample knowledge setting saved.');
}));
$("load-evaluation").addEventListener("click", () => action($("load-evaluation"), async () => {
  const generation = sessionGeneration;
  const data = await api('/api/hr/evaluations/retrieval-recorded');
  ensureCurrent(generation);
  const nodes = [element('p', data.notice), element('p', `Recorded: ${data.created_utc} | Dataset: ${data.dataset}`)];
  for (const mode of ['lexical', 'hybrid']) {
    const item = data.summary[mode], row = element('article');
    row.append(element('h3', mode === 'lexical' ? 'Lexical retrieval' : 'Experimental hybrid retrieval'));
    row.append(element('p', `Expected source found: ${item.expected_in_excerpts} of ${item.answerable_cases} answerable questions.`));
    row.append(element('p', `Abstained: ${item.unsupported_abstentions} of ${item.unsupported_cases} unsupported questions; ${item.unsupported_with_suggestions} had unverified suggestions.`));
    row.append(element('p', `Detected violations: access ${item.authorization_violations}, filters ${item.filter_violations}, citations ${item.citation_violations}; HTTP errors ${item.http_errors}.`));
    nodes.push(row);
  }
  nodes.push(element('p', 'These observations apply only to these synthetic cases. They do not prove factual correctness, fairness, or general access safety.'));
  $('evaluation-results').replaceChildren(...nodes);
}));
$("run-capstone-evaluation").addEventListener("click", () => action($("run-capstone-evaluation"), async () => {
  const generation = sessionGeneration;
  const result = await api('/api/evaluation/capstone');
  ensureCurrent(generation);
  const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
  const summary = result.summary;
  const nodes = [
    element('p', translate(`Ranking cases passed: ${summary.ranking_correct} of ${summary.ranking_total}.`)),
    element('p', translate(`Policy retrieval cases found a source: ${summary.retrieval_recall_at_3} of ${summary.retrieval_total}.`)),
    element('p', translate(`Unsupported policy cases passed: ${summary.negative_passed} of ${summary.negative_total}.`)),
    element('p', translate(`Cases needing review: ${result.missed_retrieval_cases.length} retrieval, ${result.failed_negative_cases.length} policy, ${result.failed_ranking_cases.length} ranking.`)),
    element('p', translate(result.disclaimer)),
  ];
  $('capstone-evaluation-results').replaceChildren(...nodes);
}));
$("load-dashboard").addEventListener("click", () => action($("load-dashboard"), async () => {
  const generation = sessionGeneration;
  const [data, summary, daily] = await Promise.all([
    api('/api/dashboard/jobs'), api('/api/dashboard'), api('/api/dashboard/screenings/daily?days=30'),
  ]);
  ensureCurrent(generation);
  const translate = (text) => window.TawzeefAI18n?.translate(text) || text;
  const totalHireTime = summary.time_to_hire.average_days === null
    ? translate('unavailable (no valid recorded hires)')
    : translate(`${summary.time_to_hire.average_days} days across ${summary.time_to_hire.count} hires`);
  const nodes = [
    element('p', translate(`All jobs: ${summary.applications_total} applications, ${summary.screening_events} screening events, average time to hire ${totalHireTime}.`)),
    element('p', translate(data.definition)),
  ];
  const volume = element('section'); volume.className = 'pipeline-chart';
  volume.append(element('h3', translate('Daily screening volume (UTC)')));
  const maxEvents = Math.max(1, ...daily.days.map((item) => item.screening_events));
  for (const item of daily.days) {
    const line = element('div'); line.className = 'pipeline-row';
    const label = translate(`${item.date}: ${item.screening_events} screening events, ${item.applications_screened} applications screened`);
    const bar = element('progress'); bar.max = maxEvents; bar.value = item.screening_events;
    bar.setAttribute('aria-label', label);
    line.append(element('span', label), bar); volume.append(line);
  }
  nodes.push(volume);
  for (const job of data.jobs) {
    const row = element('article');
    row.append(element('h3', job.title));
    row.append(element('p', `Applications: ${job.applications_total} | Screening events: ${job.screening_events}`));
    row.append(element('p', job.pipeline.length ? job.pipeline.map((item) => `${localizedStatus(item.status)}: ${item.count}`).join(' | ') : 'No applications.'));
    const metric = job.time_to_hire;
    row.append(element('p', metric.average_days === null ? 'Time to hire: unavailable (no valid recorded hires).' : `Average time to hire: ${metric.average_days} days (${metric.count} recorded hires).`));
    if (job.pipeline.length) {
      const chart = element('div'); chart.className = 'pipeline-chart';
      chart.append(element('h4', 'Current application status'));
      for (const item of job.pipeline) {
        const line = element('div'); line.className = 'pipeline-row';
        const label = `${localizedStatus(item.status)}: ${item.count} of ${job.applications_total}`;
        const bar = element('progress'); bar.max = job.applications_total; bar.value = item.count;
        bar.setAttribute('aria-label', label);
        line.append(element('span', label), bar); chart.append(line);
      }
      row.append(chart);
    }
    const milestones = job.milestones || {};
    row.append(element('p', `Recorded milestones (distinct applications): screened ${milestones.screened ?? 0}; advanced ${milestones.advanced ?? 0}; interview completed ${milestones.interview_completed ?? 0}; offer presented ${milestones.offer_presented ?? 0}; hired ${milestones.hired ?? 0}; rejected ${milestones.rejected ?? 0}.`));
    nodes.push(row);
  }
  $('dashboard-results').replaceChildren(...nodes);
}));
$("more-notices").addEventListener("click", () => action($("more-notices"), () => loadNotices(true)));
$("load-submissions").addEventListener("click", () => action($("load-submissions"), () => loadSubmissionNotices()));
$("more-submissions").addEventListener("click", () => action($("more-submissions"), () => loadSubmissionNotices(true)));
$("load-withdrawals").addEventListener("click", () => action($("load-withdrawals"), () => loadWithdrawalNotices()));
$("more-withdrawals").addEventListener("click", () => action($("more-withdrawals"), () => loadWithdrawalNotices(true)));
$("load-audit-timeline").addEventListener("click", () => action($("load-audit-timeline"), () => loadRecruitmentAudit(false)));
$("more-audit-timeline").addEventListener("click", () => action($("more-audit-timeline"), () => loadRecruitmentAudit(true)));
$("load-rubric-audit").addEventListener("click", () => action($("load-rubric-audit"), () => loadRubricAudit(false)));
$("more-rubric-audit").addEventListener("click", () => action($("more-rubric-audit"), () => loadRubricAudit(true)));
$("new-hr-job").addEventListener("click", () => {
  $("hr-job-form").reset(); $("hr-job-id").disabled = false; jobRevision = null;
});
$("list-hr-jobs").addEventListener("click", () => action($("list-hr-jobs"), async () => {
  const generation = sessionGeneration, jobs = await api('/api/hr/jobs');
  ensureCurrent(generation);
  const rows = jobs.map((job) => {
    const row = element('article');
    row.append(element('p', job.title + ' (' + job.id + ')'));
    row.append(button('Edit', async () => {
      ensureCurrent(generation); jobRevision = job.revision;
      $("hr-job-id").value = job.id; $("hr-job-id").disabled = true;
      $("hr-job-title").value = job.title; $("hr-job-location").value = job.location;
      $("hr-job-required").value = job.required_skills.join('\n');
      $("hr-job-preferred").value = job.preferred_skills.join('\n');
      $("hr-job-responsibilities").value = job.responsibilities.join('\n');
    }));
    const criteriaPanel = element('div');
    async function renderCriteria() {
      ensureCurrent(generation);
      const criteria = await api('/api/hr/jobs/' + encodeURIComponent(job.id) + '/rubric/criteria');
      ensureCurrent(generation);
      const content = [element('p', 'Requirements seed the initial rubric. Add project or education criteria before the first application is submitted.')];
      for (const item of criteria) content.push(element('p', item.category + ': ' + item.label));
      const form = element('form');
      const categoryLabel = element('label', 'Category ');
      const category = element('select');
      for (const [value, title] of [['mandatory', 'Mandatory'], ['preferred', 'Preferred'], ['experience', 'Experience'], ['projects', 'Projects'], ['education', 'Education']]) {
        const option = element('option', title); option.value = value; category.append(option);
      }
      categoryLabel.append(category);
      const criterionLabel = element('label', 'Criterion ');
      const input = element('input'); input.required = true; input.maxLength = 200; criterionLabel.append(input);
      const add = element('button', 'Add criterion'); add.type = 'submit';
      form.append(categoryLabel, criterionLabel, add);
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        action(event.submitter || add, async () => {
          ensureCurrent(generation);
          await api('/api/hr/jobs/' + encodeURIComponent(job.id) + '/rubric/criteria',
            jsonPost({category: category.value, label: input.value}));
          ensureCurrent(generation);
          await renderCriteria();
        });
      });
      criteriaPanel.replaceChildren(...content, form);
    }
    row.append(button('Manage rubric criteria', renderCriteria), criteriaPanel);
    if (user.role === 'hr') {
      const triagePanel = element('div');
      const triageButton = button('Review application priorities', async () => {
        triageButton.disabled = true;
        try { await loadRubricTriage(triagePanel, job.id); }
        finally { triageButton.disabled = false; }
      });
      const provisionalPanel = element('div');
      const provisionalButton = button('Review provisional keyword screening', async () => {
        provisionalButton.disabled = true;
        try { await loadProvisionalQueue(provisionalPanel, job.id); }
        finally { provisionalButton.disabled = false; }
      });
      row.append(triageButton, triagePanel, provisionalButton, provisionalPanel);
    }
    return row;
  });
  $("hr-job-list").replaceChildren(...rows);
}));
$("hr-job-form").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration;
    const lines = (id) => $(id).value.split(/\r?\n/).map((value) => value.trim()).filter(Boolean);
    const job = {id: $("hr-job-id").value.trim(), title: $("hr-job-title").value,
      location: $("hr-job-location").value, required_skills: lines('hr-job-required'),
      preferred_skills: lines('hr-job-preferred'), responsibilities: lines('hr-job-responsibilities')};
    const options = jobRevision ? {method: 'PUT', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({job, expected_revision: jobRevision})} : jsonPost(job);
    await api(jobRevision ? `/api/hr/jobs/${encodeURIComponent(job.id)}` : '/api/hr/jobs', options);
    ensureCurrent(generation); $("hr-job-form").reset(); $("hr-job-id").disabled = false; jobRevision = null;
    $("hr-job-list").replaceChildren(); await refresh(); ensureCurrent(generation); message('Job saved.');
  });
});
$("upload-form").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration;
    const file = $("resume").files[0];
    if (!file) throw new Error("Choose a PDF or DOCX file.");
    const query = new URLSearchParams({ job_id: $("job").value, filename: file.name });
    const useOcr = $("resume-ocr").checked === true;
    const ocrParameters = window.TawzeefAIOcrFormOptions.requestParameters(
      file.name, useOcr, $("resume-ocr-language").value);
    for (const [key, value] of Object.entries(ocrParameters || {})) query.set(key, value);
    const result = await api(`/api/applications?${query}`, { method: "POST", body: file });
    ensureCurrent(generation); $("resume").value = ""; updateResumeOcrControls();
    await refresh(); ensureCurrent(generation);
    const text = result.extraction?.ocr_pages?.length
      ? "Application submitted. OCR text is approximate and must be reviewed by HR."
      : "Application submitted.";
    message(window.TawzeefAI18n?.translate(text) || text);
  });
});
$("resume").addEventListener("change", updateResumeOcrControls);
$("resume-ocr").addEventListener("change", updateResumeOcrControls);
$("slot-form").addEventListener("submit", (event) => {
  event.preventDefault();
  action(event.submitter, async () => {
    const generation = sessionGeneration;
    const start = new Date($("slot-start").value), end = new Date($("slot-end").value);
    if (Number.isNaN(start.valueOf()) || Number.isNaN(end.valueOf())) throw new Error("Enter valid slot times.");
    await api("/api/slots", jsonPost({ start_at: start.toISOString(), end_at: end.toISOString(), interviewer: $("interviewer").value }));
    ensureCurrent(generation); $("slot-form").reset(); message("Slot created.");
  });
});

function appendBatchSlotRow() {
  const host = $("batch-slot-rows");
  if (host.children.length >= 20) throw new Error("A batch can contain at most 20 slots.");
  $("batch-slot-preview").replaceChildren();
  const row = element("fieldset");
  row.className = "batch-slot-row";
  const applicationLabel = element("label", "Application ID ");
  const application = element("input");
  application.type = "number"; application.min = "1"; application.step = "1"; application.required = true;
  application.className = "batch-application-id";
  applicationLabel.append(application);
  const startLabel = element("label", "Start ");
  const start = element("input"); start.type = "datetime-local"; start.required = true; start.className = "batch-start";
  startLabel.append(start);
  const endLabel = element("label", "End ");
  const end = element("input"); end.type = "datetime-local"; end.required = true; end.className = "batch-end";
  endLabel.append(end);
  const interviewerLabel = element("label", "Interviewer ");
  const interviewer = element("input"); interviewer.maxLength = 120; interviewer.required = true; interviewer.className = "batch-interviewer";
  interviewerLabel.append(interviewer);
  const remove = button("Remove row", () => { row.remove(); $("batch-slot-preview").replaceChildren(); });
  row.append(applicationLabel, startLabel, endLabel, interviewerLabel, remove);
  host.append(row);
}

$("batch-slot-rows").addEventListener("input", () => $("batch-slot-preview").replaceChildren());
$("add-batch-slot-row").addEventListener("click", () => {
  try { appendBatchSlotRow(); } catch (error) { message(error.message); }
});
appendBatchSlotRow();

$("preview-batch-slots").addEventListener("click", (event) => {
  action(event.currentTarget, async () => {
    const generation = sessionGeneration;
    const rows = [...$("batch-slot-rows").querySelectorAll(".batch-slot-row")];
    if (!rows.length) throw new Error("Add at least one application slot.");
    const items = rows.map((row) => {
      const start = new Date(row.querySelector(".batch-start").value);
      const end = new Date(row.querySelector(".batch-end").value);
      const applicationId = Number(row.querySelector(".batch-application-id").value);
      const interviewer = row.querySelector(".batch-interviewer").value;
      if (!Number.isInteger(applicationId) || applicationId < 1 || Number.isNaN(start.valueOf()) || Number.isNaN(end.valueOf())) {
        throw new Error("Enter a valid application ID and start/end times in every row.");
      }
      return { application_id: applicationId, start_at: start.toISOString(), end_at: end.toISOString(), interviewer };
    });
    const proposal = await api("/api/slots/batches/preview", jsonPost({ items }));
    ensureCurrent(generation);
    const preview = $("batch-slot-preview");
    const list = element("ol");
    for (const item of proposal.items) {
      list.append(element("li", `Application ${item.application_id} (candidate ${item.candidate_id}): ${date(item.start_at)} – ${date(item.end_at)} | ${item.interviewer}`));
    }
    const approve = button("Approve and release these slots", async () => {
      const confirmText = document.body.dataset.language === "ar"
        ? `هل توافق على إتاحة ${proposal.items.length} موعدًا خاصًا تمت مراجعته؟`
        : `Approve and release all ${proposal.items.length} reviewed private interview slots?`;
      if (!window.confirm(confirmText)) return;
      const current = sessionGeneration;
      await api(`/api/slots/batches/${encodeURIComponent(proposal.proposal_id)}/commit`, jsonPost({ fingerprint: proposal.fingerprint }));
      ensureCurrent(current);
      $("batch-slot-rows").replaceChildren(); appendBatchSlotRow(); preview.replaceChildren();
      await refresh(); ensureCurrent(current); message("Approved batch released. No email or calendar invitation was sent.");
    });
    preview.replaceChildren(element("h4", "Review each application, candidate, time, and interviewer"), list, approve);
  });
});
const initialGeneration = sessionGeneration;
api("/api/auth/me").then((account) => { ensureCurrent(initialGeneration); return openWorkspace(account); })
  .catch((error) => { if (!(error instanceof StaleSession) && initialGeneration === sessionGeneration) signedOut(); });

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    renderInterviews,
    setUser(value) { user = value; },
  };
}
