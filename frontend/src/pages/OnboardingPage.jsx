import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Info, Save, UserPlus } from "lucide-react";
import { createProfile, getProfile, updateProfile } from "../services/api.js";
import { useAuth } from "../context/AuthContext.jsx";

// Phase 5 onboarding form.
// - On open it asks the backend for the demo student's profile.
//   Found -> the form is in EDIT mode (PUT). HTTP 404 -> CREATE mode (POST).
// - Nothing is considered saved until the backend replies successfully.
const LANGUAGE_OPTIONS = ["Java", "Python", "C", "C++", "JavaScript", "SQL"];
const DIFFICULTY_OPTIONS = [
  "DSA",
  "SQL JOINs",
  "Aptitude",
  "Java OOP",
  "Python fundamentals",
  "Recursion",
  "Operating Systems",
  "Interview communication",
];
const ROLE_OPTIONS = [
  "Software Developer",
  "Java Developer",
  "Python Developer",
  "Full-Stack Developer",
  "Data Analyst",
  "Other",
];

const EMPTY_FORM = {
  name: "",
  college_name: "",
  degree_and_department: "",
  current_semester: "",
  expected_graduation_year: "",
  cgpa: "",
  target_role: "",
  programming_languages: [],
  current_skills_text: "",
  difficult_topics: [],
  preparation_goals_text: "",
  explanation_style: "simple",
  learning_method: "examples",
  study_time_minutes: 60,
};

