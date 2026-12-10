import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout.jsx";
import AssistantPage from "./pages/AssistantPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import LandingPage from "./pages/LandingPage.jsx";
import LearningPlanPage from "./pages/LearningPlanPage.jsx";
import OnboardingPage from "./pages/OnboardingPage.jsx";
import PracticePage from "./pages/PracticePage.jsx";
import ProgressPage from "./pages/ProgressPage.jsx";
import SessionHistoryPage from "./pages/SessionHistoryPage.jsx";
import { StudentProvider } from "./context/StudentContext.jsx";

// Phase 2 routes. "/" is the public landing page; the other pages share the
// sidebar layout. Unknown URLs redirect to the landing page.
export default function App() {
  return (
    <StudentProvider>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route element={<Layout />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/learning-plan" element={<LearningPlanPage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/practice" element={<PracticePage />} />
          <Route path="/progress" element={<ProgressPage />} />
          <Route path="/history" element={<SessionHistoryPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </StudentProvider>
  );
}
