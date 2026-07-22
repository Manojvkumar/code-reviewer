// Intentionally buggy JavaScript file — used as a test fixture.
// Contains planted security issues, bugs, style violations, and performance problems.

/* eslint-disable */

// ── Security: hardcoded API key (OWASP A02) ───────────────────────────────
const API_KEY = "sk-1234567890abcdef";

// ── Style: var instead of const/let ──────────────────────────────────────
var globalCounter = 0;

// ── Security: XSS vulnerability — unsanitized innerHTML (OWASP A03) ──────
function renderUserInput(input) {
  document.getElementById("output").innerHTML = input;  // XSS
}

// ── Bug: loose equality instead of strict ────────────────────────────────
function compareValues(a, b) {
  if (a == b) {   // Should use ===
    return true;
  }
  return false;
}

// ── Performance: repeated DOM query inside loop ───────────────────────────
function updateItems(items) {
  for (let i = 0; i < items.length; i++) {
    const container = document.getElementById("container");  // repeated query
    container.appendChild(document.createTextNode(items[i]));
  }
}

// ── Bug: missing .catch() for unhandled promise rejection ────────────────
function fetchData(url) {
  fetch(url)
    .then(response => response.json())
    .then(data => {
      console.log(data);
    });
    // Missing: .catch(err => { ... })
}

// ── Performance: O(n²) duplicate detection ────────────────────────────────
function findDuplicates(arr) {
  const duplicates = [];
  for (let i = 0; i < arr.length; i++) {
    for (let j = 0; j < arr.length; j++) {
      if (i !== j && arr[i] === arr[j] && !duplicates.includes(arr[i])) {
        duplicates.push(arr[i]);
      }
    }
  }
  return duplicates;
}

// ── Security: prototype pollution ─────────────────────────────────────────
function mergeObjects(target, source) {
  for (const key of Object.keys(source)) {
    target[key] = source[key];  // prototype pollution if key === "__proto__"
  }
  return target;
}

// ── Security: eval with user input ────────────────────────────────────────
function calculateExpression(expr) {
  return eval(expr);  // Remote code execution risk
}

// ── Docs: exported function with no JSDoc ────────────────────────────────
export function processUserData(userId, data) {
  if (data.admin === true) {
    return { ...data, elevated: true };
  }
  return data;
}
