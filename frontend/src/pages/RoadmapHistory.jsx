import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Clock, Target, ChevronDown, ChevronUp,
  RotateCcw, AlertTriangle, CheckCircle2,
  BookOpen, TrendingUp, Map, Loader2, History,
} from "lucide-react";
import {
  getRoadmapHistory,
  getRoadmapHistoryEntry,
  restoreFromHistory,
} from "../api/client";

const PHASE_COLORS = [
  "from-blue-600 to-blue-700",
  "from-indigo-600 to-indigo-700",
  "from-violet-600 to-violet-700",
];

function gapColor(pct) {
  if (pct >= 70) return "text-rose-600 bg-rose-50 border-rose-200";
  if (pct >= 40) return "text-amber-600 bg-amber-50 border-amber-200";
  return "text-emerald-600 bg-emerald-50 border-emerald-200";
}

function gapBar(pct) {
  if (pct >= 70) return "bg-rose-400";
  if (pct >= 40) return "bg-amber-400";
  return "bg-emerald-500";
}

function formatDate(isoStr) {
  if (!isoStr) return "—";
  try {
    return new Date(isoStr).toLocaleDateString("en-GB", {
      day: "numeric", month: "short", year: "numeric",
    });
  } catch {
    return isoStr;
  }
}

// FIX: the backend's /restore route now returns a "skill_progress" field
// alongside the restored roadmap — the Tracker checklist state captured
// the last time THIS history entry's structure was active, if any was ever
// recorded for it (see save_user_roadmap()'s archive-outgoing-progress
// step in database.py). This helper just asks: did anything actually come
// back, or is this entry starting from an empty checklist? Used to pick
// the right confirmation copy and success message below, so the UI never
// tells the user progress "will be reset" when it's actually about to be
// recovered.
function hasRecoveredProgress(skillProgress) {
  if (!skillProgress) return false;
  return Object.values(skillProgress).some(
    phase => phase && Object.keys(phase).length > 0
  );
}

// ─── Single history card ─────────────────────────────────────────────────────

