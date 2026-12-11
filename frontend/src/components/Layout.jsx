import { useState } from "react";
import { Outlet, useNavigate } from "react-router-dom";
import { Menu } from "lucide-react";
import Sidebar from "./Sidebar.jsx";
import { useAuth } from "../context/AuthContext.jsx";

// Layout = sidebar + top bar + page content (React Router <Outlet />).
// On mobile the sidebar becomes a slide-in drawer toggled by the Menu button.
// The header shows the LOGGED-IN student's real account name.
export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/", { replace: true });
  }

  return (
    <div className="app-shell">
      <Sidebar open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} user={user} onLogout={handleLogout} />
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
          <h1>{user?.name || "PrepMate AI"}</h1>
          <span className="spacer" />
          {user?.email && (
            <span className="sample-badge" title={user.email}>
              {user.email}
            </span>
          )}
        </header>
        <Outlet />
      </div>
    </div>
  );
}
