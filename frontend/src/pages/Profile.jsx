import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { updateProfile, updateProfileFields, classifyEntry } from "../api/client";
import { Eye, EyeOff, Lock } from "lucide-react";

// Same preset list used in Onboarding.jsx Step 5 — kept in sync manually.
// current_role is editable here since it directly feeds background_relevance
// (which affects both roadmap pacing and job-matching seniority, see
// roadmap_agent.py/job_recommender_agent.py), so a wrong or stale value
// needs to be correctable after onboarding. Matches Onboarding.jsx's list
// exactly, so a user sees the same categories in both places.
const BACKGROUNDS = [
  "Computer Science / IT Student",
  "Fresh Graduate (IT/CS)",
  "Working Professional (IT)",
  "Career Changer (Non-IT)",
  "Engineer (Non-Software)",
  "Business / Management",
  "Other",
];

// Matches the backend's cap (analyze.py's UpdateProfileFieldsRequest,
// Field(..., ge=0, le=50)) and the same validation approach used in
// Onboarding.jsx -- a real message below the box, not a silent clamp,
// so a typo (e.g. an extra zero) is surfaced rather than silently
// rewritten to the nearest valid value.
const MAX_EXPERIENCE_YEARS = 50;

function validateExperienceYears(raw) {
  if (raw === "" || raw === null || raw === undefined) return "Enter years of experience (0 if none).";
  const n = Number(raw);
  if (isNaN(n)) return "Enter a valid number.";
  if (n < 0) return "Years of experience cannot be negative.";
  if (!Number.isInteger(n)) return "Enter a whole number of years.";
  if (n > MAX_EXPERIENCE_YEARS) return `Years of experience cannot exceed ${MAX_EXPERIENCE_YEARS}.`;
  return null;
}

// Determines whether a stored current_role matches one of the fixed
// categories, or is a custom "Other" description (e.g. free text typed at
// Onboarding). Used so editing an existing "Other" value correctly shows
// "Other" selected with the real text pre-filled in its own box, instead
// of just appearing as a mystery extra dropdown option with no way to
// then type something new.
function splitStoredRole(storedRole) {
  if (!storedRole) return { currentRole: "", otherRoleText: "" };
  if (BACKGROUNDS.includes(storedRole)) return { currentRole: storedRole, otherRoleText: "" };
  return { currentRole: "Other", otherRoleText: storedRole };
}

const SKILLS = [
  "Python","SQL","Java","JavaScript","C++","R","MATLAB","Excel",
  "Tableau","Power BI","Machine Learning","Deep Learning","TensorFlow",
  "PyTorch","React","Node.js","Docker","Kubernetes","AWS","Azure",
  "Linux","Git","CI/CD","Networking basics","Agile","Scrum","Jira",
  "Project planning","Risk management","TCP/IP","Firewalls",
  "Cybersecurity basics","Statistics",
];