function toTextList(text) {
  return text
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function toNumberOrNull(value) {
  if (value === "" || value === null || value === undefined) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

export default function OnboardingPage() {
  const { userId, user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY_FORM);
  const [isEditing, setIsEditing] = useState(false);
  const [loadingProfile, setLoadingProfile] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [loadWarning, setLoadWarning] = useState("");

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const profile = await getProfile(userId);
        if (cancelled) return;
        setIsEditing(true);
        setForm({
          name: profile.name || "",
          college_name: profile.college_name || "",
          degree_and_department: profile.degree_and_department || "",
          current_semester: profile.current_semester ?? "",
          expected_graduation_year: profile.expected_graduation_year ?? "",
          cgpa: profile.cgpa ?? "",
          target_role: profile.target_role || "",
          programming_languages: profile.programming_languages || [],
          current_skills_text: (profile.current_skills || []).join(", "),
          difficult_topics: profile.difficult_topics || [],
          preparation_goals_text: (profile.preparation_goals || []).join(", "),
          explanation_style: profile.explanation_style || "simple",
          learning_method: profile.learning_method || "examples",
          study_time_minutes: profile.study_time_minutes || 60,
        });
      } catch (err) {
        if (cancelled) return;
        if (err.status === 404) {
          setIsEditing(false); // no profile yet -> create mode, prefilled with account name
          setForm((prev) => ({ ...prev, name: prev.name || user?.name || "" }));
        } else {
          setIsEditing(false);
          setLoadWarning(
            `Could not load an existing profile (${err.message}). You can still fill the form; saving will tell you if the backend is unreachable.`,
          );
        }
      } finally {
        if (!cancelled) setLoadingProfile(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  function updateField(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function toggleListValue(field, value) {
    setForm((prev) => ({
      ...prev,
      [field]: prev[field].includes(value)
        ? prev[field].filter((item) => item !== value)
        : [...prev[field], value],
    }));
  }

  function validateClient() {
    if (!form.name.trim()) return "Student name is required.";
    if (!form.target_role) return "Please choose a target role.";
    const cgpa = toNumberOrNull(form.cgpa);
    if (cgpa !== null && (cgpa < 0 || cgpa > 10)) return "CGPA must be between 0 and 10.";
    const semester = toNumberOrNull(form.current_semester);
    if (semester !== null && (semester < 1 || semester > 12)) return "Semester must be between 1 and 12.";
    const year = toNumberOrNull(form.expected_graduation_year);
    if (year !== null && (year < 2024 || year > 2035)) return "Graduation year must be between 2024 and 2035.";
    return "";
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const validationError = validateClient();
    if (validationError) {
      setError(validationError);
      return;
    }
    setError("");
    setSaving(true);

    const payload = {
      name: form.name.trim(),
      college_name: form.college_name.trim(),
      degree_and_department: form.degree_and_department.trim(),
      current_semester: toNumberOrNull(form.current_semester),
      expected_graduation_year: toNumberOrNull(form.expected_graduation_year),
      cgpa: toNumberOrNull(form.cgpa),
      target_role: form.target_role,
      programming_languages: form.programming_languages,
      current_skills: toTextList(form.current_skills_text),
      difficult_topics: form.difficult_topics,
      preparation_goals: toTextList(form.preparation_goals_text),
      explanation_style: form.explanation_style,
      learning_method: form.learning_method,
      study_time_minutes: Number(form.study_time_minutes),
    };

    try {
      if (isEditing) {
        await updateProfile(userId, payload);
      } else {
        await createProfile({ user_id: userId, ...payload });
      }
      navigate("/dashboard", {
        state: { profileSaved: isEditing ? "updated" : "created" },
      });
    } catch (err) {
      // Real backend error (validation, duplicate, DB down) — show it, save nothing locally.
      setError(err.message || "Saving failed. Please try again.");
    } finally {
      setSaving(false);
    }
  }

  const graduationYears = Array.from({ length: 12 }, (_, i) => new Date().getFullYear() + i);

  return (
    <main className="page">
      <div className="page-head">
        <h2>
          <UserPlus size={24} aria-hidden /> Student Onboarding
        </h2>
        <p>
          {isEditing
            ? "Your saved profile was loaded from MongoDB — edit any field and save to update it."
            : "Tell PrepMate about your studies and placement goals. Your answers are saved to your account in MongoDB."}{" "}
          You are logged in as <strong>{user?.name}</strong> ({user?.email}).
        </p>
      </div>

      {loadWarning && (
        <div className="notice" role="alert" style={{ marginBottom: 16 }}>
          <Info size={19} />
          <p>{loadWarning}</p>
        </div>
      )}
      {error && (
        <div className="notice notice-error" role="alert" style={{ marginBottom: 16 }}>
          <Info size={19} />
          <p>{error}</p>
        </div>
      )}

      <form className="card form-card" onSubmit={handleSubmit} noValidate>
        <h3>Basic education details</h3>
        <div className="form-grid">
          <label className="field">
            Student name *
            <input value={form.name} onChange={(e) => updateField("name", e.target.value)} placeholder="Your full name" required />
          </label>
          <label className="field">
            College name
            <input value={form.college_name} onChange={(e) => updateField("college_name", e.target.value)} placeholder="Your college" />
          </label>
          <label className="field">
            Degree and department
            <input value={form.degree_and_department} onChange={(e) => updateField("degree_and_department", e.target.value)} placeholder="e.g. B.Tech – Computer Science" />
          </label>
          <label className="field">
            Current semester
            <select value={form.current_semester} onChange={(e) => updateField("current_semester", e.target.value)}>
              <option value="">Select semester</option>
              {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
                <option key={n} value={n}>{n}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Expected graduation year
            <select value={form.expected_graduation_year} onChange={(e) => updateField("expected_graduation_year", e.target.value)}>
              <option value="">Select year</option>
              {graduationYears.map((y) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Current CGPA (0–10)
            <input type="number" step="0.01" min="0" max="10" value={form.cgpa} onChange={(e) => updateField("cgpa", e.target.value)} placeholder="e.g. 8.25" />
          </label>
        </div>

        <h3 className="form-section-title">Placement preparation details</h3>
        <div className="form-grid">
          <label className="field">
            Target role *
            <select value={form.target_role} onChange={(e) => updateField("target_role", e.target.value)} required>
              <option value="">Select target role</option>
              {ROLE_OPTIONS.map((role) => (
                <option key={role} value={role}>{role}</option>
              ))}
            </select>
          </label>
          <label className="field">
            Current technical skills (comma-separated)
            <input value={form.current_skills_text} onChange={(e) => updateField("current_skills_text", e.target.value)} placeholder="e.g. HTML, basic Java loops" />
          </label>
        </div>

        <fieldset className="field-group">
          <legend>Programming languages known</legend>
          <div className="checkbox-row">
            {LANGUAGE_OPTIONS.map((lang) => (
              <label key={lang} className="check-chip">
                <input
                  type="checkbox"
                  checked={form.programming_languages.includes(lang)}
                  onChange={() => toggleListValue("programming_languages", lang)}
                />
                {lang}
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset className="field-group">
          <legend>Topics you find difficult</legend>
          <div className="checkbox-row">
            {DIFFICULTY_OPTIONS.map((topic) => (
              <label key={topic} className="check-chip">
                <input
                  type="checkbox"
                  checked={form.difficult_topics.includes(topic)}
                  onChange={() => toggleListValue("difficult_topics", topic)}
                />
                {topic}
              </label>
            ))}
          </div>
        </fieldset>

        <label className="field">
          Placement preparation goals (comma-separated)
          <textarea
            rows={3}
            value={form.preparation_goals_text}
            onChange={(e) => updateField("preparation_goals_text", e.target.value)}
            placeholder="e.g. Crack product-based interviews, Improve SQL, Daily aptitude practice"
          />
        </label>

        <h3 className="form-section-title">Learning preferences</h3>
        <div className="form-grid">
          <fieldset className="field-group">
            <legend>Preferred explanation style</legend>
            {[
              ["simple", "Simple — short and easy"],
              ["detailed", "Detailed — full explanation"],
              ["step-by-step", "Step-by-step — one step at a time"],
            ].map(([value, label]) => (
              <label key={value} className="radio-row">
                <input type="radio" name="explanation_style" checked={form.explanation_style === value} onChange={() => updateField("explanation_style", value)} />
                {label}
              </label>
            ))}
          </fieldset>

          <fieldset className="field-group">
            <legend>Preferred learning method</legend>
            {[
              ["examples", "Examples first"],
              ["coding", "Coding practice"],
              ["theory", "Theory first"],
            ].map(([value, label]) => (
              <label key={value} className="radio-row">
                <input type="radio" name="learning_method" checked={form.learning_method === value} onChange={() => updateField("learning_method", value)} />
                {label}
              </label>
            ))}
          </fieldset>

          <label className="field">
            Available study time per day
            <select value={form.study_time_minutes} onChange={(e) => updateField("study_time_minutes", Number(e.target.value))}>
              <option value={30}>30 minutes</option>
              <option value={60}>1 hour</option>
              <option value={90}>1.5 hours</option>
              <option value={120}>2 hours</option>
              <option value={180}>3 hours</option>
            </select>
          </label>
        </div>

        <div className="form-actions">
          <button type="submit" className="btn" disabled={saving || loadingProfile}>
            <Save size={16} />
            {saving ? "Saving…" : loadingProfile ? "Loading your profile…" : isEditing ? "Update Profile" : "Save Profile"}
          </button>
          {isEditing && (
            <span className="pill pill-green">
              <CheckCircle2 size={13} aria-hidden /> Saved profile loaded — editing existing record
            </span>
          )}
        </div>
      </form>
    </main>
  );
}
