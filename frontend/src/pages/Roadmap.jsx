import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Clock, BookOpen, DollarSign, CheckCircle2, Download } from "lucide-react";
import { roadmapPdfUrl } from "../api/client";

const PHASE_COLORS = [
  { grad:"from-blue-600 to-blue-700",     milestone:"bg-blue-50 border-blue-200 text-blue-900" },
  { grad:"from-indigo-600 to-indigo-700", milestone:"bg-indigo-50 border-indigo-200 text-indigo-900" },
  { grad:"from-violet-600 to-violet-700", milestone:"bg-violet-50 border-violet-200 text-violet-900" },
];

export default function Roadmap() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  useEffect(() => {
    const c = localStorage.getItem("roadmap_result");
    if (!c) { navigate("/onboarding"); return; }
    setData(JSON.parse(c));
  }, []);
  if (!data) return null;

  const { profile, roadmap, market_data } = data;
  const phases      = roadmap?.roadmap || [];
  // Rounded to 1 decimal place (matching the precision already used
  // elsewhere for duration_weeks, e.g. "~19.6 weeks") to avoid
  // floating-point artifacts from summing decimal values, with the
  // trailing ".0" dropped for whole-number results so "12 weeks" doesn't
  // awkwardly show "12.0".
  const rawTotalWeeks = phases.reduce((s,p) => s+(p.estimated_weeks||0), 0);
  const roundedTotalWeeks = Math.round(rawTotalWeeks * 10) / 10;
  const totalWeeks = Number.isInteger(roundedTotalWeeks)
    ? String(roundedTotalWeeks)
    : roundedTotalWeeks.toFixed(1);
  const totalSkills = phases.reduce((s,p) => s+(p.skills_to_learn?.length||0), 0);

  function handleDownloadPdf() {
    if (!user.user_id) return;
    window.open(roadmapPdfUrl(user.user_id), "_blank");
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-gray-900">Career Roadmap</h1>
          <p className="text-sm text-gray-400 mt-1">Your personalised step-by-step learning path</p>
        </div>
        <button onClick={handleDownloadPdf}
          className="flex items-center gap-2 text-sm font-bold text-blue-600 bg-blue-50
                     hover:bg-blue-100 border border-blue-200 px-4 py-2.5 rounded-xl
                     transition-colors flex-shrink-0">
          <Download size={15} />
          Download PDF
        </button>
      </div>

      {/* Journey summary */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
        <div className="flex items-center gap-4 mb-6">
          <div className="flex-1 bg-gray-50 border border-gray-200 rounded-xl p-4 text-center min-w-0">
            <p className="text-xs text-gray-400 mb-1">From</p>
            <p className="font-bold text-gray-900 truncate">{profile?.current_role}</p>
          </div>
          <div className="flex flex-col items-center gap-1.5 flex-shrink-0">
            <div className="flex gap-1.5">
              {phases.map((_,i) => <div key={i} className="w-7 h-2 bg-blue-600 rounded-full" />)}
            </div>
            <p className="text-xs text-gray-400 font-semibold">{totalWeeks} weeks</p>
          </div>
          <div className="flex-1 bg-blue-600 rounded-xl p-4 text-center min-w-0">
            <p className="text-xs text-blue-200 mb-1">To</p>
            <p className="font-bold text-white truncate">
              {profile?.target_job_title || profile?.target_role}
            </p>
            {profile?.target_job_title && profile.target_job_title !== profile?.target_role && (
              <p className="text-[10px] text-blue-300 mt-0.5">(tracked as {profile.target_role})</p>
            )}
          </div>
        </div>
        <div className="grid grid-cols-3 gap-4 pt-5 border-t border-gray-100">
          {[
            { Icon:Clock,     v:`${totalWeeks} weeks`,  l:"Total duration" },
            { Icon:BookOpen,  v:`${totalSkills} skills`, l:"To learn"       },
            { Icon:DollarSign,v:`MYR ${(market_data?.avg_salary_myr||0).toLocaleString()}`, l:"Avg salary" },
          ].map(s => (
            <div key={s.l} className="text-center">
              <div className="w-9 h-9 bg-gray-50 border border-gray-100 rounded-xl flex items-center
                              justify-center mx-auto mb-2 text-blue-500">
                <s.Icon size={17} />
              </div>
              <p className="font-extrabold text-gray-900 text-sm">{s.v}</p>
              <p className="text-xs text-gray-400 mt-1">{s.l}</p>
            </div>
          ))}
        </div>
        {/* Clarifies that the total is a straightforward sum of course
            lengths, not a claim that every course must be finished one
            after another before starting the next. */}
        <p className="text-xs text-gray-400 mt-4 text-center leading-relaxed">
          Total duration assumes courses are completed one after another.
          Many learners study multiple phases in parallel or part-time,
          so this is a starting estimate, not a fixed deadline.
        </p>
      </div>

      {/* For a fully generic (non-job-specific) target with a 0% skill
          gap, every phase falls back to certification/specialisation
          growth content rather than closing a real gap — this tells the
          user explicitly why their roadmap starts with "Certification
          Acquisition" instead of leaving them to wonder. Shown only when
          every skill across every phase is tagged "growth" (no Core or
          Advanced anywhere), i.e. a genuine full no-gap case, not just a
          roadmap that happens to include some growth content alongside
          real gaps. */}
      {phases.length > 0 && phases.every(p =>
        (p.skills_to_learn || []).every(s => (p.skill_tags?.[s] || "core") === "growth")
      ) && (
        <div className="bg-emerald-50 border border-emerald-200 rounded-2xl px-6 py-4">
          <p className="text-sm text-emerald-800 font-medium">
            You already meet every required and advanced skill for this role. The phases below
            are optional growth content, certifications, specialisation, and job-readiness skills,
            to strengthen your profile further, not a gap you need to close.
          </p>
        </div>
      )}

      {/* Phase cards */}
      {phases.map((phase, idx) => {
        const col      = PHASE_COLORS[idx % 3];
        const skills   = phase.skills_to_learn || [];
        const resources = phase.resources || [];
        return (
          <div key={phase.phase} className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
            {/* Phase header */}
            <div className={`bg-gradient-to-r ${col.grad} px-7 py-5`}>
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-4 min-w-0">
                  <div className="w-11 h-11 bg-white/20 rounded-xl flex items-center justify-center
                                  text-white font-extrabold text-lg border border-white/30 flex-shrink-0">
                    {phase.phase}
                  </div>
                  <div className="min-w-0">
                    <h3 className="font-extrabold text-white text-base leading-tight truncate">
                      {phase.phase_name}
                    </h3>
                    <p className="text-sm text-white/70 mt-0.5">
                      {phase.estimated_weeks} weeks · {skills.length} skills
                    </p>
                  </div>
                </div>
                <span className="text-xs text-white/70 bg-white/15 border border-white/20
                                 px-3 py-1.5 rounded-full font-semibold flex-shrink-0">
                  Phase {phase.phase} of {phases.length}
                </span>
              </div>
            </div>

            {/* Phase body */}
            <div className="p-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                <div>
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-4">Skills to Learn</p>
                  <div className="space-y-2">
                    {skills.map(s => {
                      const tag = phase.skill_tags?.[s] || "core";
                      const tagMeta = {
                        core:     { label:"Core",     cls:"bg-blue-100 text-blue-600",   dot:"bg-blue-500" },
                        advanced: { label:"Advanced", cls:"bg-violet-100 text-violet-600", dot:"bg-violet-500" },
                        soft:     { label:"Growth",   cls:"bg-gray-100 text-gray-500",   dot:"bg-gray-400" },
                        // "growth" = Phase 1/2 content when there's no real
                        // skill gap left to close (certification depth /
                        // specialization) — same visual treatment as "soft"
                        // since both are honestly non-gap-tracked, just a
                        // different source (Phase 1/2 vs Phase 3).
                        growth:   { label:"Growth",   cls:"bg-gray-100 text-gray-500",   dot:"bg-gray-400" },
                      }[tag] || { label:"Core", cls:"bg-blue-100 text-blue-600", dot:"bg-blue-500" };
                      return (
                        <div key={s} className="flex items-center gap-3 bg-gray-50 rounded-xl px-4 py-3">
                          <div className={`w-2 h-2 rounded-full flex-shrink-0 ${tagMeta.dot}`} />
                          <span className="text-sm text-gray-800 font-medium flex-1">{s}</span>
                          <span className={`text-xs font-bold px-2 py-0.5 rounded-full ${tagMeta.cls}`}>
                            {tagMeta.label}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                  <p className="text-xs text-gray-400 mt-3 leading-relaxed">
                    <span className="font-semibold text-blue-600">Core</span> &amp;{" "}
                    <span className="font-semibold text-violet-600">Advanced</span> skills count toward
                    closing your role skill gap. <span className="font-semibold text-gray-500">Growth</span>{" "}
                    skills build career readiness beyond the baseline.
                  </p>
                </div>
                <div>
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-4">Learning Resources</p>
                  <div className="space-y-2">
                    {resources.length === 0
                      ? <p className="text-sm text-gray-400">Search Coursera or Udemy.</p>
                      : resources.map((r,i) => {
                          const name     = typeof r==="object" ? r.name     : r;
                          const platform = typeof r==="object" ? r.platform : "";
                          const link     = typeof r==="object" ? r.link     : null;
                          const score    = typeof r==="object" ? r.match_score : null;
                          const covers   = typeof r==="object" ? r.covers_skills : null;
                          // Confidence badge thresholds are based on a manual
                          // relevance audit of this system's actual matches
                          // (see FYP Chapter 5, Section 5.5): scores >= 0.75
                          // measured ~100% precision, 0.60-0.75 ~92%, and
                          // 0.50-0.60 ~68%. No badge is shown when score is
                          // null (a fallback search-link resource, not a
                          // specific matched course).
                          const confidence = score == null ? null
                            : score >= 0.75 ? { label: "Strong match", cls: "bg-emerald-100 text-emerald-700" }
                            : score >= 0.60 ? { label: "Good match",   cls: "bg-blue-100 text-blue-700" }
                            : { label: "Possible match", cls: "bg-amber-100 text-amber-700" };
                          return (
                            <div key={i} className="bg-gray-50 border border-gray-100 rounded-xl px-4 py-3">
                              <div className="flex items-start justify-between gap-2">
                                <p className="text-sm font-medium text-gray-800 leading-snug">{name}</p>
                                {confidence && (
                                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0 ${confidence.cls}`}>
                                    {confidence.label}
                                  </span>
                                )}
                              </div>
                              {platform && <p className="text-xs text-gray-400 mt-1">{platform}</p>}
                              {covers && covers.length > 1 && (
                                <p className="text-xs text-indigo-600 mt-1.5 font-medium">
                                  Also covers: {covers.join(", ")}
                                </p>
                              )}
                              {link && (
                                <a
                                  href={link}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-xs font-semibold text-blue-600 hover:text-blue-800 mt-2 inline-flex items-center gap-1"
                                >
                                  View course &rarr;
                                </a>
                              )}
                            </div>
                          );
                        })
                    }
                  </div>
                </div>
              </div>

              {/* Milestone */}
              <div className={`mt-6 flex items-start gap-3 rounded-xl border p-5 ${col.milestone}`}>
                <CheckCircle2 size={17} className="flex-shrink-0 mt-0.5 opacity-70" />
                <div>
                  <p className="text-xs font-bold uppercase tracking-wider opacity-60 mb-1">Milestone</p>
                  <p className="text-sm font-semibold leading-relaxed">{phase.milestone}</p>
                </div>
              </div>
            </div>
          </div>
        );
      })}

      {/* Footer */}
      <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-5 flex items-center gap-4">
        <div className="w-9 h-9 bg-emerald-100 border border-emerald-200 rounded-xl flex items-center
                        justify-center flex-shrink-0">
          <CheckCircle2 size={17} className="text-emerald-600" />
        </div>
        <div>
          <p className="font-bold text-emerald-800 text-sm">Roadmap saved to your account</p>
          <p className="text-sm text-emerald-600 mt-0.5">
            Go to <strong>Roadmap Tracker</strong> to mark skills complete and track progress.
          </p>
        </div>
      </div>
    </div>
  );
}