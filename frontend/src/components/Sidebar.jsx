import { NavLink } from "react-router-dom";
import {
  Bot,
  GraduationCap,
  History,
  LayoutDashboard,
  LogOut,
  Map,
  Target,
  TrendingUp,
  UserPlus,
} from "lucide-react";

// Sidebar navigation. `closeOnNavigate` lets the mobile sidebar close
// itself when a link is tapped (handled in Layout.jsx).
const links = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/onboarding", label: "Onboarding", icon: UserPlus },
  { to: "/learning-plan", label: "Learning Plan", icon: Map },
  { to: "/assistant", label: "Learning Assistant", icon: Bot },
  { to: "/practice", label: "Practice", icon: Target },
  { to: "/progress", label: "Progress", icon: TrendingUp },
  { to: "/history", label: "Session History", icon: History },
];

export default function Sidebar({ open, onNavigate, user, onLogout }) {
  return (
    <aside className={`sidebar ${open ? "open" : ""}`}>
      <NavLink to="/" className="brand" onClick={onNavigate}>
        <span className="brand-mark">
          <GraduationCap size={24} />
        </span>
        <span>
          <span className="brand-name">PrepMate AI</span>
          <br />
          <span className="brand-sub">Placement Sidekick</span>
        </span>
      </NavLink>

      <nav className="side-nav" aria-label="Main navigation">
        {links.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            onClick={onNavigate}
            className={({ isActive }) => (isActive ? "active" : "")}
          >
            <Icon size={19} />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-foot">
        {user ? (
          <>
            <p style={{ fontWeight: 600, marginBottom: 2 }}>{user.name}</p>
            <p style={{ fontSize: "0.78rem", opacity: 0.8, marginBottom: 8 }}>{user.email}</p>
            <button type="button" className="btn btn-secondary" onClick={onLogout} style={{ width: "100%" }}>
              <LogOut size={15} /> Logout
            </button>
          </>
        ) : (
          "Please log in to use PrepMate AI."
        )}
      </div>
    </aside>
  );
}
