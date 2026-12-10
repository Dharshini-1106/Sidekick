// Phase 3: the FastAPI backend foundation is running separately
// (GET / and GET /api/health). Pages do not call it yet — student/AI
// endpoints arrive in later phases. No fake responses are returned here.

export const apiBaseUrl =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api";

// Later phases will add small functions here, e.g. getStudent(userId),
// so pages never build URLs themselves. Example (Phase 5, not active yet):
// export const studentUrl = (userId) => `${apiBaseUrl}/students/${userId}`;
