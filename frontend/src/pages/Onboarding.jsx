import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { runAnalysis, classifyEntry } from "../api/client";
import ResumeUpload from "../components/ResumeUpload";
import Logo from "../components/Logo";
import {
  BarChart2, Code2, ShieldCheck, Cloud, Brain,
  Settings, FolderKanban, Network, Navigation, AlertCircle
} from "lucide-react";

const ROLES = [
  { title:"Data Analyst",          Icon:BarChart2,     color:"bg-blue-50 text-blue-600"    },
  { title:"Software Developer",    Icon:Code2,         color:"bg-indigo-50 text-indigo-600" },
  { title:"Cybersecurity Analyst", Icon:ShieldCheck,   color:"bg-rose-50 text-rose-600"    },
  { title:"Cloud Engineer",        Icon:Cloud,         color:"bg-sky-50 text-sky-600"       },
  { title:"AI/ML Engineer",        Icon:Brain,         color:"bg-violet-50 text-violet-600" },
  { title:"DevOps Engineer",       Icon:Settings,      color:"bg-orange-50 text-orange-600" },
  { title:"IT Project Manager",    Icon:FolderKanban,  color:"bg-amber-50 text-amber-600"  },
  { title:"Network Engineer",      Icon:Network,       color:"bg-emerald-50 text-emerald-600"},
];


const BACKGROUNDS = [
  "Computer Science / IT Student",
  "Fresh Graduate (IT/CS)",
  "Working Professional (IT)",
  "Career Changer (Non-IT)",
  "Engineer (Non-Software)",
  "Business / Management",
  "Other",
];

const SKILLS = [
  "Python","SQL","Java","JavaScript","C++","R","MATLAB","Excel",
  "Tableau","Power BI","Machine Learning","Deep Learning","TensorFlow",
  "PyTorch","React","Node.js","Docker","Kubernetes","AWS","Azure",
  "Linux","Git","CI/CD","Networking basics","Agile","Scrum","Jira",
  "Project planning","Risk management","TCP/IP","Firewalls",
  "Cybersecurity basics","Statistics",
];

// Matches the backend's cap (analyze.py's AnalyzeRequest.experience_years,
// Field(..., ge=0, le=50)).
//
// Rather than silently clamping an out-of-range value down to 50 (which
// hides the mistake instead of surfacing it -- if someone meant to type 5
// and fat-fingered an extra zero, auto-correcting to 50 gives no indication
// anything was wrong at all), this validates the raw typed value and
// returns a message to show below the input, leaving the actual value
// exactly as typed. "Continue" is blocked while this returns non-null (see
// canContinue below), so an invalid value can never actually be submitted,
// without the box silently rewriting what the user typed.
const MAX_EXPERIENCE_YEARS = 50;

function validateExperienceYears(raw) {
  // Blank is its own explicit error -- the user must type a real value,
  // including "0" if they have no experience, rather than the box
  // silently meaning 0 when left untouched.
  if (raw === "" || raw === null || raw === undefined) return "Enter years of experience (0 if none).";
  const n = Number(raw);
  if (isNaN(n)) return "Enter a valid number.";
  if (n < 0) return "Years of experience cannot be negative.";
  if (!Number.isInteger(n)) return "Enter a whole number of years.";
  if (n > MAX_EXPERIENCE_YEARS) return `Years of experience cannot exceed ${MAX_EXPERIENCE_YEARS}.`;
  return null;
}

