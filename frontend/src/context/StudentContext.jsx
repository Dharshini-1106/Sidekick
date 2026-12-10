import { createContext, useContext } from "react";
import { sampleStudent } from "../data/sampleData.js";

// Phase 5: development user id used until real login exists (later phase).
// The same demo student profile is created/edited through the onboarding form.
export const DEV_USER_ID = "dev-user-001";

const StudentContext = createContext(sampleStudent);

export function StudentProvider({ children }) {
  return <StudentContext.Provider value={sampleStudent}>{children}</StudentContext.Provider>;
}

export function useStudent() {
  return useContext(StudentContext);
}
