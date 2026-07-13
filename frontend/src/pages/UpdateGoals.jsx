// frontend/src/pages/UpdateGoals.jsx
// The lightweight replacement for "Retake Assessment". Unlike the full
// Onboarding wizard, this assumes the user already has a profile — age,
// experience, education, and skills are edited on the Profile page instead.
// This page asks: (1) target role, (2) optionally re-upload a resume,
// (3) career goals.

import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { AlertCircle } from "lucide-react";
import { runAnalysis, getAvailableRoles } from "../api/client";
import ResumeUpload from "../components/ResumeUpload";
import Logo from "../components/Logo";

// Same canonical list CompareRoles.jsx uses — kept as a fallback in case
// getAvailableRoles() hasn't resolved yet or the request fails.
const FALLBACK_ROLES = [
  "Data Analyst", "Software Developer", "Cybersecurity Analyst", "Cloud Engineer",
  "AI/ML Engineer", "DevOps Engineer", "IT Project Manager", "Network Engineer",
];

// Case-insensitively matches a candidate string (e.g. resume-parsed target
// role) against the canonical role list, returning the list's own casing.
// Returns null on no match, rather than forcing an invalid value into a
// controlled <select>.
function matchCanonicalRole(candidate, roleList) {
  if (!candidate) return null;
  const found = roleList.find(r => r.toLowerCase() === candidate.toLowerCase());
  return found || null;
}

// Client-side only, no LLM call — a soft, best-effort heuristic to catch
// the confusing case where someone types a role-sounding goal that doesn't
// match the Target Role dropdown, since goals text can never actually
// change target role (see submit() below). False positives/negatives here
// are low-stakes: this only ever shows an advisory note, it never blocks
// submission or alters what gets sent.
const GOALS_MAX_LEN = 500;

function detectGoalsRoleMismatch(goalsText, selectedRole, roleList) {
  if (!goalsText || !selectedRole) return null;
  const lower = goalsText.toLowerCase();

  // Case 1: goals explicitly names a DIFFERENT canonical role than the
  // dropdown — e.g. dropdown says "Cybersecurity Analyst" but goals say
  // "...transition into Software Developer...".
  const mentionedOther = roleList.find(r =>
    r.toLowerCase() !== selectedRole.toLowerCase() && lower.includes(r.toLowerCase())
  );
  if (mentionedOther) {
    return `Your goals mention "${mentionedOther}", but Target Role above is set to "${selectedRole}". ` +
           `If you meant to aim at ${mentionedOther} instead, change the dropdown, goals text alone won't do it.`;
  }

  // Case 2: goals express a "become/transition into X" intent where X isn't
  // any role this app supports at all — e.g. "become a designer". This is
  // exactly the scenario that originally motivated this check.
  const m = lower.match(/\b(?:become|becoming|be an?|transition (?:to|into)|move into|switch to)\s+(?:an?\s+)?([a-z][a-z\s/]{2,35}?)(?:[.,]|$|\bwithin\b|\bin\s+\d)/i);
  if (m) {
    const phrase = m[1].trim();
    const looksLikeAnyRole = roleList.some(r =>
      phrase.includes(r.toLowerCase()) || r.toLowerCase().includes(phrase)
    );
    if (!looksLikeAnyRole && phrase.length > 2) {
      return `Your goals mention wanting to become "${phrase}", which isn't one of the roles this app ` +
             `supports (${roleList.join(", ")}). Career goals shape pacing and focus only, they never ` +
             `change your target role, so this won't have any effect. Use the dropdown above for a supported role.`;
    }
  }

  return null;
}

