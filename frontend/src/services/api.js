// Bridge to the Dedalo backend: knows endpoints, HTTP and the auth token,
// nothing about how the data is displayed.

const API_BASE_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

// sessionStorage instead of localStorage: on shared shop-floor terminals the token
// is discarded when the tab is closed, so the next person is not logged in as someone else.
const TOKEN_KEY = "dedalo_token";

/**
 * Error raised for failed API calls.
 * `status` is 0 when the server is unreachable; `detail` keeps structured error bodies,
 * such as the report of a CSV import rejected for errors.
 */
export class ApiError extends Error {
  constructor(status, message, detail = null, failedLoginAttempts = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    // Set on a failed login once several attempts for that username have failed.
    this.failedLoginAttempts = failedLoginAttempts;
  }
}

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function logout() {
  sessionStorage.removeItem(TOKEN_KEY);
}

function extractMessage(body, status) {
  const detail = body?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  // Validation errors (400) arrive as a list of { loc, msg } objects.
  if (Array.isArray(detail)) {
    return detail.map((error) => error.msg).join("; ");
  }
  // Structured details (e.g. an older update, 409) carry their own message.
  if (typeof detail?.message === "string") {
    return detail.message;
  }
  // A CSV import with errors answers 400 with its report as detail.
  if (Array.isArray(detail?.errors)) {
    return "Il file contiene errori: nessuna riga è stata salvata.";
  }
  return `Errore del server (HTTP ${status})`;
}

function filenameFrom(contentDisposition) {
  const match = /filename="([^"]+)"/.exec(contentDisposition ?? "");
  return match ? match[1] : "dedalo.csv";
}

// Drops empty filters, so they are not sent as the strings "null" or "".
function withoutEmptyValues(params) {
  return Object.fromEntries(Object.entries(params).filter(([, value]) => value !== null && value !== undefined && value !== ""));
}