export default function Onboarding() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [hasExistingData] = useState(() => !!localStorage.getItem("roadmap_result"));
  const [form, setForm] = useState({
    entryMode:"", resumeParsed:false, parsedCurrentRole:"",
    parsedProfile:null, parsedFileName:"",
    targetRole:"", background:"", otherBackgroundText:"",
    skills:[], certifications:[], goals:"", expYears:0, education:"",
  });
  const [customSkill, setCustomSkill] = useState("");
  const [customCert, setCustomCert] = useState("");
  const [customEntryError, setCustomEntryError] = useState("");
  // Holds { text, from, to } while the mismatch confirmation dialog is open.
  // `from` is where the user typed it, `to` is where the classifier thinks
  // it belongs.
  const [mismatchDialog, setMismatchDialog] = useState(null);
  // Holds { text, category, resetInput } while the "not a recognised
  // skill/certification at all" dialog is open — see addEntry() below.
  // Distinct from mismatchDialog: mismatch means "this belongs in the
  // OTHER box", invalid means "this doesn't belong in either box".
  const [invalidEntryDialog, setInvalidEntryDialog] = useState(null);
  const [classifying, setClassifying] = useState(false);

  // Catches accidental junk in custom skill/certification entries (too
  // short, too long, or no actual letters) before they flow into
  // downstream AI prompts (Roadmap Agent's "Current skills: ..." list,
  // Skill Gap's embedding comparison, etc.). Does NOT validate against a
  // fixed skill taxonomy — the whole point of "custom" entry is covering
  // things not in the preset list.
  function validateCustomEntry(raw) {
    const s = raw.trim();
    if (!s) return "Can't be empty.";
    if (s.length < 2) return "Too short, enter at least 2 characters.";
    if (s.length > 60) return "Too long, keep it under 60 characters.";
    if (!/[a-zA-Z]/.test(s)) return "Must contain at least one letter.";
    return null;
  }
  const [loading, setLoading] = useState(false);
  const [error,   setError]   = useState("");
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  function toggleSkill(s) {
    setForm(f => ({
      ...f, skills: f.skills.includes(s) ? f.skills.filter(x=>x!==s) : [...f.skills, s]
    }));
  }

  function removeCertification(c) {
    setForm(f => ({ ...f, certifications: f.certifications.filter(x => x !== c) }));
  }

  // Calls the backend's hybrid classifier (fixed pattern list first, LLM
  // fallback only for genuinely ambiguous terms — see analyze.py's
  // /classify-entry) to check whether an entry belongs in the box it was
  // typed into (Skills vs Certifications), opening a confirmation dialog
  // on a mismatch instead of silently accepting it.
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
      console.warn("classify-entry request failed, adding without check:", e);
    }
    setClassifying(false);
    commitEntry(s, category);
    resetInput();
  }

  function commitEntry(text, category) {
    if (category === "skill") {
      setForm(f => f.skills.includes(text) ? f : { ...f, skills: [...f.skills, text] });
    } else {
      setForm(f => f.certifications.includes(text) ? f : { ...f, certifications: [...f.certifications, text] });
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

  function addCustomCert() {
    addEntry(customCert, "certification", () => setCustomCert(""));
  }

  function addCustomSkill() {
    addEntry(customSkill, "skill", () => setCustomSkill(""));
  }

  function handleResumeParsed(parsed, fileName) {
    setForm(f => ({
      ...f,
      resumeParsed: true,
      parsedProfile: parsed,
      parsedFileName: fileName || f.parsedFileName,
      parsedCurrentRole: parsed.current_role || f.parsedCurrentRole,
      targetRole: (parsed.target_role && parsed.target_role !== "Unknown")
                    ? parsed.target_role : f.targetRole,
      skills: Array.isArray(parsed.current_skills) && parsed.current_skills.length
                    ? parsed.current_skills : f.skills,
      // run_profile_agent() (called during /resume/parse) extracts
      // certifications from the resume text too, not just skills.
      certifications: Array.isArray(parsed.certifications) && parsed.certifications.length
                    ? parsed.certifications : f.certifications,
      // Not rewritten/clamped here — if a resume parse produces an
      // out-of-range value, the same validation message (shown at Step 3)
      // catches it and blocks Continue, same as manual entry.
      expYears: parsed.experience_years ?? f.expYears,
      education: (parsed.education && parsed.education !== "Not specified")
                    ? parsed.education : f.education,
    }));
  }

  async function submit() {
    setLoading(true); setError("");
    try {
      if (!user.user_id) { setError("Session error, please sign in again."); setLoading(false); return; }
      const resolvedBackground = (form.background === "Other" && form.otherBackgroundText.trim())
        ? form.otherBackgroundText.trim()
        : form.background;
      const res = await runAnalysis({
        user_id:          String(user.user_id),
        current_role:     String(resolvedBackground || "Student"),
        current_skills:   Array.isArray(form.skills) ? form.skills : [],
        target_role:      String(form.targetRole),
        experience_years: form.expYears === "" ? 0 : form.expYears,
        education:        String(form.education || resolvedBackground || ""),
        goals:            String(form.goals || `Become a ${form.targetRole}`),
        certifications:   Array.isArray(form.certifications) ? form.certifications : [],
      });
      localStorage.setItem("roadmap_result", JSON.stringify(res.data));
      navigate("/");
    } catch(err) {
      const d = err.response?.data?.detail;
      setError(Array.isArray(d)
        ? d.map(e=>`${e.loc?.slice(-1)?.[0]}: ${e.msg}`).join(", ")
        : typeof d==="string" ? d : "Analysis failed. Try again.");
    }
    setLoading(false);
  }

  const progress = ((step-1)/4)*100;

  // Recomputed on every render — cheap, no need for memoization at this scale.
  const expYearsError = validateExperienceYears(form.expYears);

  const canContinue = !(
    (step===1 && !(form.entryMode==="manual" || (form.entryMode==="upload" && form.resumeParsed))) ||
    (step===2 && !form.targetRole) ||
    (step===3 && (!form.background || (form.background==="Other" && !form.otherBackgroundText.trim()) || !!expYearsError))
  );

  const extraSkills = form.skills.filter(s => !SKILLS.includes(s));

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center px-4 py-10">
      <div className="bg-white rounded-2xl border border-gray-200 shadow-lg w-full max-w-2xl">

        {/* Header */}
        <div className="px-8 pt-8 pb-6 border-b border-gray-100">
          <div className="flex items-center justify-between mb-5">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 flex items-center justify-center">
                <Logo size={40} />
              </div>
              <div>
                <span className="font-extrabold text-gray-900">CareerPath AI</span>
                <p className="text-xs text-gray-400 mt-0.5">Multi-Agent System</p>
              </div>
            </div>
            {hasExistingData && (
              <button
                onClick={() => {
                  if (window.confirm("Discard this and go back to your profile? Your existing roadmap won't be affected.")) {
                    navigate("/profile");
                  }
                }}
                className="text-xs font-semibold text-gray-400 hover:text-rose-500 transition-colors">
                ✕ Cancel
              </button>
            )}
          </div>
          <div className="h-2 bg-gray-100 rounded-full overflow-hidden mb-3">
            <div className="h-2 bg-blue-600 rounded-full transition-all duration-300"
              style={{width:`${progress}%`}} />
          </div>
          <div className="flex justify-between items-center">
            <span className="text-xs text-gray-400 font-semibold">Step {step} of 5</span>
            <span className="text-xs text-gray-400">{Math.round(progress)}% complete</span>
          </div>
        </div>

        <div className="px-8 py-8">

          {/* Step 1 — Entry mode + resume upload */}
          {step===1 && (
            <div>
              <h2 className="text-xl font-extrabold text-gray-900 mb-1">
                How would you like to start?
              </h2>
              <p className="text-sm text-gray-500 mb-6">
                Upload your resume and we'll pre-fill your role, skills, and experience 
                or enter everything yourself.
              </p>

              <div className="grid grid-cols-2 gap-3 mb-6">
                <button
                  onClick={() => setForm(f=>({...f, entryMode:"upload"}))}
                  className={`px-5 py-4 rounded-xl border text-left transition-all
                              ${form.entryMode==="upload"
                                ? "border-blue-600 bg-blue-50 shadow-sm shadow-blue-100"
                                : "border-gray-200 hover:border-blue-300 hover:bg-gray-50"}`}>
                  <p className="font-bold text-sm text-gray-900 mb-1">Upload my resume</p>
                  <p className="text-xs text-gray-500">Faster, we'll extract your details</p>
                </button>
                <button
                  onClick={() => setForm(f=>({
                    ...f,
                    entryMode:"manual",
                    resumeParsed:false,
                    parsedProfile:null,
                    parsedFileName:"",
                    parsedCurrentRole:"",
                    targetRole:"",
                    skills:[],
                    expYears:0,
                    education:"",
                  }))}
                  className={`px-5 py-4 rounded-xl border text-left transition-all
                              ${form.entryMode==="manual"
                                ? "border-blue-600 bg-blue-50 shadow-sm shadow-blue-100"
                                : "border-gray-200 hover:border-blue-300 hover:bg-gray-50"}`}>
                  <p className="font-bold text-sm text-gray-900 mb-1">Enter manually</p>
                  <p className="text-xs text-gray-500">Pick your role and skills yourself</p>
                </button>
              </div>

              {form.entryMode === "upload" && (
                <>
                  <ResumeUpload
                    onParsed={handleResumeParsed}
                    initialParsed={form.parsedProfile}
                    initialFileName={form.parsedFileName}
                    onReset={() => setForm(f=>({
                      ...f,
                      resumeParsed:false,
                      parsedProfile:null,
                      parsedFileName:"",
                      parsedCurrentRole:"",
                      targetRole:"",
                      skills:[],
                      expYears:0,
                      education:"",
                    }))}
                  />
                  {!form.resumeParsed && (
                    <button
                      onClick={() => setForm(f=>({...f, entryMode:"manual"}))}
                      className="text-xs font-semibold text-gray-400 hover:text-blue-600 mt-3 underline">
                      Skip. I'll enter everything manually
                    </button>
                  )}
                </>
              )}
            </div>
          )}

          {/* Step 2 — Target role */}
          {step===2 && (
            <div>
              <h2 className="text-xl font-extrabold text-gray-900 mb-1">
                What role do you want to reach?
              </h2>
              <p className="text-sm text-gray-500 mb-6">
                {form.resumeParsed
                  ? "Pre-selected from your resume. Change it if you'd like a different target."
                  : "Select the ICT career you are targeting."}
              </p>
              <div className="grid grid-cols-2 gap-3">
                {ROLES.map(r => (
                  <button key={r.title} onClick={() => setForm(f=>({...f, targetRole:r.title}))}
                    className={`flex items-center gap-3 px-5 py-4 rounded-xl border text-sm
                                font-semibold text-left transition-all
                                ${form.targetRole===r.title
                                  ? "border-blue-600 bg-blue-50 text-blue-700 shadow-sm shadow-blue-100"
                                  : "border-gray-200 hover:border-blue-300 hover:bg-gray-50"}`}>
                    <r.Icon size={20} className="flex-shrink-0" />
                    <span>{r.title}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 3 — Background (age step removed — collected but never used anywhere downstream) */}
          {step===3 && (
            <div>
              <h2 className="text-xl font-extrabold text-gray-900 mb-1">
                What is your current background?
              </h2>
              <p className="text-sm text-gray-500 mb-6">
                {form.resumeParsed
                  ? "Experience and education are pre-filled from your resume, adjust if needed."
                  : "Helps the AI understand your starting point."}
              </p>

              {form.resumeParsed && form.parsedCurrentRole && (
                <div className="bg-blue-50 border border-blue-200 rounded-xl px-4 py-3 mb-4
                                text-xs text-blue-700 font-medium">
                  Your resume suggests: <strong>{form.parsedCurrentRole}</strong>, pick whichever
                  category below fits best.
                </div>
              )}

              <div className="space-y-2 mb-6">
                {BACKGROUNDS.map(bg => (
                  <button key={bg} onClick={() => setForm(f=>({...f, background:bg}))}
                    className={`w-full text-left px-5 py-3.5 rounded-xl border text-sm
                                font-semibold transition-all
                                ${form.background===bg
                                  ? "border-blue-600 bg-blue-50 text-blue-700"
                                  : "border-gray-200 hover:border-blue-300"}`}>
                    {bg}
                  </button>
                ))}
              </div>

              {form.background === "Other" && (
                <div className="mb-6">
                  <label className="text-xs font-bold text-gray-500 uppercase tracking-wider block mb-2">
                    Describe your background
                  </label>
                  <input type="text" value={form.otherBackgroundText}
                    onChange={e => setForm(f=>({...f, otherBackgroundText:e.target.value}))}
                    placeholder="e.g. Marketing professional transitioning into tech"
                    className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                </div>
              )}

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-bold text-gray-500 uppercase tracking-wider block mb-2">
                    Years of experience
                  </label>
                  {/* The HTML max attribute alone doesn't block invalid
                      input on this page (no native form submit to trigger
                      it), so the raw typed value is kept as entered and a
                      validation message appears below the box instead —
                      "Continue" is blocked while it's showing (see
                      canContinue below). */}
                  <input type="number" min="0" max={MAX_EXPERIENCE_YEARS} value={form.expYears}
                    onChange={e => setForm(f=>({...f, expYears: e.target.value === "" ? "" : +e.target.value}))}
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
                  <label className="text-xs font-bold text-gray-500 uppercase tracking-wider block mb-2">
                    Highest education
                  </label>
                  <input type="text" placeholder="e.g. Bachelor of CS" value={form.education}
                    onChange={e => setForm(f=>({...f, education:e.target.value}))}
                    className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm
                               focus:outline-none focus:ring-2 focus:ring-blue-500" />
                </div>
              </div>
            </div>
          )}

          {/* Step 4 — Confirm skills */}
          {step===4 && (
            <div>
              <h2 className="text-xl font-extrabold text-gray-900 mb-1">
                {form.resumeParsed ? "Confirm your skills" : "Select your current skills"}
              </h2>
              <p className="text-sm text-gray-500 mb-4">
                {form.resumeParsed
                  ? "We pre-filled these from your resume, review and adjust below."
                  : "Choose all skills you currently have."}{" "}
                <span className="font-bold text-blue-600">{form.skills.length} selected</span>
              </p>

              {form.resumeParsed && (
                <div className="bg-blue-50 border border-blue-200 rounded-xl px-4 py-3 mb-4
                                text-xs text-blue-700 font-medium">
                  Skills auto-extracted from your resume, tap a tag below to remove it.
                </div>
              )}

              <div className="flex flex-wrap gap-2 max-h-56 overflow-y-auto pr-1 mb-4">
                {SKILLS.map(skill => {
                  const sel = form.skills.includes(skill);
                  return (
                    <button key={skill} onClick={() => toggleSkill(skill)}
                      className={`px-4 py-2 rounded-full text-xs font-semibold border transition-all
                                  ${sel ? "bg-blue-600 text-white border-blue-600 shadow-sm"
                                        : "bg-white text-gray-600 border-gray-300 hover:border-blue-400"}`}>
                      {sel ? "✓ " : ""}{skill}
                    </button>
                  );
                })}
              </div>

              {extraSkills.length > 0 && (
                <div className="mb-4">
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-2">
                    Additional skills {form.resumeParsed ? "from your resume" : ""}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {extraSkills.map(s => (
                      <button key={s} onClick={() => toggleSkill(s)}
                        className="bg-violet-50 text-violet-700 border border-violet-200 text-xs
                                   font-semibold px-3 py-2 rounded-full hover:bg-violet-100
                                   transition-colors">
                        {s} ✕
                      </button>
                    ))}
                  </div>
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

              {/* Certifications review, mirroring the skills section above. */}
              <div className="mt-6 pt-6 border-t border-gray-100">
                <p className="text-sm text-gray-500 mb-3">
                  {form.resumeParsed && form.certifications.length > 0
                    ? "Certifications auto-extracted from your resume, tap a tag below to remove it."
                    : "Add any certifications you already hold (optional)."}{" "}
                  <span className="font-bold text-blue-600">{form.certifications.length} added</span>
                </p>
                {form.certifications.length > 0 && (
                  <div className="flex flex-wrap gap-2 mb-3">
                    {form.certifications.map(c => (
                      <button key={c} onClick={() => removeCertification(c)}
                        className="bg-emerald-50 text-emerald-700 border border-emerald-200 text-xs
                                   font-semibold px-3 py-2 rounded-full hover:bg-emerald-100
                                   transition-colors">
                        {c} ✕
                      </button>
                    ))}
                  </div>
                )}
                <div className="flex gap-2">
                  <input type="text" value={customCert}
                    onChange={e=>{ setCustomCert(e.target.value); setCustomEntryError(""); }}
                    onKeyDown={e => { if (e.key==="Enter") { e.preventDefault(); addCustomCert(); } }}
                    placeholder="e.g. CompTIA Security+, AWS Certified Solutions Architect..."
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
            </div>
          )}

          {step===5 && (
            <div>
              <h2 className="text-xl font-extrabold text-gray-900 mb-1">
                What are your career goals?
              </h2>
              <p className="text-sm text-gray-500 mb-6">
                Optional, helps the AI pace your roadmap and choose what to emphasise.
              </p>
              <textarea rows={4} value={form.goals}
                onChange={e => setForm(f=>({...f, goals:e.target.value}))}
                placeholder={`e.g. I want to transition into ${form.targetRole||"this role"} within 6 months...`}
                className="w-full border border-gray-200 rounded-xl px-5 py-4 text-sm
                           focus:outline-none focus:ring-2 focus:ring-blue-500 resize-none" />
              {/* Goals text only affects three things: a stated timeframe
                  (adjusts roadmap pacing), a stated focus area (may
                  influence which skills are emphasised), and skills or
                  certifications explicitly said to already be held (added
                  to the profile). Anything else typed here, including
                  salary preferences, is not read by any part of the
                  system. */}
              <p className="text-xs text-gray-400 mt-2 mb-5 leading-relaxed">
                Optional, mention a timeframe (e.g. "within 3 months"), a specific focus
                area (e.g. "want to focus on cloud security"), or any skills/certifications
                you already hold. Other requests, like salary preferences, aren't currently
                used by the system.
              </p>

              <div className="bg-blue-50 border border-blue-200 rounded-xl p-5 mb-5">
                <p className="text-xs font-bold text-blue-700 uppercase tracking-wider mb-3">
                  Your Career Summary
                </p>
                <div className="space-y-2 text-sm text-blue-800">
                  <p>Target: <strong>{form.targetRole}</strong></p>
                  <p>Background: {form.background === "Other" && form.otherBackgroundText.trim()
                                      ? form.otherBackgroundText.trim() : form.background}</p>
                  <p>Experience: {form.expYears === "" ? 0 : form.expYears} years</p>
                  <p>Skills selected: {form.skills.length}</p>
                </div>
              </div>

              {error && (
                <div className="bg-red-50 border border-red-200 text-red-600 text-sm
                                rounded-xl px-4 py-3 mb-4 font-medium flex items-center gap-2">
                  <AlertCircle size={15} className="flex-shrink-0" />{error}
                </div>
              )}
            </div>
          )}

          {/* Navigation */}
          <div className="flex justify-between mt-8">
            <button onClick={() => setStep(s=>s-1)} disabled={step===1}
              className="px-6 py-3 text-sm font-semibold text-gray-600 bg-gray-100
                         hover:bg-gray-200 rounded-xl transition-colors disabled:opacity-30">
              ← Back
            </button>
            {step < 5 ? (
              <button onClick={() => setStep(s=>s+1)} disabled={!canContinue}
                className="px-6 py-3 text-sm font-bold text-white bg-blue-600
                           hover:bg-blue-700 rounded-xl transition-colors disabled:opacity-40
                           shadow-sm shadow-blue-200">
                Continue →
              </button>
            ) : (
              <button onClick={submit} disabled={loading}
                className="px-8 py-3 text-sm font-bold text-white bg-blue-600
                           hover:bg-blue-700 rounded-xl transition-colors disabled:opacity-50
                           flex items-center gap-2 shadow-sm shadow-blue-200">
                {loading ? (
                  <>
                    <span className="w-4 h-4 border-2 border-white border-t-transparent
                                     rounded-full animate-spin" />
                    Generating roadmap...
                  </>
                ) : "Generate My Roadmap"}
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Mismatch confirmation dialog */}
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