// Single place where the frontend talks to the FastAPI backend.
// Pages never build URLs themselves — they call these functions.

export const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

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
  const response = await fetch(`${apiBaseUrl}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    throw await parseError(response);
  }
  return response.json();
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

// Phase 3/4 note: GET /api/health remains available for manual checks in
// the browser / curl. No page displays fake health data.
