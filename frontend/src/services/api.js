// Single place where the frontend talks to the FastAPI backend.
// Pages never build URLs themselves — they call these functions.

export const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

// Bearer-token storage (backend-issued JWT). Only the token lives in
// localStorage — never passwords or secrets.
const TOKEN_KEY = "prepmate_token";

export function getAuthToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setAuthToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function clearAuthToken() {
  localStorage.removeItem(TOKEN_KEY);
}

// On a 401 from a protected API (expired/invalid token), drop the stored
// token and send the student to login. Auth endpoints themselves are
// excluded so login errors surface as form messages instead of loops.
function handleUnauthorized(path) {
  if (path.startsWith("/auth/") || !getAuthToken()) return;
  clearAuthToken();
  if (window.location.pathname !== "/login") {
    window.location.assign("/login");
  }
}

// Turn a failed HTTP response into a readable Error for the page to show.
// FastAPI error bodies look like {detail: "message"} or, for validation,
// {detail: [{loc, msg}, ...]} — both are handled here.
async function parseError(response) {
  let message = `Request failed (${response.status}). Is the backend running on port 8000?`;
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") {
      message = body.detail;
    } else if (Array.isArray(body?.detail)) {
      message = body.detail
        .map((item) => `${(item.loc || []).slice(1).join(" ") || "field"}: ${item.msg}`)
        .join("; ");
    }
  } catch {
    // Non-JSON error body: keep the generic message above.
  }
  const error = new Error(message);
  error.status = response.status;
  return error;
}

async function requestJson(path, options = {}) {
  const token = getAuthToken();
  const headers = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };
  const response = await fetch(`${apiBaseUrl}${path}`, { ...options, headers });
  if (!response.ok) {
    if (response.status === 401) handleUnauthorized(path);
    throw await parseError(response);
  }
  return response.json();
}

// Authentication APIs (register/login return a bearer token + user).
export function registerUser(name, email, password) {
  return requestJson("/auth/register", {
    method: "POST",
    body: JSON.stringify({ name, email, password }),
  });
}

export function loginUser(email, password) {
  return requestJson("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function getMe() {
  return requestJson("/auth/me");
}

// Phase 5 profile APIs (real calls to FastAPI + MongoDB).
export function createProfile(payload) {
  return requestJson("/profile", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getProfile(userId) {
  return requestJson(`/profile/${encodeURIComponent(userId)}`);
}

export function updateProfile(userId, payload) {
  return requestJson(`/profile/${encodeURIComponent(userId)}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

// Phase 5 note: GET /api/health remains available for manual checks.

// Phase 8 learning-plan APIs (real calls; plan generation uses AI provider
// on the backend and the student's saved MongoDB profile).
export function getLearningPlan(userId) {
  return requestJson(`/learning-plan/${encodeURIComponent(userId)}`);
}

export function generateLearningPlan(userId, durationWeeks) {
  return requestJson("/learning-plan/generate", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, duration_weeks: durationWeeks ?? null }),
  });
}

export function updateLearningPlan(userId, payload) {
  return requestJson(`/learning-plan/${encodeURIComponent(userId)}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

// Phase 9 learning-assistant API (real call; backend loads the student's
// saved profile + latest plan, answers with the AI provider, and saves the turn).
export function sendAssistantMessage(userId, message, sessionId) {
  return requestJson("/assistant/chat", {
    method: "POST",
    body: JSON.stringify({
      user_id: userId,
      message,
      session_id: sessionId || null,
    }),
  });
}

// Phase 10 practice APIs (real calls; questions are generated + saved by
// the backend, answers are never revealed before submission, and every
// submission is evaluated and saved as an assessment result).
export function generatePractice(userId, topic, difficulty, questionType, count, sessionId = null) {
  return requestJson("/practice/generate", {
    method: "POST",
    body: JSON.stringify({
      user_id: userId,
      session_id: sessionId || null,
      topic,
      difficulty,
      question_type: questionType,
      count,
    }),
  });
}

export function submitPracticeAnswer(userId, questionId, answer) {
  return requestJson("/practice/submit", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, question_id: questionId, answer }),
  });
}

export function getPracticeHistory(userId) {
  return requestJson(`/practice/${encodeURIComponent(userId)}/history`);
}

// Phase 11 feedback + persistent memory APIs (real calls; preferences and
// memory are recomputed deterministically on the backend from the
// student's own saved feedback — never fabricated).
export function submitFeedback(userId, payload) {
  return requestJson("/feedback", {
    method: "POST",
    body: JSON.stringify({ user_id: userId, ...payload }),
  });
}

export function getFeedback(userId, limit = 20) {
  return requestJson(`/feedback/${encodeURIComponent(userId)}?limit=${limit}`);
}

export function getMemory(userId) {
  return requestJson(`/memory/${encodeURIComponent(userId)}`);
}

export function refreshMemory(userId) {
  return requestJson(`/memory/${encodeURIComponent(userId)}/refresh`, {
    method: "POST",
  });
}

// Phase 12 adaptive recommendations (computed deterministically on the
// backend from this student's real feedback + practice attempts).
export function getAdaptiveRecommendations(userId) {
  return requestJson(`/adaptive/${encodeURIComponent(userId)}`);
}

// Phase 13 session history + comparison (real stored learning_sessions
// enriched with linked feedback/attempts; missing sessions are reported
// by the backend, never invented).
export function getSessionHistory(userId) {
  return requestJson(`/sessions/${encodeURIComponent(userId)}`);
}

export function getSessionDetail(userId, sessionNumber) {
  return requestJson(
    `/sessions/${encodeURIComponent(userId)}/${encodeURIComponent(sessionNumber)}`
  );
}

export function compareSessions(userId, first = 1, second = 5) {
  return requestJson(
    `/sessions/${encodeURIComponent(userId)}/compare?first=${first}&second=${second}`
  );
}
