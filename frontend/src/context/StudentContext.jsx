import { createContext, useContext } from "react";
import { sampleStudent } from "../data/sampleData.js";

// Phase 2: context only holds the clearly-labelled sample student so every
// page can show the same name. Real student login/profile arrives in Phase 5.
const StudentContext = createContext(sampleStudent);

export function StudentProvider({ children }) {
  return <StudentContext.Provider value={sampleStudent}>{children}</StudentContext.Provider>;
}

export function useStudent() {
  return useContext(StudentContext);
}
