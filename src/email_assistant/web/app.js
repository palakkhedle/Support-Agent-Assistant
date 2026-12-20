"use strict";

const $ = (id) => document.getElementById(id);
const labels = { support: "Support request", billing: "Billing issue", spam: "Newsletter", notice: "Service notice" };
const senders = { support: "Customer", billing: "Customer", spam: "Offers & updates", notice: "Service status" };
const results = new Map();
const triaged = new Set();
const approvals = new Set();
let samples = [];
let selected = null;
let busy = false;

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.error || "The request failed. Please try again.");
    error.status = response.status;
    throw error;
  }
  return data;
}

function setBusy(value) {
  busy = value;
  document.querySelectorAll(".email-card, .action-bar button").forEach((button) => { button.disabled = value; });
  $("triage-button").textContent = value ? "Working…" : (results.has(selected) ? "Run again →" : "Run triage →");
}

function render() {
  const result = results.get(selected);
  $("initial-state").hidden = Boolean(result);
  $("result").hidden = !result;
  $("error").hidden = true;
  $("review-actions").hidden = result?.status !== "awaiting_review";
  $("triage-button").hidden = result?.status === "awaiting_review";
  $("triage-button").textContent = result ? "Run again →" : "Run triage →";
  $("action-hint").textContent = result?.status === "awaiting_review" ? "Review the draft. You make the final call." : "No real emails will be sent.";
  const responding = result?.classification === "respond";
  for (const [index, name] of ["triage", "draft", "review"].entries()) {
    const step = $(`step-${name}`);
    step.className = "";
    if (!result && index === 0) step.className = "current";
    if (result && index === 0) step.className = "done";
    if (responding && index === 1) step.className = "done";
    if (responding && index === 2) step.className = result.status === "awaiting_review" ? "current" : "done";
  }
  if (result) {
    $("classification").textContent = { respond: "Reply needed", ignore: "Filtered", notify: "For your attention" }[result.classification];
    $("classification").className = `classification ${result.classification}`;
    $("reason").textContent = result.reason;
    $("status-label").textContent = result.status === "awaiting_review" ? "Awaiting your review" : "Complete";
    $("draft-section").hidden = !result.draft;
    $("draft-body").textContent = result.draft || "";
    $("outcome").hidden = result.status === "awaiting_review";
    $("outcome").textContent = {
      simulated_sent: "Approved for simulated delivery. No real email was sent.",
      rejected: "Draft rejected. No message was sent.",
      ignore: "Filtered from the demo response queue. No reply is needed.",
      notify: "Flagged for your attention in this workspace. No external notification was sent.",
    }[result.status] || "";
  }
  $("triaged-count").textContent = String(triaged.size).padStart(2, "0");
  $("approved-count").textContent = String(approvals.size).padStart(2, "0");
}

function selectEmail(id) {
  if (busy) return;
  selected = id;
  const email = samples.find((item) => item.id === id);
  $("email-subject").textContent = email.subject;
  $("email-from").textContent = email.from;
  $("email-body").textContent = email.body;
  $("scenario-label").textContent = labels[id];
  $("sender-avatar").textContent = senders[id].slice(0, 2).toUpperCase();
  document.querySelectorAll(".email-card").forEach((button) => {
    const active = button.dataset.id === id;
    button.classList.toggle("selected", active);
    button.setAttribute("aria-pressed", String(active));
  });
  render();
}

async function act(path, body) {
  if (busy) return;
  $("error").hidden = true;
  const id = selected;
  setBusy(true);
  try {
    const result = await api(path, body);
    results.set(id, result);
    triaged.add(id);
    if (result.status === "simulated_sent") approvals.add(id);
    render();
  } catch (error) {
    if (error.status === 409) {
      results.delete(id);
      render();
    }
    $("error").textContent = error.message;
    $("error").hidden = false;
  } finally {
    setBusy(false);
  }
}

$("triage-button").addEventListener("click", () => act("/api/triage", { sample: selected }));
for (const [id, approved] of [["approve-button", true], ["reject-button", false]]) {
  $(id).addEventListener("click", () => act("/api/review", { session_id: results.get(selected)?.session_id, approved }));
}

async function initialize() {
  try {
    samples = await api("/api/samples");
    $("email-list").replaceChildren();
    for (const email of samples) {
      const button = document.createElement("button");
      button.className = "email-card";
      button.dataset.id = email.id;
      const meta = document.createElement("div");
      meta.className = "email-meta";
      const sender = document.createElement("span");
      sender.className = "email-sender";
      sender.textContent = senders[email.id];
      const category = document.createElement("span");
      category.className = "email-category";
      category.textContent = labels[email.id];
      meta.append(sender, category);
      const subject = document.createElement("h3");
      subject.textContent = email.subject;
      const body = document.createElement("p");
      body.textContent = email.body;
      button.append(meta, subject, body);
      button.addEventListener("click", () => selectEmail(email.id));
      $("email-list").append(button);
    }
    $("triage-button").disabled = false;
    selectEmail(samples[0].id);
  } catch (error) {
    $("email-list").textContent = "Could not load sample emails. Refresh to try again.";
    $("error").textContent = error.message;
    $("error").hidden = false;
  }
}

initialize();
