// Phase 2: there is no backend yet (FastAPI arrives in Phase 3).
// This file only defines where the API base URL will come from.
// No API calls are made in Phase 2, and no fake responses are returned here.

export const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

// Later phases will add small functions here, e.g. getStudent(userId),
// so pages never build URLs themselves. Example (Phase 5, not active yet):
// export const studentUrl = (userId) => `${apiBaseUrl}/students/${userId}`;
