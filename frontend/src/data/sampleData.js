// SAMPLE DATA ONLY (Phase 2).
// These values exist so the layout can be designed and tested before the
// backend exists. They are NOT database records and NOT AI output.
// Phase 5+ will replace this file's data with real API responses.

export const sampleStudent = {
  name: "Sample Student",
  goal: "Get placed as a software developer intern",
  targetRole: "Software Developer Intern",
};

export const sampleStats = [
  { label: "Overall plan progress", value: "38%", note: "Sample figure" },
  { label: "Practice score (sample)", value: "72%", note: "Verified scoring arrives in Phase 10" },
  { label: "Study streak", value: "4 days", note: "Sample figure" },
  { label: "Topics completed", value: "9 / 24", note: "Sample figure" },
];

export const sampleTodayPlan = [
  { topic: "Java – loops and arrays", status: "pill-green", statusText: "Done (sample)" },
  { topic: "SQL – SELECT, WHERE, JOIN basics", status: "pill-blue", statusText: "Up next (sample)" },
  { topic: "Aptitude – percentages practice", status: "pill-amber", statusText: "Weak area (sample)" },
];

export const sampleWeakAreas = ["SQL JOINs", "Aptitude percentages", "DSA recursion basics"];

export const sampleWeekPlan = [
  { day: "Monday", topic: "Java fundamentals", progress: 100, tone: "green" },
  { day: "Tuesday", topic: "Python basics", progress: 80, tone: "" },
  { day: "Wednesday", topic: "SQL SELECT & WHERE", progress: 55, tone: "" },
  { day: "Thursday", topic: "DSA – arrays", progress: 25, tone: "amber" },
  { day: "Friday", topic: "Aptitude – percentages", progress: 10, tone: "amber" },
];

export const sampleSubjects = [
  { name: "Java", progress: 62 },
  { name: "Python", progress: 48 },
  { name: "SQL", progress: 34 },
  { name: "DSA", progress: 41 },
  { name: "Aptitude", progress: 27 },
  { name: "Interview skills", progress: 18 },
];

// One static layout-demo question. Showing it does NOT mean evaluation works;
// real generation + verified scoring arrive in Phase 10.
export const samplePracticeQuestion = {
  topic: "SQL (sample question)",
  difficulty: "Easy (sample)",
  question: "Which SQL statement is used to read data from a table?",
  options: ["PUT", "GET TABLE", "SELECT", "READ FROM"],
};

export const sampleSessions = [
  { number: 1, date: "Sample date", topic: "Java basics", summary: "Sample summary – real history arrives in Phase 13", score: "–" },
  { number: 2, date: "Sample date", topic: "SQL SELECT", summary: "Sample summary – real history arrives in Phase 13", score: "–" },
  { number: 3, date: "Sample date", topic: "Aptitude percentages", summary: "Sample summary – real history arrives in Phase 13", score: "–" },
];
