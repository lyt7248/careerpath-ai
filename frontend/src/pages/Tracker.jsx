import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { saveProgress, loadProgress, getChecklistHistory, syncSkillCompletion, notifyMilestoneComplete } from "../api/client";
import { Circle, Loader2, CheckCircle2, ChevronDown, TrendingUp, Sparkles } from "lucide-react";

const STATUS = {
  not_started: { label:"Not Started", Icon:Circle,       color:"text-gray-400" },
  in_progress:  { label:"In Progress", Icon:Loader2,      color:"text-blue-500" },
  completed:    { label:"Completed",   Icon:CheckCircle2, color:"text-emerald-500" },
};

export default function Tracker() {
  const navigate = useNavigate();
  const [data,     setData]     = useState(null);
  const [progress, setProgress] = useState({});
  // FIX: previously the dropdown updated instantly (optimistic UI) with
  // zero indication that saveProgress()/syncSkillCompletion() were still
  // running in the background — those calls include an explainability
  // regeneration (a GPT-4o-mini call), so they're not instant. Track which
  // specific row is mid-request and show a small inline spinner for it.
  const [syncingKeys, setSyncingKeys] = useState(new Set());
  const [history,  setHistory]  = useState([]);
  const [syncMsg,  setSyncMsg]  = useState("");
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  useEffect(() => {
    const c = localStorage.getItem("roadmap_result");
    if (!c) { navigate("/onboarding"); return; }
    setData(JSON.parse(c));
    loadProgress(user.user_id).then(r => setProgress(r.data||{})).catch(()=>{});
    getChecklistHistory(user.user_id)
      .then(r => setHistory(r.data?.history || []))
      .catch(e => console.error("[Tracker] getChecklistHistory failed:", e.response?.status, e.response?.data || e.message));
  }, []);

  async function updateSkill(pi, si, status) {
    const key = `${pi}-${si}`;
    setSyncingKeys(s => new Set(s).add(key));
    const wasCompleted = progress?.[pi]?.[si] === "completed";
    const updated = { ...progress, [pi]: { ...(progress[pi]||{}), [si]: status } };
    setProgress(updated);

    const phasesNow = data?.roadmap?.roadmap || [];
    const totalNow = phasesNow.reduce((s,p) => s+(p.skills_to_learn||[]).length, 0);
    const completedNow = Object.values(updated).reduce(
      (s,ph) => s + Object.values(ph).filter(v=>v==="completed").length, 0);

    // Only log a chart point on a genuine NEW completion (same trigger as
    // the profile-sync below) — not on every toggle. Logging every status
    // change (including un-completing something, or switching to
    // "In Progress") turns the trend into noise from normal testing/use,
    // since each point would just reflect whatever the state happened to
    // be at that click, not real forward progress.
    //
    // Additionally guard against re-completing the SAME skill after
    // un-completing it (or completing a different skill that doesn't
    // actually raise the running total past where it already was) — without
    // this, the optimistic local chart could add a point that the backend's
    // own monotonic guard would correctly reject, leaving local state
    // showing more points than what's actually persisted.
    const isNewCompletion = status === "completed" && !wasCompleted;
    const lastLoggedCount = history.length > 0 ? history[history.length - 1].completed_count : -1;
    if (isNewCompletion && totalNow > 0 && completedNow > lastLoggedCount) {
      const pct = Math.round((completedNow/totalNow)*100);
      setHistory(h => [...h, {
        completed_count: completedNow, total_count: totalNow,
        completion_percentage: pct, snapshot_at: new Date().toISOString()
      }]);
    }

    try {
      await saveProgress(user.user_id, updated, completedNow, totalNow);
    } catch(e) {
      console.error("[Tracker] saveProgress failed, this point won't survive a refresh:", e.response?.status, e.response?.data || e.message);
    }

    // Sync into profile + recalculate skill gap whenever completion status
    // actually changes direction — symmetric: completing adds the skill,
    // un-completing removes it again (the backend only removes skills this
    // mechanism itself added — see sync-skill-completion's provenance check).
    const isNewUncompletion = wasCompleted && status !== "completed";

    if (isNewCompletion || isNewUncompletion) {
      const skillName = phasesNow?.[pi]?.skills_to_learn?.[si];
      if (skillName) {
        try {
          const res = await syncSkillCompletion(user.user_id, skillName, isNewCompletion);
          if (res.data?.skill_changed) {
            const merged = {
              ...data,
              profile: res.data.profile,
              skill_gap: res.data.skill_gap,
              explanation: res.data.explanation,
            };
            setData(merged);
            localStorage.setItem("roadmap_result", JSON.stringify(merged));
            // Job match percentages also depend on current_skills — clear the
            // cache so Jobs.jsx refetches fresh recommendations next visit
            // instead of showing stale match scores.
            localStorage.removeItem("jobs");
            const verb = res.data.action === "added" ? "added to" : "removed from";
            const icon = res.data.action === "added" ? "✓" : "↩";
            setSyncMsg(`${icon} "${skillName}" ${verb} your profile, skill gap now ${res.data.skill_gap.gap_percentage}%`);
            setTimeout(() => setSyncMsg(""), 5000);
          } else if (isNewCompletion) {
            // Skill already existed in the profile before this — gap stays
            // the same on purpose, but say so explicitly so it never looks
            // like nothing happened.
            setSyncMsg(`"${skillName}" was already in your profile, skill gap unchanged`);
            setTimeout(() => setSyncMsg(""), 5000);
          }
        } catch (e) {
          console.error("[Tracker] syncSkillCompletion failed:", e.response?.status, e.response?.data || e.message);
        }
      }
    }

    // Phase 6 — milestone email. Only fires when a WHOLE phase just
    // transitioned from "not fully complete" to "fully complete" — not on
    // every skill, and not on un-completing (no "you un-completed a phase"
    // email). Computed purely from this phase's own before/after skill
    // counts, independent of the chart/profile-sync logic above.
    if (isNewCompletion) {
      const phaseSkills = phasesNow?.[pi]?.skills_to_learn || [];
      const phaseTotal = phaseSkills.length;
      if (phaseTotal > 0) {
        const beforeCount = Object.values(progress?.[pi] || {}).filter(v=>v==="completed").length;
        const afterCount  = Object.values(updated?.[pi] || {}).filter(v=>v==="completed").length;
        const phaseJustCompleted = afterCount === phaseTotal && beforeCount < phaseTotal;
        if (phaseJustCompleted) {
          try {
            const res = await notifyMilestoneComplete(
              user.user_id,
              phasesNow[pi].phase_name,
              phasesNow[pi].phase,
              phasesNow.length,
              data?.profile?.target_role
            );
            if (res.data?.sent) {
              setSyncMsg(`Milestone email sent. You completed "${phasesNow[pi].phase_name}"!`);
              setTimeout(() => setSyncMsg(""), 6000);
            } else if (!res.data?.email_configured) {
              console.log("[Tracker] Milestone reached, but email isn't configured on the backend (SMTP_USER/SMTP_PASSWORD not set), skipped.");
            }
          } catch (e) {
            console.error("[Tracker] notifyMilestoneComplete failed:", e.response?.status, e.response?.data || e.message);
          }
        }
      }
    }
    setSyncingKeys(s => { const n = new Set(s); n.delete(key); return n; });
  }

  if (!data) return null;
  const { profile, skill_gap, market_data, roadmap } = data;
  const phases = roadmap?.roadmap || [];
  const totalSkills = phases.reduce((s,p) => s+(p.skills_to_learn||[]).length, 0);
  const completedTotal = Object.values(progress).reduce(
    (s,ph) => s + Object.values(ph).filter(v=>v==="completed").length, 0);
  const overallPct = totalSkills > 0 ? Math.round(completedTotal/totalSkills*100) : 0;

  return (
    <div className="space-y-6">
      {/* FIX: the inline spinner next to a skill row was too easy to miss
          (13px icon buried in a long list). This floating toast is the
          primary, hard-to-miss indicator that a save is happening —
          the inline spinner stays too, but as a secondary detail. */}
      {syncingKeys.size > 0 && (
        <div className="fixed bottom-6 right-6 z-50 flex items-center gap-2.5
                        bg-gray-900 text-white text-sm font-semibold
                        rounded-2xl px-5 py-3.5 shadow-xl">
          <Loader2 size={16} className="animate-spin flex-shrink-0" />
          Saving your progress...
        </div>
      )}

      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Roadmap Tracker</h1>
        <p className="text-sm text-gray-400 mt-1">Track your learning progress · saves automatically</p>
      </div>

      {syncMsg && (
        <div className="flex items-center gap-2 bg-emerald-50 border border-emerald-200
                        text-emerald-700 rounded-2xl px-5 py-3 text-sm font-semibold">
          <Sparkles size={15} className="flex-shrink-0" />{syncMsg}
        </div>
      )}

      {/* Progress banner */}
      <div className={`rounded-2xl p-7 text-white shadow-lg
        ${overallPct===100
          ? "bg-gradient-to-r from-emerald-500 to-emerald-600 shadow-emerald-100"
          : "bg-gradient-to-r from-blue-600 to-indigo-700 shadow-blue-100"}`}>
        <div className="flex items-end justify-between mb-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-widest text-white/70 mb-2">Overall Progress</p>
            <p className="text-5xl font-extrabold leading-none">{overallPct}%</p>
          </div>
          <div className="text-right">
            <p className="text-xl font-extrabold">{completedTotal}/{totalSkills}</p>
            <p className="text-sm text-white/70 mt-1">skills completed</p>
          </div>
        </div>
        <div className="h-2.5 bg-white/20 rounded-full overflow-hidden">
          <div className="h-2.5 bg-white rounded-full transition-all" style={{width:`${overallPct}%`}} />
        </div>
        {overallPct===100 && (
          <p className="text-sm font-bold mt-4">Congratulations! You completed your entire career roadmap!</p>
        )}
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { v:profile?.target_job_title || profile?.target_role || "—", l:"Target Role" },
          { v:`MYR ${(skill_gap?.avg_salary_myr ?? market_data?.avg_salary_myr ?? 0).toLocaleString()}`, l:"Avg Salary" },
          { v:`${skill_gap?.gap_percentage||0}%`, l:"Skill Gap" },
          { v:phases.length,                  l:"Phases" },
        ].map(c => (
          <div key={c.l} className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5 text-center">
            <p className="font-extrabold text-gray-900 truncate">{c.v}</p>
            <p className="text-xs text-gray-400 mt-1.5">{c.l}</p>
          </div>
        ))}
      </div>

      {/* Roadmap Progress Timeline */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
        <div className="flex items-center gap-2 mb-1">
          <TrendingUp size={16} className="text-blue-500 flex-shrink-0" />
          <h3 className="font-bold text-gray-900 text-base">Progress Timeline</h3>
        </div>
        <p className="text-sm text-gray-400 mb-5">
          A new entry every time you tick a skill off below
        </p>

        {history.length === 0 ? (
          <div className="bg-gray-50 border border-dashed border-gray-200 rounded-xl
                          py-10 text-center">
            <p className="text-sm text-gray-400">
              No history yet, mark a skill as completed below to get started.
            </p>
          </div>
        ) : (
          <div className="relative pl-2">
            {/* Connecting line */}
            <div className="absolute left-[19px] top-2 bottom-2 w-px bg-gray-200" />

            <div className="space-y-5">
              {[...history].reverse().map((h, idx) => {
                const isLatest = idx === 0;
                const prev = history[history.length - 2 - idx]; // entry just before this one, chronologically
                const delta = prev ? h.completed_count - prev.completed_count : h.completed_count;
                const dt = new Date(h.snapshot_at);
                const dateLabel = dt.toLocaleDateString("en-GB", { day:"numeric", month:"short", year:"numeric" });
                const timeLabel = dt.toLocaleTimeString("en-GB", { hour:"2-digit", minute:"2-digit" });

                return (
                  <div key={h.snapshot_at + idx} className="relative flex items-start gap-4">
                    <div className={`relative z-10 w-3.5 h-3.5 rounded-full border-2 border-white
                                     flex-shrink-0 mt-1.5
                                     ${isLatest ? "bg-emerald-500 ring-4 ring-emerald-100" : "bg-blue-400"}`} />
                    <div className={`flex-1 rounded-xl border p-4
                                     ${isLatest ? "border-emerald-200 bg-emerald-50" : "border-gray-100 bg-gray-50"}`}>
                      <div className="flex items-center justify-between flex-wrap gap-2">
                        <div className="flex items-center gap-3">
                          <span className={`text-2xl font-extrabold leading-none
                                           ${isLatest ? "text-emerald-700" : "text-gray-800"}`}>
                            {h.completion_percentage}%
                          </span>
                          <span className="text-sm text-gray-500 font-medium">
                            {h.completed_count}/{h.total_count} skills complete
                          </span>
                          {delta > 0 && (
                            <span className="text-xs font-bold text-emerald-600 bg-emerald-100
                                             px-2 py-0.5 rounded-full">
                              +{delta} skill{delta===1?"":"s"}
                            </span>
                          )}
                        </div>
                        <span className="text-xs text-gray-400 font-medium whitespace-nowrap">
                          {dateLabel} · {timeLabel}
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Phase accordions */}
      <div className="space-y-4">
        {phases.map((phase, pi) => {
          const skills = phase.skills_to_learn || [];
          const done   = skills.filter((_,si) => progress?.[pi]?.[si]==="completed").length;
          const pct    = skills.length > 0 ? Math.round(done/skills.length*100) : 0;
          const status = pct===100 ? "completed" : pct>0 ? "in_progress" : "not_started";
          const { Icon: StatusIcon, color: statusColor } = STATUS[status];

          return (
            <details key={pi} open={status!=="completed"}
              className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden">
              <summary className="flex items-center justify-between px-6 py-5
                                   cursor-pointer hover:bg-gray-50 transition-colors select-none list-none">
                <div className="flex items-center gap-4 min-w-0">
                  <div className="w-10 h-10 bg-blue-600 rounded-xl flex items-center
                                  justify-center text-white font-extrabold flex-shrink-0">
                    {phase.phase}
                  </div>
                  <div className="min-w-0">
                    <h3 className="font-bold text-gray-900 truncate">{phase.phase_name}</h3>
                    <p className="text-xs text-gray-400 mt-1">
                      {phase.estimated_weeks} weeks · {done}/{skills.length} completed
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-3 flex-shrink-0 ml-4">
                  <div className="w-24 h-2 bg-gray-100 rounded-full hidden sm:block">
                    <div className={`h-2 rounded-full ${pct===100?"bg-emerald-500":"bg-blue-500"}`}
                      style={{width:`${pct}%`}} />
                  </div>
                  <div className={`flex items-center gap-1.5 text-xs font-bold px-3 py-1.5 rounded-full
                    ${status==="completed"   ? "bg-emerald-50 text-emerald-600 border border-emerald-200"
                    : status==="in_progress" ? "bg-blue-50 text-blue-600 border border-blue-200"
                    : "bg-gray-100 text-gray-500"}`}>
                    <StatusIcon size={12} className={statusColor} />
                    <span className="hidden sm:inline">{STATUS[status].label}</span>
                  </div>
                </div>
              </summary>

              <div className="px-6 pb-6 border-t border-gray-100">
                <div className="mt-5 space-y-2.5">
                  {skills.map((skill, si) => {
                    const cur = progress?.[pi]?.[si] || "not_started";
                    const { Icon: CurIcon, color: curColor } = STATUS[cur];
                    const isSyncing = syncingKeys.has(`${pi}-${si}`);
                    return (
                      <div key={si}
                        className={`flex items-center justify-between rounded-xl px-5 py-3.5 transition-colors
                          ${cur==="completed"   ? "bg-emerald-50 border border-emerald-100"
                          : cur==="in_progress" ? "bg-blue-50 border border-blue-100"
                          : "bg-gray-50 border border-gray-100"}`}>
                        <div className="flex items-center gap-3 min-w-0">
                          <CurIcon size={16} className={`${curColor} flex-shrink-0`} />
                          <span className={`text-sm font-semibold truncate
                            ${cur==="completed" ? "text-emerald-800 line-through decoration-emerald-300"
                                               : "text-gray-800"}`}>
                            {skill}
                          </span>
                          {isSyncing && (
                            <Loader2 size={13} className="text-blue-400 animate-spin flex-shrink-0" />
                          )}
                        </div>
                        <select value={cur} disabled={isSyncing}
                          onChange={e => updateSkill(pi, si, e.target.value)}
                          className="text-xs border border-gray-200 bg-white rounded-lg px-3 py-1.5
                                     focus:outline-none focus:ring-2 focus:ring-blue-500
                                     cursor-pointer flex-shrink-0 ml-4 disabled:opacity-50
                                     disabled:cursor-wait">
                          {Object.entries(STATUS).map(([v,s]) => (
                            <option key={v} value={v}>{s.label}</option>
                          ))}
                        </select>
                      </div>
                    );
                  })}
                </div>

                {phase.resources?.length > 0 && (
                  <div className="mt-6 pt-5 border-t border-gray-100">
                    <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-4">Learning Resources</p>
                    <div className="space-y-2">
                      {phase.resources.map((r,i) => {
                        const name     = typeof r==="object" ? r.name     : r;
                        const platform = typeof r==="object" ? r.platform : "";
                        return (
                          <div key={i} className="bg-gray-50 border border-gray-100 rounded-xl px-4 py-3">
                            <p className="text-sm font-medium text-gray-800 leading-snug">{name}</p>
                            {platform && <p className="text-xs text-gray-400 mt-1">{platform}</p>}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                <div className="mt-5 bg-blue-50 border border-blue-200 rounded-xl px-5 py-4">
                  <p className="text-xs font-bold text-blue-400 uppercase tracking-wider mb-1.5">Milestone</p>
                  <p className="text-sm font-semibold text-blue-900">{phase.milestone}</p>
                </div>
              </div>
            </details>
          );
        })}
      </div>
    </div>
  );
}