export default function Profile() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [editing, setEditing] = useState(false);
  const [saving,  setSaving]  = useState(false);
  const [msg,     setMsg]     = useState({ text:"", type:"" });
  const [form,    setForm]    = useState({ name:"", email:"", current_password:"", new_password:"", confirm:"" });
  const [showPw,  setShowPw]  = useState({ current:false, newPw:false, confirm:false });
  // Whether the "Change Password" section is expanded inside the edit form
  const [changingPw, setChangingPw] = useState(false);

  const [editingSkills, setEditingSkills] = useState(false);
  const [savingSkills,  setSavingSkills]  = useState(false);
  const [skillsMsg,     setSkillsMsg]     = useState({ text:"", type:"" });
  const [skillsForm,    setSkillsForm]    = useState({ currentRole:"", otherRoleText:"", skills:[], expYears:0, education:"", certifications:[] });
  const [customSkill,   setCustomSkill]   = useState("");
  const [customCert,    setCustomCert]    = useState("");
  const [customEntryError, setCustomEntryError] = useState("");
  // Holds { text, from, to, resetInput } while the mismatch confirmation
  // dialog is open — see addEntry() below. Same shape and same backend
  // classifier as Onboarding.jsx, kept consistent rather than maintaining
  // a second, separately-drifting pattern list client-side.
  const [mismatchDialog, setMismatchDialog] = useState(null);
  // Holds { text, category, resetInput } while the "not a recognised
  // skill/certification at all" dialog is open — see addEntry() below.
  // Distinct from mismatchDialog: mismatch means "this belongs in the
  // OTHER box", invalid means "this doesn't belong in either box".
  const [invalidEntryDialog, setInvalidEntryDialog] = useState(null);
  const [classifying, setClassifying] = useState(false);

  // Same validation as Onboarding.jsx — catches a stray single character
  // before it can be added as a "skill" and flow into downstream AI prompts.
  function validateCustomEntry(raw) {
    const s = raw.trim();
    if (!s) return "Can't be empty.";
    if (s.length < 2) return "Too short — enter at least 2 characters.";
    if (s.length > 60) return "Too long — keep it under 60 characters.";
    if (!/[a-zA-Z]/.test(s)) return "Must contain at least one letter.";
    return null;
  }

  const user = JSON.parse(localStorage.getItem("user") || "{}");

  useEffect(() => {
    const c = localStorage.getItem("roadmap_result");
    if (!c) { navigate("/onboarding"); return; }
    const parsed = JSON.parse(c);
    setData(parsed);
    setForm(f => ({ ...f, name: user.name, email: user.email }));
    setSkillsForm({
      ...splitStoredRole(parsed.profile?.current_role),
      skills:   parsed.profile?.current_skills || [],
      expYears: parsed.profile?.experience_years ?? 0,
      education: parsed.profile?.education || "",
      certifications: parsed.profile?.certifications || [],
    });
  }, []);

  // Shared helper: FastAPI's 422 validation errors arrive as an ARRAY of
  // {loc, msg} objects, not a string — code that only checks
  // `typeof d === "string"` (as this used to) silently swallows the real
  // reason and shows a useless generic message. Onboarding.jsx already
  // handled this correctly; Profile.jsx's two save handlers did not.
  function formatApiError(err, fallback) {
    const d = err.response?.data?.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) return d.map(e => `${e.loc?.slice(-1)?.[0]}: ${e.msg}`).join(", ");
    return fallback;
  }

  async function handleSave(e) {
    e.preventDefault();
    if (form.new_password && form.new_password !== form.confirm) {
      setMsg({ text:"Passwords do not match.", type:"error" }); return;
    }
    // Mirrors the backend's 8-character minimum (database.py).
    if (form.new_password && form.new_password.length < 8) {
      setMsg({ text:"New password must be at least 8 characters.", type:"error" }); return;
    }
    setSaving(true); setMsg({ text:"", type:"" });
    try {
      const payload = { user_id: user.user_id, name: form.name, email: form.email };
      if (form.new_password) { payload.current_password = form.current_password; payload.new_password = form.new_password; }
      const res = await updateProfile(payload);
      localStorage.setItem("user", JSON.stringify({ ...user, ...res.data }));
      // Sidebar.jsx listens for this event and re-reads localStorage when
      // it fires, since it only reads localStorage once at render time.
      window.dispatchEvent(new Event("user-updated"));
      setMsg({ text:"Profile updated successfully.", type:"success" });
      setEditing(false);
      setForm(f => ({ ...f, current_password:"", new_password:"", confirm:"" }));
    } catch(err) {
      setMsg({ text: formatApiError(err, "Update failed."), type:"error" });
    }
    setSaving(false);
  }

  function toggleSkill(s) {
    setSkillsForm(f => ({
      ...f, skills: f.skills.includes(s) ? f.skills.filter(x=>x!==s) : [...f.skills, s]
    }));
  }

  // Calls the same backend hybrid classifier Onboarding.jsx uses (fixed
  // pattern list first, LLM fallback only for genuinely ambiguous terms —
  // see analyze.py's /classify-entry) to check whether an entry belongs
  // in the box it was typed into (Skills vs Certifications), opening a
  // confirmation dialog on a mismatch instead of silently accepting it.
  //
  // The classifier can also return "invalid" for terms that aren't a real
  // skill or certification at all (e.g. gibberish like "abc"), surfaced
  // here as `valid: false`. That's a different situation from a mismatch
  // (which box does this belong in), so it gets its own dialog rather
  // than being folded into the mismatch one.
  async function addEntry(rawText, category, resetInput) {
    const s = rawText.trim();
    const err = validateCustomEntry(s);
    if (err) { setCustomEntryError(err); return; }

    setClassifying(true);
    setCustomEntryError("");
    try {
      const res = await classifyEntry(s, category);
      const { mismatch, detected_category, valid } = res.data;

      if (valid === false) {
        setInvalidEntryDialog({ text: s, category, resetInput });
        setClassifying(false);
        return;
      }

      if (mismatch) {
        setMismatchDialog({ text: s, from: category, to: detected_category, resetInput });
        setClassifying(false);
        return;
      }
    } catch (e) {
      // Fails open: if the classification call itself fails (network
      // issue, API down), don't block the user from adding their entry —
      // fall through and add it as originally intended, same fail-open
      // behaviour as the backend's own LLM-fallback failure case.
      console.warn("classify-entry request failed, adding without check:", e);
    }
    setClassifying(false);
    commitEntry(s, category);
    resetInput();
  }

  function commitEntry(text, category) {
    if (category === "skill") {
      setSkillsForm(f => f.skills.includes(text) ? f : { ...f, skills: [...f.skills, text] });
    } else {
      setSkillsForm(f => f.certifications.includes(text) ? f : { ...f, certifications: [...f.certifications, text] });
    }
  }

  function resolveMismatch(moveIt) {
    if (!mismatchDialog) return;
    const { text, from, to, resetInput } = mismatchDialog;
    commitEntry(text, moveIt ? to : from);
    resetInput();
    setMismatchDialog(null);
  }

  // addAnyway=false just clears the input so the user can retype it;
  // addAnyway=true commits the term to its originally-intended category
  // despite the classifier not recognising it as a real skill/certification.
  function resolveInvalidEntry(addAnyway) {
    if (!invalidEntryDialog) return;
    const { text, category, resetInput } = invalidEntryDialog;
    if (addAnyway) {
      commitEntry(text, category);
    }
    resetInput();
    setInvalidEntryDialog(null);
  }

  function addCustomSkill() {
    addEntry(customSkill, "skill", () => setCustomSkill(""));
  }

  function removeCertification(c) {
    setSkillsForm(f => ({ ...f, certifications: f.certifications.filter(x => x !== c) }));
  }

  function addCustomCert() {
    addEntry(customCert, "certification", () => setCustomCert(""));
  }

  function cancelSkillsEdit() {
    setSkillsForm({
      ...splitStoredRole(data.profile?.current_role),
      skills:   data.profile?.current_skills || [],
      expYears: data.profile?.experience_years ?? 0,
      education: data.profile?.education || "",
      certifications: data.profile?.certifications || [],
    });
    setEditingSkills(false);
    setSkillsMsg({ text:"", type:"" });
  }

  async function saveSkillsEdit() {
    setSavingSkills(true); setSkillsMsg({ text:"", type:"" });
    try {
      const resolvedRole = (skillsForm.currentRole === "Other" && skillsForm.otherRoleText.trim())
        ? skillsForm.otherRoleText.trim()
        : skillsForm.currentRole;
      const res = await updateProfileFields({
        user_id:          user.user_id,
        current_role:     resolvedRole,
        current_skills:   skillsForm.skills,
        experience_years: skillsForm.expYears === "" ? 0 : skillsForm.expYears,
        education:        skillsForm.education,
        certifications:   skillsForm.certifications,
      });
      localStorage.setItem("roadmap_result", JSON.stringify(res.data));
      localStorage.removeItem("jobs"); // skills changed — job matches need refetching
      setData(res.data);
      setEditingSkills(false);
      setSkillsMsg({ text:"Updated! Your skill gap and roadmap have been recalculated.", type:"success" });
    } catch(err) {
      setSkillsMsg({ text: formatApiError(err, "Update failed. Try again."), type:"error" });
    }
    setSavingSkills(false);
  }

  // Doesn't clear roadmap_result/jobs from localStorage before navigating —
  // Onboarding's submit() already overwrites roadmap_result once a new
  // analysis succeeds, so the old one stays valid as a fallback until then,
  // and the user isn't bounced back here with nothing cached if they back
  // out of onboarding.
  function retake() { navigate("/update-goals"); }

  if (!data) return null;
  const { profile, skill_gap, market_data, roadmap } = data;
  const totalWeeks = roadmap?.roadmap?.reduce((s,p) => s+(p.estimated_weeks||0), 0) || 0;
  const matchScore = 100 - (skill_gap?.gap_percentage||0);
  const cu = JSON.parse(localStorage.getItem("user") || "{}");
  const initials = cu.name?.split(" ").map(w=>w[0]).join("").slice(0,2).toUpperCase() || "??";
  // Recomputed on every render — cheap at this scale, no memoization needed.
  const expYearsError = validateExperienceYears(skillsForm.expYears);
  const demand = (market_data?.demand_trend||"").replace(/-/g," ").replace(/\b\w/g,c=>c.toUpperCase());

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">My Profile</h1>
        <p className="text-sm text-gray-400 mt-1">Your career snapshot and account details</p>
      </div>

      {/* Hero */}
      <div className="bg-gradient-to-br from-blue-600 to-indigo-700 rounded-2xl p-8 text-white
                      shadow-xl shadow-blue-100">
        <div className="flex items-center gap-6">
          <div className="w-18 h-18 w-20 h-20 bg-white/20 rounded-2xl flex items-center justify-center
                          text-3xl font-extrabold border border-white/30 flex-shrink-0">
            {initials}
          </div>
          <div>
            <h2 className="text-2xl font-extrabold">{cu.name}</h2>
            <p className="text-blue-200 mt-1">{cu.email}</p>
            <div className="flex flex-wrap gap-2 mt-3">
              {[
                `${profile?.experience_years} yrs experience`,
                `${profile?.current_skills?.length} skills`,
                `${totalWeeks} week roadmap`,
                cu.role==="admin" ? "Admin" : "User"
              ].map(t => (
                <span key={t} className="bg-white/15 border border-white/20 text-white text-xs
                                         font-semibold px-3 py-1.5 rounded-full">{t}</span>
              ))}
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-6">
        {/* Career transition */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <h3 className="font-bold text-gray-900 mb-6">Career Transition</h3>
          <div className="flex items-center gap-3 mb-6">
            <div className="flex-1 bg-gray-50 border border-gray-200 rounded-xl p-4 text-center">
              <p className="text-xs text-gray-400 mb-2">Current</p>
              <p className="font-bold text-sm text-gray-900">{profile?.current_role}</p>
            </div>
            <div className="text-gray-300 text-2xl">→</div>
            <div className="flex-1 bg-blue-600 rounded-xl p-4 text-center">
              <p className="text-xs text-blue-200 mb-2">Target</p>
              <p className="font-bold text-sm text-white">
                {profile?.target_job_title || profile?.target_role}
              </p>
              {profile?.target_company && (
                <p className="text-xs text-blue-200 mt-0.5">{profile.target_company}</p>
              )}
              {profile?.target_job_title && profile.target_job_title !== profile?.target_role && (
                <p className="text-[10px] text-blue-300 mt-1">(tracked as {profile.target_role})</p>
              )}
            </div>
          </div>
          <div className="mb-6">
            <div className="flex justify-between text-xs text-gray-500 mb-2">
              <span>Role Match Progress</span>
              <span className="font-extrabold text-blue-600">{matchScore}%</span>
            </div>
            <div className="h-3 bg-gray-100 rounded-full overflow-hidden">
              <div className="h-3 bg-gradient-to-r from-blue-500 to-blue-600 rounded-full"
                style={{width:`${matchScore}%`}} />
            </div>
          </div>
          <div className="pt-5 border-t border-gray-100">
            <p className="text-xs text-gray-400 mb-3">
              Refresh your resume or update your career goals?
            </p>
            <button onClick={retake}
              className="w-full border-2 border-dashed border-blue-200 text-blue-600
                         hover:bg-blue-50 rounded-xl py-3 text-xs font-bold transition-colors">
              Retake Assessment
            </button>
          </div>
        </div>

        {/* Market */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <h3 className="font-bold text-gray-900 mb-6">Market Overview</h3>
          <div className="grid grid-cols-2 gap-3">
            {[
              { l:"Avg Salary", v:`MYR ${(skill_gap?.avg_salary_myr ?? market_data?.avg_salary_myr ?? 0).toLocaleString()}` },
              { l:"Demand",     v:demand },
              { l:"Roadmap",    v:`${totalWeeks} weeks` },
              { l:"Skill Gap",  v:`${skill_gap?.gap_percentage}%` },
            ].map(i => (
              <div key={i.l} className="bg-gray-50 border border-gray-100 rounded-xl p-4">
                <p className="text-xs text-gray-400 mb-1">{i.l}</p>
                <p className="font-bold text-gray-900 text-sm">{i.v}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Skills + Career Profile */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <div className="flex items-center justify-between mb-1">
            <h3 className="font-bold text-gray-900">Career Profile</h3>
            <button onClick={() => editingSkills ? cancelSkillsEdit() : setEditingSkills(true)}
              className={`text-xs font-bold px-4 py-2 rounded-xl transition-colors
                ${editingSkills ? "bg-gray-100 text-gray-600"
                                : "bg-blue-600 text-white hover:bg-blue-700"}`}>
              {editingSkills ? "Cancel" : "Edit"}
            </button>
          </div>
          <p className="text-xs text-gray-400 mb-5">
            {editingSkills
              ? "Saving recalculates your skill gap and roadmap automatically."
              : `${profile?.current_skills?.length || 0} skills in your profile`}
          </p>

          {skillsMsg.text && (
            <div className={`mb-5 text-sm rounded-xl px-4 py-3 font-medium
              ${skillsMsg.type==="success" ? "bg-emerald-50 border border-emerald-200 text-emerald-800"
                                          : "bg-rose-50 border border-rose-200 text-rose-700"}`}>
              {skillsMsg.text}
            </div>
          )}

          {!editingSkills ? (
            <>
              <div className="grid grid-cols-2 gap-3 mb-3">
                <div className="bg-gray-50 border border-gray-100 rounded-xl p-4">
                  <p className="text-xs text-gray-400 mb-1">Current Role</p>
                  <p className="font-bold text-gray-900 text-sm truncate">{profile?.current_role || "—"}</p>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3 mb-5">
                <div className="bg-gray-50 border border-gray-100 rounded-xl p-4">
                  <p className="text-xs text-gray-400 mb-1">Experience</p>
                  <p className="font-bold text-gray-900 text-sm">{profile?.experience_years} years</p>
                </div>
                <div className="bg-gray-50 border border-gray-100 rounded-xl p-4">
                  <p className="text-xs text-gray-400 mb-1">Education</p>
                  <p className="font-bold text-gray-900 text-sm truncate">{profile?.education || "—"}</p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {profile?.current_skills?.map(s => (
                  <span key={s} className="bg-gray-50 border border-gray-200 text-gray-700
                                           text-xs font-semibold px-3 py-1.5 rounded-full">
                    {s}
                  </span>
                ))}
              </div>
              {profile?.certifications?.length > 0 && (
                <div className="mt-5 pt-5 border-t border-gray-100">
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
                    Certifications You Hold
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {profile.certifications.map(c => (
                      <span key={c} className="bg-emerald-50 border border-emerald-200 text-emerald-700
                                               text-xs font-semibold px-3 py-1.5 rounded-full">
                        {c}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </>
          ) : (
            <div className="space-y-5">
              <div>
                <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">
                  Current role
                </label>
                <select value={skillsForm.currentRole}
                  onChange={e => setSkillsForm(f=>({...f, currentRole:e.target.value}))}
                  className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm
                             focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white">
                  <option value="" disabled>Select your current background...</option>
                  {BACKGROUNDS.map(bg => (
                    <option key={bg} value={bg}>{bg}</option>
                  ))}
                </select>
                {/* Follow-up text box for "Other", matching Onboarding.jsx's
                    equivalent field. Pre-fills with the existing custom
                    text when editing a profile that already has one (see
                    splitStoredRole above), rather than showing it blank. */}
                {skillsForm.currentRole === "Other" && (
                  <input type="text" value={skillsForm.otherRoleText}
                    onChange={e => setSkillsForm(f=>({...f, otherRoleText:e.target.value}))}
                    placeholder="e.g. Freelance graphic designer transitioning into tech"
                    className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm mt-2
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                )}
                <p className="text-xs text-gray-400 mt-1.5">
                  Affects roadmap pacing and job-match seniority, update this if your
                  background has genuinely changed since you last set it.
                </p>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">
                    Years of experience
                  </label>
                  {/* The HTML max attribute alone doesn't block invalid
                      input on this page (no native form submit to trigger
                      it), so a real validation message appears below the
                      box instead, and Save is disabled while it's showing. */}
                  <input type="number" min="0" max={MAX_EXPERIENCE_YEARS} value={skillsForm.expYears}
                    onChange={e => setSkillsForm(f=>({...f, expYears: e.target.value === "" ? "" : +e.target.value}))}
                    className={`w-full border rounded-xl px-4 py-3 text-sm
                               focus:outline-none focus:ring-2 transition-all
                               ${expYearsError
                                 ? "border-rose-300 focus:ring-rose-400"
                                 : "border-gray-200 focus:ring-blue-500"}`} />
                  {expYearsError && (
                    <p className="text-xs text-rose-500 font-medium mt-1.5">{expYearsError}</p>
                  )}
                </div>
                <div>
                  <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">
                    Highest education
                  </label>
                  <input type="text" value={skillsForm.education}
                    onChange={e => setSkillsForm(f=>({...f, education:e.target.value}))}
                    className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                </div>
              </div>

              <div>
                <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">
                  Skills <span className="text-blue-600">({skillsForm.skills.length} selected)</span>
                </label>
                <div className="flex flex-wrap gap-2 max-h-44 overflow-y-auto pr-1 mb-3 border
                                border-gray-100 rounded-xl p-3 bg-gray-50">
                  {SKILLS.map(skill => {
                    const sel = skillsForm.skills.includes(skill);
                    return (
                      <button key={skill} onClick={() => toggleSkill(skill)}
                        className={`px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-all
                                    ${sel ? "bg-blue-600 text-white border-blue-600"
                                          : "bg-white text-gray-600 border-gray-300 hover:border-blue-400"}`}>
                        {sel ? "✓ " : ""}{skill}
                      </button>
                    );
                  })}
                </div>

                {skillsForm.skills.filter(s => !SKILLS.includes(s)).length > 0 && (
                  <div className="flex flex-wrap gap-2 mb-3">
                    {skillsForm.skills.filter(s => !SKILLS.includes(s)).map(s => (
                      <button key={s} onClick={() => toggleSkill(s)}
                        className="bg-violet-50 text-violet-700 border border-violet-200 text-xs
                                   font-semibold px-3 py-1.5 rounded-full hover:bg-violet-100">
                        {s} ✕
                      </button>
                    ))}
                  </div>
                )}

                <div className="flex gap-2">
                  <input type="text" value={customSkill}
                    onChange={e=>{ setCustomSkill(e.target.value); setCustomEntryError(""); }}
                    onKeyDown={e => { if (e.key==="Enter") { e.preventDefault(); addCustomSkill(); } }}
                    placeholder="Add a skill we missed..."
                    className="flex-1 border border-gray-200 rounded-xl px-4 py-2.5 text-sm
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                  <button onClick={addCustomSkill} disabled={!customSkill.trim() || classifying}
                    className="px-4 py-2.5 bg-gray-100 hover:bg-gray-200 disabled:opacity-40
                               text-gray-700 rounded-xl text-xs font-bold transition-colors">
                    {classifying ? "Checking..." : "Add"}
                  </button>
                </div>
                {customEntryError && (
                  <p className="text-xs text-rose-500 font-medium mt-1.5">{customEntryError}</p>
                )}
              </div>

              <div>
                <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">
                  Certifications you hold <span className="text-blue-600">({skillsForm.certifications.length})</span>
                </label>
                <p className="text-[11px] text-gray-400 mb-3">
                  Only real, named credentials (e.g. CompTIA Security+), not general skills.
                </p>
                {skillsForm.certifications.length > 0 && (
                  <div className="flex flex-wrap gap-2 mb-3">
                    {skillsForm.certifications.map(c => (
                      <button key={c} onClick={() => removeCertification(c)}
                        className="bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs
                                   font-semibold px-3 py-1.5 rounded-full hover:bg-emerald-100">
                        {c} ✕
                      </button>
                    ))}
                  </div>
                )}
                <div className="flex gap-2">
                  <input type="text" value={customCert}
                    onChange={e=>{ setCustomCert(e.target.value); setCustomEntryError(""); }}
                    onKeyDown={e => { if (e.key==="Enter") { e.preventDefault(); addCustomCert(); } }}
                    placeholder="Add a certification (e.g. AWS Certified Solutions Architect)..."
                    className="flex-1 border border-gray-200 rounded-xl px-4 py-2.5 text-sm
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                  <button onClick={addCustomCert} disabled={!customCert.trim() || classifying}
                    className="px-4 py-2.5 bg-gray-100 hover:bg-gray-200 disabled:opacity-40
                               text-gray-700 rounded-xl text-xs font-bold transition-colors">
                    {classifying ? "Checking..." : "Add"}
                  </button>
                </div>
                {customEntryError && (
                  <p className="text-xs text-rose-500 font-medium mt-1.5">{customEntryError}</p>
                )}
              </div>

              <button onClick={saveSkillsEdit} disabled={savingSkills || !!expYearsError}
                className="w-full bg-blue-600 hover:bg-blue-700 text-white rounded-xl py-3
                           text-sm font-bold transition-colors disabled:opacity-50">
                {savingSkills ? "Recalculating roadmap..." : "Save & Recalculate"}
              </button>
            </div>
          )}
        </div>

        {/* Account */}
        <div className="bg-white rounded-2xl border-2 border-blue-200 shadow-sm p-7">
          <div className="flex items-center justify-between mb-6">
            <h3 className="font-bold text-gray-900">👤 Account Details</h3>
            <button onClick={() => {
              setEditing(!editing);
              setMsg({text:"",type:""});
              setChangingPw(false);
              setShowPw({current:false,newPw:false,confirm:false});
              setForm(f => ({...f, current_password:"", new_password:"", confirm:""}));
            }}
              className={`text-xs font-bold px-4 py-2 rounded-xl transition-colors
                ${editing ? "bg-gray-100 text-gray-600"
                          : "bg-blue-600 text-white hover:bg-blue-700"}`}>
              {editing ? "Cancel" : "Edit Profile"}
            </button>
          </div>

          {msg.text && (
            <div className={`mb-5 text-sm rounded-xl px-4 py-3 font-medium
              ${msg.type==="success" ? "bg-emerald-50 border border-emerald-200 text-emerald-800"
                                    : "bg-rose-50 border border-rose-200 text-rose-700"}`}>
              {msg.text}
            </div>
          )}

          {!editing ? (
            <div>
              {[{ l:"Name", v:cu.name }, { l:"Email", v:cu.email },
                { l:"Role", v:cu.role==="admin"?"Admin":"User" }].map(f => (
                <div key={f.l} className="flex justify-between py-4 border-b border-gray-100 last:border-0">
                  <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">{f.l}</span>
                  <span className="text-sm font-semibold text-gray-800">{f.v}</span>
                </div>
              ))}
              <p className="text-xs text-blue-600 bg-blue-50 border border-blue-100 rounded-xl
                            px-4 py-3 mt-5">
                Your roadmap auto-saves. Sign back in on any device to restore.
              </p>
            </div>
          ) : (
            <form onSubmit={handleSave} className="space-y-4">
              {[{ l:"Name", f:"name", t:"text" }, { l:"Email", f:"email", t:"email" }].map(x => (
                <div key={x.f}>
                  <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">
                    {x.l}
                  </label>
                  <input type={x.t} value={form[x.f]}
                    onChange={e => setForm({...form, [x.f]:e.target.value})}
                    className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                </div>
              ))}
              {/* Change Password — collapsible section */}
              <div className="border-t border-gray-100 pt-4">
                <button type="button"
                  onClick={() => {
                    setChangingPw(v => !v);
                    setShowPw({current:false,newPw:false,confirm:false});
                    setForm(f => ({...f, current_password:"", new_password:"", confirm:""}));
                  }}
                  className={`w-full flex items-center justify-between text-xs font-bold
                              uppercase tracking-wider py-2 transition-colors
                              ${changingPw ? "text-blue-600" : "text-gray-400 hover:text-gray-600"}`}>
                  <span className="flex items-center gap-2">
                    <Lock size={13} />
                    Change Password (optional)
                  </span>
                  <span className="text-lg leading-none">{changingPw ? "−" : "+"}</span>
                </button>

                {changingPw && (
                  <div className="mt-3 space-y-3">
                    {[
                      { label:"Current password",  key:"current", field:"current_password", placeholder:"Enter your current password" },
                      { label:"New password",       key:"newPw",   field:"new_password",     placeholder:"At least 8 characters" },
                      { label:"Confirm new password", key:"confirm", field:"confirm",         placeholder:"Re-enter your new password" },
                    ].map(({ label, key, field, placeholder }) => {
                      const isNew     = field === "new_password";
                      const isConfirm = field === "confirm";
                      const pwMatch   = form.new_password && form.confirm && form.new_password === form.confirm;
                      const pwLong    = form.new_password.length >= 8;

                      return (
                        <div key={field}>
                          <label className="block text-[11px] font-bold text-gray-400
                                            uppercase tracking-wider mb-1.5">
                            {label}
                          </label>
                          <div className="relative">
                            <input
                              type={showPw[key] ? "text" : "password"}
                              placeholder={placeholder}
                              value={form[field]}
                              onChange={e => setForm({...form, [field]: e.target.value})}
                              className={`w-full border rounded-xl px-4 pr-11 py-3 text-sm
                                          focus:outline-none focus:ring-2 transition-all
                                          ${isConfirm && form.confirm
                                            ? pwMatch
                                              ? "border-emerald-400 focus:ring-emerald-400"
                                              : "border-red-300 focus:ring-red-400"
                                            : "border-gray-200 focus:ring-blue-500"}`}
                            />
                            <button type="button" tabIndex={-1}
                              onClick={() => setShowPw(s => ({...s, [key]: !s[key]}))}
                              className="absolute right-3 top-1/2 -translate-y-1/2
                                         text-gray-400 hover:text-gray-600 transition-colors p-1">
                              {showPw[key] ? <EyeOff size={14} /> : <Eye size={14} />}
                            </button>
                          </div>

                          {/* Inline hints */}
                          {isNew && form.new_password && (
                            <p className={`text-[11px] mt-1 font-medium
                                          ${pwLong ? "text-emerald-600" : "text-amber-500"}`}>
                              {pwLong ? "✓ Meets minimum length (8+)"
                                      : `${8 - form.new_password.length} more character${8 - form.new_password.length !== 1 ? "s" : ""} needed`}
                            </p>
                          )}
                          {isConfirm && form.confirm && (
                            <p className={`text-[11px] mt-1 font-medium
                                          ${pwMatch ? "text-emerald-600" : "text-red-500"}`}>
                              {pwMatch ? "✓ Passwords match" : "✗ Passwords do not match"}
                            </p>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
              <button type="submit" disabled={saving}
                className="w-full bg-blue-600 hover:bg-blue-700 text-white rounded-xl py-3
                           text-sm font-bold transition-colors disabled:opacity-50">
                {saving ? "Saving..." : "Save Changes"}
              </button>
            </form>
          )}
        </div>
      </div>

      {/* Mismatch confirmation dialog — same component/behaviour as Onboarding.jsx */}
      {mismatchDialog && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6">
            <h3 className="font-bold text-gray-900 mb-2">
              This looks like a {mismatchDialog.to}
            </h3>
            <p className="text-sm text-gray-500 mb-5">
              "{mismatchDialog.text}" looks like a{" "}
              <strong>{mismatchDialog.to}</strong>, not a{" "}
              <strong>{mismatchDialog.from}</strong>. Would you like to add it under{" "}
              {mismatchDialog.to === "certification" ? "Certifications" : "Skills"} instead?
            </p>
            <div className="flex gap-3">
              <button onClick={() => resolveMismatch(false)}
                className="flex-1 px-4 py-2.5 rounded-xl text-sm font-bold border border-gray-200
                           text-gray-600 hover:bg-gray-50 transition-colors">
                No, keep as {mismatchDialog.from}
              </button>
              <button onClick={() => resolveMismatch(true)}
                className="flex-1 px-4 py-2.5 rounded-xl text-sm font-bold bg-blue-600 text-white
                           hover:bg-blue-700 transition-colors">
                Yes, move it
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Invalid entry dialog — the term isn't recognised as a real skill
          or certification at all (e.g. "abc"), as opposed to mismatchDialog
          above which means it belongs in the OTHER box. */}
      {invalidEntryDialog && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 px-4">
          <div className="bg-white rounded-2xl shadow-xl max-w-sm w-full p-6">
            <h3 className="font-bold text-gray-900 mb-2">
              Not a recognised {invalidEntryDialog.category}
            </h3>
            <p className="text-sm text-gray-500 mb-5">
              "{invalidEntryDialog.text}" doesn't look like a real, nameable{" "}
              {invalidEntryDialog.category}. You can add it anyway, or go back and edit it.
            </p>
            <div className="flex gap-3">
              <button onClick={() => resolveInvalidEntry(false)}
                className="flex-1 px-4 py-2.5 rounded-xl text-sm font-bold border border-gray-200
                           text-gray-600 hover:bg-gray-50 transition-colors">
                Let me edit it
              </button>
              <button onClick={() => resolveInvalidEntry(true)}
                className="flex-1 px-4 py-2.5 rounded-xl text-sm font-bold bg-blue-600 text-white
                           hover:bg-blue-700 transition-colors">
                Add anyway
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}