export default function UpdateGoals() {
  const navigate = useNavigate();
  const cached = JSON.parse(localStorage.getItem("roadmap_result") || "{}");
  const existingProfile = cached.profile || {};

  const [roles, setRoles] = useState(FALLBACK_ROLES);
  // NEW — this dropdown is now the single authoritative source of target
  // role on this page (see submit() below). Previously the only way to
  // change target role here was via a resume upload the LLM had to guess a
  // role from, with the career goals text doing nothing at all despite
  // reading like it should. A validated <select> can't ever produce an
  // unsupported value, so no separate backend check is needed for it.
  const [targetRole, setTargetRole] = useState(existingProfile.target_role || FALLBACK_ROLES[0]);
  const [parsedProfile, setParsedProfile] = useState(null);
  const [goals, setGoals] = useState(existingProfile.goals || "");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  // NEW — see submit() below: confirms whether the target role actually
  // changed or stayed the same, since this page previously redirected
  // silently either way with zero feedback on which one happened.
  const [successMsg, setSuccessMsg] = useState("");
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  useEffect(() => {
    getAvailableRoles()
      .then(r => { if (r.data?.roles?.length) setRoles(r.data.roles); })
      .catch(() => {}); // fallback list is already set
  }, []);

  // Recomputed on every render — cheap regex/string work, no need for
  // memoization at this scale.
  const goalsMismatchWarning = detectGoalsRoleMismatch(goals, targetRole, roles);

  function handleResumeParsed(parsed) {
    setParsedProfile(parsed);
    // If the resume suggests a different (valid) role, pre-fill the
    // dropdown with it as a SUGGESTION — the user still sees it and can
    // change it before submitting, rather than it being silently applied.
    const matched = matchCanonicalRole(parsed?.target_role, roles);
    if (matched) setTargetRole(matched);
  }

  async function submit() {
    if (!goals.trim()) {
      setError("Let the AI know what you're aiming for before continuing.");
      return;
    }
    setLoading(true); setError(""); setSuccessMsg("");
    try {
      if (!user.user_id) { setError("Session error. Please sign in again."); setLoading(false); return; }

      // Use freshly parsed resume data where available, otherwise fall back
      // to the existing saved profile untouched. Target role no longer
      // comes from here at all — it comes from the dropdown above.
      const src = parsedProfile || {};
      const res = await runAnalysis({
        user_id:          String(user.user_id),
        current_role:     String(src.current_role || existingProfile.current_role || "Student"),
        current_skills:   Array.isArray(src.current_skills) && src.current_skills.length
                             ? src.current_skills
                             : (existingProfile.current_skills || []),
        target_role:      targetRole,
        experience_years: src.experience_years ?? existingProfile.experience_years ?? 0,
        education:        String(src.education || existingProfile.education || ""),
        goals:             String(goals),
      });

      // Comparing before/after is now backed by an actual validated
      // selection rather than an LLM guess, so this confirmation is
      // reliable in both directions: a real change always shows as one.
      const oldRole = existingProfile.target_role;
      const newRole = res.data?.profile?.target_role;
      const roleChanged = !!(oldRole && newRole && oldRole.toLowerCase() !== newRole.toLowerCase());

      localStorage.setItem("roadmap_result", JSON.stringify(res.data));
      localStorage.removeItem("jobs");

      setSuccessMsg(
        roleChanged
          ? `Target role updated to "${newRole}" (was "${oldRole}"). Redirecting…`
          : `Roadmap updated — target role stays "${newRole || oldRole || "unchanged"}". Redirecting…`
      );
      setTimeout(() => navigate("/"), 1800);
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "Update failed. Try again.");
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4 py-10">
      <div className="bg-white rounded-2xl border border-gray-200 shadow-lg w-full max-w-2xl">

        {/* Header */}
        <div className="px-8 pt-8 pb-6 border-b border-gray-100">
          <div className="flex items-center justify-between mb-1">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 flex items-center justify-center">
                <Logo size={40} />
              </div>
              <div>
                <span className="font-extrabold text-gray-900">CareerPath AI</span>
                <p className="text-xs text-gray-400 mt-0.5">Multi-Agent System</p>
              </div>
            </div>
            <button onClick={() => navigate("/profile")}
              className="text-xs font-bold px-4 py-2 rounded-xl bg-gray-100 text-gray-600
                         hover:bg-rose-50 hover:text-rose-600 transition-colors">
              ✕ Cancel
            </button>
          </div>
        </div>

        <div className="px-8 py-8 space-y-6">
          <div>
            <h2 className="text-xl font-extrabold text-gray-900 mb-1">
              Update your roadmap
            </h2>
            <p className="text-sm text-gray-500">
              Age, experience, education, and skills are edited on your{" "}
              <button onClick={() => navigate("/profile")} className="text-blue-600 underline font-semibold">
                Profile page
              </button>{" "}
              now. Here, you can change your target role, refresh your resume, and tell the
              AI what you're aiming for.
            </p>
          </div>

          {/* Target Role */}
          <div>
            <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
              Target Role
            </p>
            <select
              value={targetRole}
              onChange={e => setTargetRole(e.target.value)}
              className="w-full border border-gray-200 rounded-xl px-5 py-3 text-sm
                         bg-white text-gray-800 focus:outline-none focus:ring-2
                         focus:ring-blue-500">
              {roles.map(r => (
                <option key={r} value={r}>{r}</option>
              ))}
            </select>
            <p className="text-xs text-gray-400 mt-2">
              Change this to retarget your roadmap directly, no resume or job listing
              needed. To aim at a specific job posting instead (with its own required
              skills and salary), use "Set as Target" on a listing in Job Matches.
            </p>
          </div>

          {/* Optional resume re-upload */}
          <div>
            <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
              Refresh from resume <span className="text-gray-300">(optional)</span>
            </p>
            {/* FIX: ResumeUpload's "Upload a different file" link only reset
                its OWN internal display state (back to the empty drop
                zone) — it never had a way to tell this page to forget the
                resume it had already parsed. So a user could parse a
                resume, change their mind and "remove" it visually, then hit
                Update My Roadmap and have that discarded resume's data
                (target_role, skills, etc.) go through anyway, since
                parsedProfile below was never actually cleared. Wiring
                onReset here closes that gap — same pattern Onboarding.jsx
                already uses for its own resume upload. */}
            <ResumeUpload
              onParsed={handleResumeParsed}
              onReset={() => setParsedProfile(null)}
            />
            {parsedProfile && (
              <p className="text-xs text-emerald-600 font-semibold mt-2">
                Skills, education, and experience will be refreshed from this resume.
                {matchCanonicalRole(parsedProfile?.target_role, roles) &&
                  " Target role above has been updated to match — feel free to change it."}
              </p>
            )}
          </div>

          {/* Goals */}
          <div>
            <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
              What are your career goals?
            </p>
            <textarea rows={4} value={goals}
              maxLength={GOALS_MAX_LEN}
              onChange={e => setGoals(e.target.value)}
              placeholder="e.g. I want to transition into this role within 6 months while working full-time..."
              className="w-full border border-gray-200 rounded-xl px-5 py-4 text-sm
                         focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none" />
            <div className="flex items-start justify-between gap-4 mt-2">
              <p className="text-xs text-gray-400">
                This shapes your roadmap's pacing and focus, be as specific as you like
                about timeframes or areas you want to prioritise. It does not set your
                target role, use the dropdown above for that.
              </p>
              <span className="text-xs text-gray-300 flex-shrink-0 tabular-nums">
                {goals.length}/{GOALS_MAX_LEN}
              </span>
            </div>
            {/* NEW — client-side only, no LLM call: a soft heads-up when the
                goals text reads like it's naming a role, since goals can
                never actually change target role (see submit()). Purely
                advisory — never blocks submission, never alters what gets
                sent, just tells you upfront rather than leaving you to
                wonder afterwards why nothing about your target changed. */}
            {goalsMismatchWarning && (
              <div className="bg-amber-50 border border-amber-200 text-amber-700 text-xs
                              rounded-xl px-4 py-3 mt-3 leading-relaxed">
                {goalsMismatchWarning}
              </div>
            )}
          </div>

          {error && (
            <div className="bg-red-50 border border-red-200 text-red-600 text-sm
                            rounded-xl px-4 py-3 font-medium flex items-center gap-2">
              <AlertCircle size={15} className="flex-shrink-0" />{error}
            </div>
          )}

          {successMsg && (
            <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 text-sm
                            rounded-xl px-4 py-3 font-medium flex items-center gap-2">
              <span className="w-4 h-4 border-2 border-emerald-300 border-t-emerald-600
                               rounded-full animate-spin flex-shrink-0" />
              {successMsg}
            </div>
          )}

          <div className="flex justify-end pt-2">
            <button onClick={submit} disabled={loading}
              className="px-8 py-3 text-sm font-bold text-white bg-blue-600
                         hover:bg-blue-700 rounded-xl transition-colors disabled:opacity-50
                         flex items-center gap-2 shadow-sm shadow-blue-200">
              {loading ? (
                <>
                  <span className="w-4 h-4 border-2 border-white border-t-transparent
                                   rounded-full animate-spin" />
                  Updating roadmap...
                </>
              ) : "Update My Roadmap"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}