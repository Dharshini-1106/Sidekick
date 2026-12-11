import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { LogIn } from "lucide-react";
import { useAuth } from "../context/AuthContext.jsx";

// Login page: email + password checked by the backend (bcrypt verify).
// Wrong credentials get one generic backend message; nothing is stored
// locally unless the server issues a token.
export default function LoginPage() {
  const { isAuthenticated, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated) return <Navigate to="/dashboard" replace />;

  async function handleSubmit(event) {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError("Enter your email and password.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(err.message || "Login failed. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <LogIn size={24} aria-hidden /> Log in to PrepMate AI
        </h2>
        <p>Welcome back. Log in with the email and password you registered with.</p>
      </div>

      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 16 }}>
          <p>{error}</p>
        </div>
      )}

      <form className="card form-card" onSubmit={handleSubmit} noValidate>
        <div className="form-grid">
          <label className="field">
            Email *
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              autoComplete="email"
              required
            />
          </label>
          <label className="field">
            Password *
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Your password"
              autoComplete="current-password"
              required
            />
          </label>
        </div>
        <div className="form-actions">
          <button type="submit" className="btn" disabled={submitting}>
            <LogIn size={16} /> {submitting ? "Logging in…" : "Log in"}
          </button>
          <span style={{ color: "var(--muted)", fontSize: "0.9rem" }}>
            New to PrepMate? <Link to="/register">Create an account</Link>
          </span>
        </div>
      </form>
    </main>
  );
}
