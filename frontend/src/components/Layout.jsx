import { useState } from "react";
import { Outlet } from "react-router-dom";
import { Menu } from "lucide-react";
import { Info } from "lucide-react";
import Sidebar from "./Sidebar.jsx";
import { useStudent } from "../context/StudentContext.jsx";

// Layout = sidebar + top bar + page content (React Router <Outlet />).
// On mobile the sidebar becomes a slide-in drawer toggled by the Menu button.
export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const student = useStudent();

  return (
    <div className="app-shell">
      <Sidebar open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} />

      <div className="main-area">
        <header className="topbar">
          <button
            type="button"
            className="menu-toggle"
            aria-label="Open navigation"
            onClick={() => setSidebarOpen((v) => !v)}
          >
            <Menu size={20} />
          </button>
          <h1>{student.name}</h1>
          <span className="spacer" />
          <span className="sample-badge">
            <Info size={14} /> Sample data · Phase 2 UI only
          </span>
        </header>

        <Outlet />
      </div>
    </div>
  );
}
