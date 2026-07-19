import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { saveProgress, loadProgress, getChecklistHistory, syncSkillCompletion, notifyMilestoneComplete } from "../api/client";
import { Circle, Loader2, CheckCircle2, ChevronDown, TrendingUp, Sparkles } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from "recharts";

const STATUS = {
  not_started: { label:"Not Started", Icon:Circle,       color:"text-gray-400" },
  in_progress:  { label:"In Progress", Icon:Loader2,      color:"text-blue-500" },
  completed:    { label:"Completed",   Icon:CheckCircle2, color:"text-emerald-500" },
};

// Custom tooltip matching the app's existing card style (white, rounded,
// bordered) rather than recharts' default plain box.
function ChartTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const dt = new Date(p.snapshot_at);
  return (
    <div className="bg-white border border-gray-100 shadow-lg rounded-xl px-4 py-3">
      <p className="text-xs font-bold text-gray-900">
        {dt.toLocaleDateString("en-GB", { day:"numeric", month:"short", year:"numeric" })}
        {" · "}
        {dt.toLocaleTimeString("en-GB", { hour:"2-digit", minute:"2-digit" })}
      </p>
      <p className="text-sm font-extrabold text-blue-600 mt-1">
        {p.completion_percentage}% complete
      </p>
      <p className="text-xs text-gray-400 mt-0.5">
        {p.completed_count}/{p.total_count} skills
      </p>
    </div>
  );
}

export default function Tracker() {
  const navigate = useNavigate();
  const [data,     setData]     = useState(null);
  const [progress, setProgress] = useState({});
  // Tracks which specific row is mid-request (saveProgress()/
  // syncSkillCompletion() include an explainability regeneration —
  // a GPT-4o-mini call — so they're not instant) and shows a small
  // inline spinner for it, rather than updating the dropdown instantly
  // with no indication a save is still in flight.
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
    const isNewCompletion = status === "completed" && !wasCompleted;

    // Logs a chart point whenever the completed count actually changes,
    // in either direction — so un-completing a skill shows up as a real
    // dip in the trend, matching the backend's own guard in
    // save_checklist_snapshot(). A toggle that doesn't change the count
    // at all (e.g. switching to "In Progress") is still skipped, so the
    // trend reflects real state changes rather than every click.
    const lastLoggedCount = history.length > 0 ? history[history.length - 1].completed_count : null;
    const completedCountChanged = totalNow > 0 && completedNow !== lastLoggedCount;
    if (completedCountChanged) {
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

  // Multiple snapshots can land on the same calendar day (e.g. several
  // skills ticked off in one sitting) — a day-only label would then repeat
  // across points with no way to tell them apart on the X-axis. If that's
  // the case anywhere in the series, every point shows date + time instead,
  // for one consistent label format across the whole chart.
  const dayLabel = iso => new Date(iso).toLocaleDateString("en-GB", { day:"numeric", month:"short" });
  const timeLabel = iso => new Date(iso).toLocaleTimeString("en-GB", { hour:"2-digit", minute:"2-digit" });
  const dayCounts = {};
  history.forEach(h => { const d = dayLabel(h.snapshot_at); dayCounts[d] = (dayCounts[d]||0) + 1; });
  const hasSameDayDuplicates = Object.values(dayCounts).some(c => c > 1);
  const chartData = history.map(h => ({
    ...h,
    dateLabel: hasSameDayDuplicates
      ? `${dayLabel(h.snapshot_at)} ${timeLabel(h.snapshot_at)}`
      : dayLabel(h.snapshot_at),
  }));

  const completedTotal = Object.values(progress).reduce(
    (s,ph) => s + Object.values(ph).filter(v=>v==="completed").length, 0);
  const overallPct = totalSkills > 0 ? Math.round(completedTotal/totalSkills*100) : 0;

  return (
    <div className="space-y-6">
      {/* Floating toast is the primary, hard-to-miss indicator that a save
          is happening — the inline spinner next to each row (small, easy
          to miss in a long list) stays too, as a secondary detail. */}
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
        <div className="flex items-center justify-between mb-1">
          <div className="flex items-center gap-2">
            <TrendingUp size={16} className="text-blue-500 flex-shrink-0" />
            <h3 className="font-bold text-gray-900 text-base">Progress Timeline</h3>
          </div>
          {history.length > 0 && (
            <span className="text-2xl font-extrabold text-blue-600 leading-none">
              {history[history.length - 1].completion_percentage}%
            </span>
          )}
        </div>
        <p className="text-sm text-gray-400 mb-5">
          A new point every time you tick a skill off below
        </p>

        {history.length === 0 ? (
          <div className="bg-gray-50 border border-dashed border-gray-200 rounded-xl
                          py-10 text-center">
            <p className="text-sm text-gray-400">
              No history yet, mark a skill as completed below to get started.
            </p>
          </div>
        ) : (
          <>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}
                  margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
                  <CartesianGrid stroke="#f3f4f6" vertical={false} />
                  <XAxis dataKey="dateLabel" tick={{ fontSize: 11, fill: "#9ca3af" }}
                    axisLine={{ stroke: "#f3f4f6" }} tickLine={false} />
                  <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]}
                    tickFormatter={v => `${v}%`}
                    tick={{ fontSize: 11, fill: "#9ca3af" }} axisLine={false} tickLine={false}
                    width={40} />
                  <Tooltip content={<ChartTooltip />} />
                  <Line type="monotone" dataKey="completion_percentage"
                    stroke="#2563eb" strokeWidth={2.5}
                    dot={{ r: 4, fill: "#2563eb", strokeWidth: 0 }}
                    activeDot={{ r: 6 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            {history.length === 1 && (
              <p className="text-xs text-gray-400 text-center mt-2">
                Complete more skills to see a trend line form.
              </p>
            )}
          </>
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
                        const link     = typeof r==="object" ? r.link     : null;
                        const score    = typeof r==="object" ? r.match_score : null;
                        const covers   = typeof r==="object" ? r.covers_skills : null;
                        // Same confidence bands as Roadmap.jsx, based on the
                        // real precision-by-score-band audit (FYP Ch5, 5.5).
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