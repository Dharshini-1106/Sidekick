import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import {
  clearAuthToken,
  getAuthToken,
  getMe,
  loginUser,
  registerUser,
  setAuthToken,
} from "../services/api.js";

// Authentication state (final corrections round).
// The backend JWT is the source of truth: `user` mirrors the server-side
// account (from register/login responses and re-verified via /auth/me),
// never invented sample identity. Logout clears both stores; expired
// tokens are treated as logged out (and cleared).
const AuthContext = createContext(null);
const USER_KEY = "prepmate_user";

function readStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function tokenExpired(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return !payload.exp || payload.exp * 1000 <= Date.now();
  } catch {
    return true;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => readStoredUser());
  const [token, setToken] = useState(() => getAuthToken());

  const clearAuth = useCallback(() => {
    clearAuthToken();
    localStorage.removeItem(USER_KEY);
    setToken("");
    setUser(null);
  }, []);

  const applyAuthResponse = useCallback((data) => {
    setAuthToken(data.access_token);
    localStorage.setItem(USER_KEY, JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
    return data.user;
  }, []);

  // Re-verify a restored token against the server once on load.
  useEffect(() => {
    const stored = getAuthToken();
    if (!stored) return;
    if (tokenExpired(stored)) {
      clearAuth();
      return;
    }
    let cancelled = false;
    getMe()
      .then((me) => {
        if (cancelled) return;
        localStorage.setItem(USER_KEY, JSON.stringify(me));
        setUser(me);
      })
      .catch(() => {
        if (!cancelled) clearAuth();
      });
    return () => {
      cancelled = true;
    };
  }, [clearAuth]);

  const login = useCallback(
    async (email, password) => applyAuthResponse(await loginUser(email, password)),
    [applyAuthResponse]
  );

  const register = useCallback(
    async (name, email, password) => applyAuthResponse(await registerUser(name, email, password)),
    [applyAuthResponse]
  );

  const logout = useCallback(() => {
    clearAuth();
  }, [clearAuth]);

  const value = useMemo(
    () => ({
      user,
      token,
      userId: user?.user_id || "",
      isAuthenticated: Boolean(token && user && !tokenExpired(token)),
      login,
      register,
      logout,
    }),
    [user, token, login, register, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}