async function request(path, { method = "GET", json, form, formData, params, asBlob = false } = {}) {
  const headers = {};
  const token = getToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let body;
  if (form) {
    // URLSearchParams makes fetch send application/x-www-form-urlencoded, the format of the OAuth2 login.
    body = new URLSearchParams(form);
  } else if (formData) {
    // No Content-Type header: fetch sets multipart/form-data with the right boundary by itself.
    body = formData;
  } else if (json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(json);
  }

  const search = params ? String(new URLSearchParams(params)) : "";
  const query = search ? `?${search}` : "";
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}${query}`, { method, headers, body });
  } catch {
    throw new ApiError(0, "Server non raggiungibile: verifica che il backend sia avviato.");
  }

  if (response.ok && asBlob) {
    return { blob: await response.blob(), filename: filenameFrom(response.headers.get("Content-Disposition")) };
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401) {
      logout();
    }
    const attempts = response.headers.get("X-Failed-Login-Attempts");
    throw new ApiError(response.status, extractMessage(data, response.status), data?.detail ?? null, attempts ? Number(attempts) : null);
  }
  return data;
}

/**
 * Logs in and stores the token. Resolves to the number of failed attempts that preceded
 * this login when there were several (to warn the user once), otherwise null.
 */
export async function login(username, password) {
  const data = await request("/auth/login", { method: "POST", form: { username, password } });
  sessionStorage.setItem(TOKEN_KEY, data.access_token);
  return data.failed_attempts_warning ?? null;
}

/** Changes the password of the logged-in user. */
export function changePassword(currentPassword, newPassword) {
  return request("/auth/password", {
    method: "POST",
    json: { current_password: currentPassword, new_password: newPassword },
  });
}

export function getCurrentUser() {
  return request("/auth/me");
}

/** Whether this installation still needs its first expert (public). */
export function getSetupStatus() {
  return request("/setup/status");
}

/**
 * Creates the first expert and the plant (header of the knowledge base);
 * the backend refuses it (409) once any user exists.
 */
export function runSetup({ username, password, loadSampleDiagnostics, plantCode, plantName }) {
  return request("/setup", {
    method: "POST",
    json: { username, password, load_sample_diagnostics: loadSampleDiagnostics, plant_code: plantCode, plant_name: plantName },
  });
}

/** Version of the program and which desktop functions exist: { version, can_shutdown, can_update }. */
export function getAbout() {
  return request("/about");
}

/** Stops the program (desktop app in the browser). */
export function shutdownApp() {
  return request("/app/shutdown", { method: "POST" });
}

/**
 * Sends the signed update (.deb + signature); resolves to { version } once accepted.
 * An older version is refused with 409 (detail: { installed_version, version }) until it is
 * sent again with allowDowngrade, after the expert confirmed the risks.
 */
export function startUpdate(packageFile, signatureFile, { allowDowngrade = false } = {}) {
  const formData = new FormData();
  formData.append("package", packageFile);
  formData.append("signature", signatureFile);
  formData.append("allow_downgrade", String(allowDowngrade));
  return request("/app/update", { method: "POST", formData });
}

/** Progress of the last update: { state: "idle" | "verifying" | "installing" | "done" | "error", message }. */
export function getUpdateStatus() {
  return request("/app/update/status");
}

export function listUsers() {
  return request("/users");
}

export function createUser(user) {
  return request("/users", { method: "POST", json: user });
}

/** Sets a new password for a user (expert). */
export function resetUserPassword(id, password) {
  return request(`/users/${id}/password`, { method: "PUT", json: { password } });
}

/** Activates or deactivates a user (expert); users are never deleted. */
export function setUserActive(id, isActive) {
  return request(`/users/${id}/active`, { method: "PUT", json: { is_active: isActive } });
}

// --- Registry (3.0): plant, production lines, stations, components, models, variants ---------------

/** The whole registry, inactive elements included: { plant, lines, stations, components, models, variants }. */
export function getRegistry() {
  return request("/registry");
}

export function savePlant(plant) {
  return request("/registry/plant", { method: "PUT", json: plant });
}

export function createLine(line) {
  return request("/registry/lines", { method: "POST", json: line });
}

/** Code, name and is_active; the code can change only from here, never from the CSV. */
export function updateLine(id, line) {
  return request(`/registry/lines/${id}`, { method: "PUT", json: line });
}

/** A station cannot change after creation: only is_active, through updateStation. */
export function createStation(station) {
  return request("/registry/stations", { method: "POST", json: station });
}

export function updateStation(id, { isActive }) {
  return request(`/registry/stations/${id}`, { method: "PUT", json: { is_active: isActive } });
}

/** A component of a station; its code and station never change afterwards. */
export function createRegistryComponent(component) {
  return request("/registry/components", { method: "POST", json: component });
}

/** Name, component_type, manufacturer_model and is_active. */
export function updateRegistryComponent(id, component) {
  return request(`/registry/components/${id}`, { method: "PUT", json: component });
}

export function createModel(model) {
  return request("/registry/models", { method: "POST", json: model });
}

export function updateModel(id, model) {
  return request(`/registry/models/${id}`, { method: "PUT", json: model });
}

/** A variant: { model_id, code, line_ids }. */
export function createVariant(variant) {
  return request("/registry/variants", { method: "POST", json: variant });
}

/** Model, lines and is_active; the code never changes. */
export function updateVariant(id, variant) {
  return request(`/registry/variants/${id}`, { method: "PUT", json: variant });
}

/** Resolves to { blob, filename }: the registry CSV, also usable as template. */
export function exportRegistryCsv() {
  return request("/registry/export", { asBlob: true });
}

/** With dryRun true nothing is written: the report lists errors and the changes to confirm (warnings). */
export function importRegistryCsv(file, { dryRun }) {
  const formData = new FormData();
  formData.append("file", file);
  return request("/registry/import", { method: "POST", formData, params: { dry_run: String(dryRun) } });
}

// --- Problems (3.0 knowledge base) -----------------------------------------------------------------

export function listProblems({ search, validationStatus } = {}) {
  return request("/problems", { params: withoutEmptyValues({ search, validation_status: validationStatus }) });
}

/** With sourceConversationId the logged search it comes from is deleted in the same transaction. */
export function createProblem(problem, { sourceConversationId } = {}) {
  return request("/problems", {
    method: "POST",
    json: problem,
    params: sourceConversationId ? { source_conversation_id: sourceConversationId } : undefined,
  });
}

/** Replaces the whole problem: texts, causes, solutions, flags, validation status. */
export function updateProblem(id, problem) {
  return request(`/problems/${id}`, { method: "PUT", json: problem });
}

export function validateProblem(id) {
  return request(`/problems/${id}/validate`, { method: "POST" });
}

export function deleteProblem(id) {
  return request(`/problems/${id}`, { method: "DELETE" });
}

/** Every version of a problem, oldest first (also after it was deleted). */
export function getProblemHistory(id) {
  return request(`/problems/${id}/history`);
}

/** Resolves to { blob, filename }. */
export function exportProblemsCsv() {
  return request("/problems/export", { asBlob: true });
}

/** Resolves to { blob, filename }: one column per active element of the registry and an example row. */
export function downloadProblemsTemplate() {
  return request("/problems/import-template", { asBlob: true });
}

export function importProblemsCsv(file, { dryRun }) {
  const formData = new FormData();
  formData.append("file", file);
  return request("/problems/import", { method: "POST", formData, params: { dry_run: String(dryRun) } });
}

// --- Chat (3.0) and its log ------------------------------------------------------------------------

/**
 * One turn of the conversation. The backend keeps no state: the whole history and the
 * problems excluded by the operator are sent every time.
 */
export function chat({ conversationId, lineId, componentId, modelId, variantId, messages, excludedIds }) {
  return request("/chat", {
    method: "POST",
    json: {
      line_id: lineId,
      component_id: componentId,
      model_id: modelId,
      variant_id: variantId,
      messages,
      excluded_problem_ids: excludedIds,
      conversation_id: conversationId,
    },
  });
}

/** Stores (or overwrites) how a conversation ended, with problem, cause and solution that solved it. */
export function saveChatOutcome(conversationId, outcome) {
  return request(`/chat/sessions/${conversationId}/outcome`, { method: "POST", json: outcome });
}

// Filters shared by the log and the report: { dateFrom, dateTo, lineId, componentId }.
function chatReportParams({ dateFrom, dateTo, lineId, componentId } = {}) {
  return withoutEmptyValues({ date_from: dateFrom, date_to: dateTo, line_id: lineId, component_id: componentId });
}

/** Usage indicators: outcomes, "no match", per line, most used problems with causes and solutions. */
export function getChatUsageReport({ dateFrom, dateTo, lineId } = {}) {
  return request("/chat/reports/usage", { params: chatReportParams({ dateFrom, dateTo, lineId }) });
}

/** Logged searches with their turns; onlyUnanswered = only "no match" or low confidence. */
export function listChatSessions(filters, { onlyUnanswered }) {
  return request(onlyUnanswered ? "/chat/reports/unanswered" : "/chat/sessions", { params: chatReportParams(filters) });
}

/** Resolves to { blob, filename }: one line per turn, to keep the texts before deleting. */
export function exportChatSessions({ dateFrom, dateTo } = {}) {
  return request("/chat/sessions/export", { params: chatReportParams({ dateFrom, dateTo }), asBlob: true });
}

/** Deletes a logged search after adding it to the usage counters. */
export function discardChatSession(conversationId) {
  return request(`/chat/sessions/${conversationId}`, { method: "DELETE" });
}