function HistoryCard({ entry, userId, isActive, onRestored }) {
  const [expanded,   setExpanded]   = useState(false);
  const [detail,     setDetail]     = useState(null);
  const [loadingDet, setLoadingDet] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [restoring,  setRestoring]  = useState(false);
  const [doneMsg,    setDoneMsg]    = useState("");

  const navigate = useNavigate();

  async function handleExpand() {
    if (expanded) { setExpanded(false); return; }
    setExpanded(true);
    if (detail) return; // already loaded
    setLoadingDet(true);
    try {
      const res = await getRoadmapHistoryEntry(userId, entry.id);
      setDetail(res.data);
    } catch {
      // If fetch fails, we still show the card summary — not catastrophic.
    }
    setLoadingDet(false);
  }

  // Whether THIS entry has a Tracker snapshot waiting to come back, once
  // its detail has loaded. Drives the confirmation copy below — undefined
  // (detail not loaded yet) reads as "unknown", so the copy stays neutral
  // rather than confidently claiming either outcome before it can know.
  const detailHasProgress = detail ? hasRecoveredProgress(detail.skill_progress) : null;

  async function handleRestore() {
    setRestoring(true);
    try {
      const res = await restoreFromHistory(userId, entry.id);
      const restored = res.data;

      // Update localStorage with the restored roadmap so every page that
      // reads roadmap_result immediately reflects the change without a
      // separate load call.
      localStorage.setItem("roadmap_result", JSON.stringify(restored));
      // Clear the jobs cache — job recommendations belong to the old
      // active roadmap and will be regenerated when the user visits Jobs.
      localStorage.removeItem("jobs");

      const recovered = hasRecoveredProgress(restored.skill_progress);
      setDoneMsg(
        recovered
          ? "Roadmap restored, along with your previous Tracker progress for this version! Redirecting to Career Roadmap…"
          : "Roadmap restored! Redirecting to Career Roadmap…"
      );
      onRestored();
      setTimeout(() => navigate("/roadmap"), 1800);
    } catch (e) {
      const detail = e.response?.data?.detail;
      setDoneMsg(`Restore failed: ${typeof detail === "string" ? detail : "Please try again."}`);
      setRestoring(false);
      setConfirming(false);
    }
  }

  const phases = detail?.roadmap?.roadmap || [];

  return (
    <div className={`bg-white rounded-2xl border transition-all overflow-hidden
      ${expanded ? "border-blue-200 shadow-md shadow-blue-50" : "border-gray-100 shadow-sm hover:border-gray-200 hover:shadow-md"}`}>

      {/* Card header */}
      <div className="p-6">
        <div className="flex items-start gap-4">
          {/* Role initials badge */}
          <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-blue-100 to-indigo-100
                          flex items-center justify-center text-sm font-extrabold text-blue-700
                          border border-blue-100 flex-shrink-0">
            {(entry.target_role || "?").slice(0, 2).toUpperCase()}
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div>
                {/* FIX: this always showed entry.target_role (the canonical
                    category, e.g. "AI/ML Engineer"), even after Set as
                    Target had made the ACTIVE roadmap track a specific job
                    title (e.g. "Data Scientist"). Roadmap.jsx shows
                    "Data Scientist (tracked as AI/ML Engineer)" for the
                    same data — this card silently dropped the job-specific
                    half once detail is loaded, showing the fuller title. */}
                <h3 className="font-bold text-gray-900 leading-snug">
                  {detail?.profile?.target_job_title || entry.target_role || "Unknown Role"}
                </h3>
                {detail?.profile?.target_job_title &&
                 detail.profile.target_job_title !== entry.target_role && (
                  <p className="text-[11px] text-gray-400 -mt-0.5">
                    (tracked as {entry.target_role})
                  </p>
                )}
                <p className="text-xs text-gray-400 mt-0.5 flex items-center gap-1">
                  <Clock size={11} />
                  {formatDate(entry.saved_at)}
                </p>
              </div>

              <div className="flex items-center gap-2 flex-shrink-0 flex-wrap">
                {/* Gap % badge */}
                <span className={`text-xs font-extrabold px-2.5 py-1 rounded-xl border ${gapColor(entry.gap_percentage ?? 0)}`}>
                  {entry.gap_percentage ?? "—"}% gap
                </span>
                {/* Phases badge */}
                <span className="text-xs font-semibold text-gray-500 bg-gray-100
                                 px-2.5 py-1 rounded-xl border border-gray-200">
                  {entry.phases_count ?? "—"} phases
                </span>
              </div>
            </div>

            {/* Gap bar */}
            <div className="mt-3 h-1.5 bg-gray-100 rounded-full overflow-hidden">
              <div
                className={`h-1.5 rounded-full ${gapBar(entry.gap_percentage ?? 0)}`}
                style={{ width: `${entry.gap_percentage ?? 0}%` }}
              />
            </div>
          </div>
        </div>

        {/* Card actions */}
        <div className="flex items-center gap-2 mt-4 justify-end">
          {!doneMsg && !restoring && (
            <>
              <button
                onClick={handleExpand}
                className={`flex items-center gap-1.5 text-xs font-bold px-4 py-2.5 rounded-xl
                            transition-colors border
                            ${expanded
                              ? "bg-gray-100 text-gray-600 border-gray-200 hover:bg-gray-200"
                              : "bg-white text-gray-600 border-gray-200 hover:border-blue-300 hover:text-blue-600"}`}>
                {expanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                {expanded ? "Hide Details" : "View Details"}
              </button>
              <button
                onClick={() => { setConfirming(true); setExpanded(true); }}
                className="flex items-center gap-1.5 text-xs font-bold px-4 py-2.5 rounded-xl
                           bg-blue-600 hover:bg-blue-700 text-white transition-colors">
                <RotateCcw size={13} />
                Restore
              </button>
            </>
          )}

          {restoring && (
            <div className="flex items-center gap-2 text-xs text-blue-600 font-semibold">
              <Loader2 size={14} className="animate-spin" />
              Restoring…
            </div>
          )}

          {doneMsg && !restoring && (
            <p className={`text-xs font-semibold ${doneMsg.startsWith("Restore failed") ? "text-rose-600" : "text-emerald-600"}`}>
              {doneMsg}
            </p>
          )}
        </div>
      </div>

      {/* Expanded content */}
      {expanded && (
        <div className="border-t border-gray-100 bg-gray-50 p-6 space-y-5">

          {/* Restore confirmation */}
          {confirming && !restoring && !doneMsg && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
              <div className="flex items-start gap-3">
                <AlertTriangle size={16} className="text-amber-600 flex-shrink-0 mt-0.5" />
                <div className="flex-1">
                  <p className="text-sm font-bold text-amber-800 mb-1">Restore this roadmap?</p>
                  <p className="text-xs text-amber-700 leading-relaxed">
                    This will replace your current active roadmap with the{" "}
                    <strong>{detail?.profile?.target_job_title || entry.target_role}</strong> roadmap from{" "}
                    <strong>{formatDate(entry.saved_at)}</strong>.{" "}
                    {/* FIX: this used to say Tracker progress "will be reset,
                        since the phases and skills will change" — no longer
                        true for every restore. If this entry captured a
                        checklist snapshot the last time its own structure
                        was active, that comes back instead of the Tracker
                        starting empty. Phrasing below reflects whichever
                        case applies once detail has loaded; before that, it
                        stays neutral rather than guessing. */}
                    {detailHasProgress === null
                      ? "Your Roadmap Tracker will switch to whatever this version had saved, or start fresh if it never had any progress recorded."
                      : detailHasProgress
                        ? "Your previous Tracker progress for this exact version will come back with it, since it was still there when this version was last replaced."
                        : "Your Roadmap Tracker will start fresh for this version, since it has no saved progress from before."}
                    {" "}This cannot be undone.
                  </p>
                  <div className="flex gap-2 mt-3">
                    <button
                      onClick={handleRestore}
                      className="bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold
                                 px-4 py-2 rounded-lg transition-colors">
                      Confirm Restore
                    </button>
                    <button
                      onClick={() => setConfirming(false)}
                      className="bg-white border border-gray-200 text-gray-600 hover:text-gray-900
                                 text-xs font-bold px-4 py-2 rounded-lg transition-colors">
                      Cancel
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Loading detail */}
          {loadingDet && (
            <div className="flex items-center justify-center py-6 gap-2 text-gray-400 text-sm">
              <Loader2 size={16} className="animate-spin" />
              Loading roadmap details…
            </div>
          )}

          {/* Skill gap summary */}
          {detail && !loadingDet && (
            <>
              <div className="grid grid-cols-2 gap-4">
                <div className="bg-white rounded-xl border border-gray-200 p-4">
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
                    Matched Skills ({detail.skill_gap?.matched_skills?.length ?? 0})
                  </p>
                  {(detail.skill_gap?.matched_skills || []).slice(0, 5).map(s => (
                    <div key={s} className="flex items-center gap-2 py-1.5 border-b border-gray-50 last:border-0">
                      <div className="w-1.5 h-1.5 bg-emerald-500 rounded-full flex-shrink-0" />
                      <span className="text-xs text-gray-700">{s}</span>
                    </div>
                  ))}
                  {(detail.skill_gap?.matched_skills?.length ?? 0) > 5 && (
                    <p className="text-xs text-gray-400 mt-1">
                      +{detail.skill_gap.matched_skills.length - 5} more
                    </p>
                  )}
                </div>
                <div className="bg-white rounded-xl border border-gray-200 p-4">
                  <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
                    Skills to Learn ({detail.skill_gap?.missing_required_skills?.length ?? 0})
                  </p>
                  {(detail.skill_gap?.missing_required_skills || []).slice(0, 5).map(s => (
                    <div key={s} className="flex items-center gap-2 py-1.5 border-b border-gray-50 last:border-0">
                      <div className="w-1.5 h-1.5 bg-rose-400 rounded-full flex-shrink-0" />
                      <span className="text-xs text-gray-700">{s}</span>
                    </div>
                  ))}
                  {(detail.skill_gap?.missing_required_skills?.length ?? 0) > 5 && (
                    <p className="text-xs text-gray-400 mt-1">
                      +{detail.skill_gap.missing_required_skills.length - 5} more
                    </p>
                  )}
                </div>
              </div>

              {/* Roadmap phases */}
              {phases.length > 0 && (
                <div className="space-y-3">
                  <p className="text-xs font-bold text-gray-500 uppercase tracking-wider">
                    Roadmap Phases
                  </p>
                  {phases.map((phase, idx) => (
                    <div key={idx}
                      className="bg-white rounded-xl border border-gray-200 overflow-hidden">
                      <div className={`bg-gradient-to-r ${PHASE_COLORS[idx % PHASE_COLORS.length]}
                                      px-4 py-3 flex items-center justify-between`}>
                        <div className="flex items-center gap-2">
                          <span className="w-5 h-5 bg-white/20 rounded-full text-white
                                           text-xs font-extrabold flex items-center justify-center">
                            {idx + 1}
                          </span>
                          <span className="text-white font-bold text-sm">
                            {phase.phase_name || `Phase ${idx + 1}`}
                          </span>
                        </div>
                        {phase.estimated_weeks && (
                          <span className="text-white/80 text-xs flex items-center gap-1">
                            <Clock size={11} />
                            {phase.estimated_weeks}w
                          </span>
                        )}
                      </div>
                      <div className="px-4 py-3">
                        <div className="flex flex-wrap gap-1.5">
                          {(phase.skills_to_learn || []).slice(0, 6).map(skill => (
                            <span key={skill}
                              className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">
                              {skill}
                            </span>
                          ))}
                          {(phase.skills_to_learn?.length ?? 0) > 6 && (
                            <span className="text-xs text-gray-400 self-center">
                              +{phase.skills_to_learn.length - 6} more
                            </span>
                          )}
                        </div>
                        {phase.milestone && (
                          <p className="text-xs text-gray-400 mt-2 italic">
                             {phase.milestone}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Restore CTA at bottom of expanded view (when not yet confirming) */}
              {!confirming && !doneMsg && (
                <div className="bg-blue-50 border border-blue-200 rounded-xl p-4
                                flex items-center justify-between gap-4">
                  <div>
                    <p className="text-sm font-bold text-gray-900">
                      Restore this roadmap?
                    </p>
                    <p className="text-xs text-gray-500 mt-0.5">
                      {detailHasProgress
                        ? "This will become your active roadmap, with its previous Tracker progress restored."
                        : "This will become your active roadmap and Tracker starts fresh for it."}
                    </p>
                  </div>
                  <button
                    onClick={() => setConfirming(true)}
                    className="flex-shrink-0 flex items-center gap-1.5 bg-blue-600
                               hover:bg-blue-700 text-white text-xs font-bold
                               px-4 py-2.5 rounded-xl transition-colors">
                    <RotateCcw size={13} />
                    Restore
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

// ─── Page ────────────────────────────────────────────────────────────────────

export default function RoadmapHistory() {
  const navigate = useNavigate();
  const [history,  setHistory]  = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [restored, setRestored] = useState(false);

  const user = JSON.parse(localStorage.getItem("user") || "{}");

  useEffect(() => {
    if (!user.user_id) { navigate("/onboarding"); return; }
    getRoadmapHistory(user.user_id)
      .then(res => setHistory(res.data.history || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return (
    <div className="flex items-center justify-center h-72">
      <div className="text-center">
        <div className="w-12 h-12 border-4 border-blue-600 border-t-transparent
                        rounded-full animate-spin mx-auto mb-4" />
        <p className="text-sm text-gray-400 font-medium">
          Loading your roadmap history…
        </p>
      </div>
    </div>
  );

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-gray-900">Roadmap History</h1>
          <p className="text-sm text-gray-400 mt-1">
            All your previously generated career roadmaps · newest first
          </p>
        </div>
        <div className="flex items-center gap-2 bg-blue-50 border border-blue-200
                        rounded-xl px-4 py-2.5">
          <History size={15} className="text-blue-600" />
          <span className="text-sm font-bold text-blue-700">
            {history.length} roadmap{history.length !== 1 ? "s" : ""}
          </span>
        </div>
      </div>

      {/* Restored banner */}
      {restored && (
        <div className="flex items-center gap-3 bg-emerald-50 border border-emerald-200
                        rounded-2xl px-6 py-4 text-sm text-emerald-700 font-semibold">
          <CheckCircle2 size={16} className="flex-shrink-0" />
          Roadmap restored successfully! Your Career Roadmap page now shows the restored version.
        </div>
      )}

      {/* Empty state */}
      {history.length === 0 && (
        <div className="text-center py-20 bg-white rounded-2xl border border-gray-100 shadow-sm">
          <div className="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center
                          mx-auto mb-4 border border-blue-100">
            <Map size={28} className="text-blue-400" />
          </div>
          <p className="text-sm font-bold text-gray-900 mb-2">No roadmap history yet</p>
          <p className="text-xs text-gray-400 mb-6">
            Each time you generate a new roadmap through Onboarding, Update Goals,
            or setting a job posting as your target, it will appear here.
          </p>
          <button
            onClick={() => navigate("/onboarding")}
            className="inline-flex items-center gap-2 bg-blue-600 hover:bg-blue-700
                       text-white text-sm font-bold px-5 py-2.5 rounded-xl transition-colors">
            <TrendingUp size={15} />
            Generate Your First Roadmap
          </button>
        </div>
      )}

      {/* History list */}
      <div className="space-y-4">
        {history.map((entry, idx) => (
          <HistoryCard
            key={entry.id}
            entry={entry}
            userId={user.user_id}
            isActive={idx === 0}
            onRestored={() => setRestored(true)}
          />
        ))}
      </div>

      {history.length > 0 && (
        <p className="text-xs text-gray-400 text-center pb-2">
          Roadmap History · each version keeps its own Tracker progress
        </p>
      )}
    </div>
  );
}