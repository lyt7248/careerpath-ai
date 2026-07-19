import { useEffect, useState } from "react";
import { MapPin, DollarSign, CheckCircle2, Lightbulb, Target, Bookmark, BookmarkCheck, Briefcase,
         ChevronLeft, ChevronRight, Clock, Lock } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { getJobs, saveJob, getSavedJobs, deleteSavedJob, updateTarget, searchJobs } from "../api/client";
import { Search, X } from "lucide-react";

const PAGE_SIZE = 10;
const FETCH_BATCH = 50; // fetch a generous batch once, then paginate the display client-side

export default function Jobs() {
  const navigate = useNavigate();
  const [jobs,      setJobs]      = useState([]);
  const [loading,   setLoading]   = useState(true);
  const [selected,  setSelected]  = useState(null);
  const [locFilter, setLocFilter] = useState("All");
  const [matchFilter, setMatchFilter] = useState("All");
  const [replacingId, setReplacingId] = useState(null);
  const [replaceMsg, setReplaceMsg] = useState("");
  const [confirmingJob, setConfirmingJob] = useState(null);
  const [savedIds, setSavedIds] = useState(new Set());
  const [expandedDescriptions, setExpandedDescriptions] = useState(new Set());
  const [savingId, setSavingId] = useState(null);
  const [showSavedOnly, setShowSavedOnly] = useState(false);
  const [searchQuery, setSearchQuery]   = useState("");
  const [searchActive, setSearchActive] = useState(false);
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  function getProfile() {
    const cached = localStorage.getItem("roadmap_result");
    return cached ? JSON.parse(cached).profile : null;
  }

  // Checks whether a job card is the user's current active target, so
  // "Set as Target" isn't re-clickable for a job that's already driving
  // the roadmap (which would trigger a pointless regeneration + Tracker
  // reset). Compared on both title and company, since two different
  // employers can post identically-titled roles.
  const currentProfile = getProfile();
  function isCurrentTarget(job) {
    if (!currentProfile?.target_job_title) return false;
    return (
      currentProfile.target_job_title === job.title &&
      (currentProfile.target_company || "") === (job.company || "")
    );
  }

  useEffect(() => {
    const profile = getProfile();
    if (!profile) { navigate("/onboarding"); return; }
    const cj = localStorage.getItem("jobs");
    if (cj) { setJobs(JSON.parse(cj)); setLoading(false); return; }
    getJobs(profile, FETCH_BATCH)
      .then(r => { setJobs(r.data.jobs||[]); localStorage.setItem("jobs", JSON.stringify(r.data.jobs||[])); })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  async function runSearch() {
    const profile = getProfile();
    if (!profile || !searchQuery.trim()) return;
    setSearching(true);
    try {
      const r = await searchJobs(profile, searchQuery.trim(), FETCH_BATCH);
      setSearchResults(r.data.jobs || []);
      setSearchActive(true);
      setCurrentPage(1);
    } catch (e) { console.error(e); }
    setSearching(false);
  }

  function clearSearch() {
    setSearchActive(false);
    setSearchQuery("");
    setSearchResults([]);
    setCurrentPage(1);
  }

  useEffect(() => {
    if (!user.user_id) return;
    getSavedJobs(user.user_id)
      .then(r => setSavedIds(new Set((r.data.jobs||[]).map(j => String(j.job_id)))))
      .catch(console.error);
  }, []);

  useEffect(() => {
    setCurrentPage(1);
  }, [locFilter, matchFilter, showSavedOnly]);

  async function toggleSave(job) {
    const jobId = String(job.job_id);
    setSavingId(jobId);
    try {
      if (savedIds.has(jobId)) {
        await deleteSavedJob(user.user_id, jobId);
        setSavedIds(prev => { const next = new Set(prev); next.delete(jobId); return next; });
      } else {
        await saveJob(user.user_id, job);
        setSavedIds(prev => new Set(prev).add(jobId));
      }
    } catch (e) {
      console.error("Failed to toggle saved job:", e);
    }
    setSavingId(null);
  }

  function handleSetTarget(job) {
    if (!job.role_category) {
      setReplaceMsg(
        `Can't set this as target, this job posting is missing a role ` +
        `category, so the skill gap engine has nothing to compute against. ` +
        `Try a different job, or set your target via Update Goals instead.`
      );
      return;
    }
    setConfirmingJob(job);
  }

  async function confirmSetTarget(job) {
    const roleCategory = job.role_category;
    const jobId = String(job.job_id);
    setConfirmingJob(null);
    setReplacingId(jobId);
    try {
      const res = await updateTarget(
        user.user_id, roleCategory, job.title, job.company,
        job.required_skills || [], job.preferred_skills || [],
        job.salary_min || null, job.salary_max || null
      );
      localStorage.setItem("roadmap_result", JSON.stringify(res.data));
      localStorage.removeItem("jobs");
      const gapPct = res.data?.skill_gap?.gap_percentage;
      const isJobSpecific = res.data?.skill_gap?.job_specific;
      setReplaceMsg(
        `Target updated to "${job.title}" at ${job.company} (${roleCategory}). ` +
        `New skill gap: ${gapPct}%${isJobSpecific ? " (based on this job's specific requirements)" : ""}. ` +
        `Roadmap and Tracker progress have been reset.`
      );
      setTimeout(() => { setSelected(null); setReplaceMsg(""); }, 5000);
    } catch(e) {
      const detail = e.response?.data?.detail;
      setReplaceMsg(typeof detail === "string" ? detail : "Failed to update. Try again.");
    }
    setReplacingId(null);
  }

  const minMatch = { "All":0, "30%+":30, "50%+":50, "70%+":70 };
  const baseList = searchActive ? searchResults : jobs;
  const filtered = baseList.filter(j =>
    (locFilter==="All" || j.location?.toLowerCase().includes(locFilter.toLowerCase())) &&
    j.match_percentage >= (minMatch[matchFilter]||0) &&
    (!showSavedOnly || savedIds.has(String(j.job_id)))
  );
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage  = Math.min(currentPage, pageCount);
  const pageItems = filtered.slice((safePage-1)*PAGE_SIZE, safePage*PAGE_SIZE);

  const matchColor = p => p>=70?"text-emerald-600":p>=40?"text-amber-500":"text-rose-500";
  const matchBg    = p => p>=70?"bg-emerald-50 border-emerald-200":p>=40?"bg-amber-50 border-amber-200":"bg-rose-50 border-rose-200";
  const matchBar   = p => p>=70?"bg-emerald-500":p>=40?"bg-amber-400":"bg-rose-400";
  const clean      = t => typeof t==="string" ? t.replace(/[^\x20-\x7E]/g," ").trim() : String(t||"");

  if (loading) return (
    <div className="flex items-center justify-center h-72">
      <div className="text-center">
        <div className="w-12 h-12 border-4 border-blue-600 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
        <p className="text-sm text-gray-400 font-medium">
          Matching your profile against JobStreet Malaysia...
        </p>
      </div>
    </div>
  );

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Job Recommendations</h1>
        <p className="text-sm text-gray-400 mt-1">
          Matched to your profile · JobStreet Malaysia dataset
        </p>
      </div>

      {replaceMsg && (
        <div className="bg-emerald-50 border border-emerald-200 rounded-2xl px-6 py-4
                        text-sm text-emerald-700 font-semibold">
          {replaceMsg}
        </div>
      )}

      {/* Search across the full job dataset, beyond your auto-matched role */}
      <div className="flex items-center gap-3">
        <div className="relative flex-1 max-w-md">
          <Search size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            type="text" value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter") runSearch(); }}
            placeholder="Search any job title, company, or role (e.g. SOC Analyst)"
            className="w-full border border-gray-200 bg-white rounded-xl pl-10 pr-4 py-2.5 text-sm
                       text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
        <button onClick={() => runSearch()} disabled={!searchQuery.trim() || searching}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white text-sm font-semibold
                     px-5 py-2.5 rounded-xl transition-colors flex-shrink-0">
          {searching ? "Searching..." : "Search"}
        </button>
        {searchActive && (
          <button onClick={clearSearch}
            className="flex items-center gap-1.5 text-sm font-semibold text-gray-500
                       hover:text-gray-700 px-3 py-2.5 flex-shrink-0">
            <X size={14} /> Clear search
          </button>
        )}
      </div>
      {searchActive && (
        <p className="text-xs text-gray-400 -mt-5">
          Showing search results for "<span className="font-semibold text-gray-600">{searchQuery}</span>"
          across all jobs, not limited to your target role.
        </p>
      )}

      {/* Filters */}
      <div className="flex items-center gap-3">
        <select value={locFilter} onChange={e=>setLocFilter(e.target.value)}
          className="border border-gray-200 bg-white rounded-xl px-4 py-2.5 text-sm
                     text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500">
          {["All","Kuala Lumpur","Petaling Jaya","Selangor",
            "Cyberjaya","Shah Alam","Penang"].map(l => (
            <option key={l} value={l}>{l==="All"?"All Locations":l}</option>
          ))}
        </select>
        <select value={matchFilter} onChange={e=>setMatchFilter(e.target.value)}
          className="border border-gray-200 bg-white rounded-xl px-4 py-2.5 text-sm
                     text-gray-700 focus:outline-none focus:ring-2 focus:ring-blue-500">
          {["All","30%+","50%+","70%+"].map(m => (
            <option key={m} value={m}>{m==="All"?"All match":`Min ${m}`}</option>
          ))}
        </select>
        <button onClick={() => setShowSavedOnly(s => !s)}
          className={`flex items-center gap-1.5 text-sm font-semibold px-4 py-2.5 rounded-xl
                      border transition-colors
                      ${showSavedOnly
                        ? "bg-blue-600 text-white border-blue-600"
                        : "bg-white text-gray-600 border-gray-200 hover:border-blue-300"}`}>
          {showSavedOnly ? <BookmarkCheck size={14} /> : <Bookmark size={14} />}
          Saved {savedIds.size > 0 ? `(${savedIds.size})` : ""}
        </button>
        <div className="ml-auto flex items-center gap-2">
          <span className="w-7 h-7 bg-blue-600 text-white text-xs font-extrabold
                           rounded-full flex items-center justify-center">
            {filtered.length}
          </span>
          <span className="text-sm text-gray-500 font-medium">
            {searchActive ? "results" : "jobs matched"}
          </span>
        </div>
      </div>

      {/* Job list */}
      <div className="space-y-4">
        {filtered.length === 0 && (
          <div className="text-center py-16 text-gray-400">
            <Briefcase size={36} className="mx-auto mb-3 text-gray-300" />
            <p className="text-sm">
              {showSavedOnly ? "You haven't saved any jobs yet."
                : searchActive ? `No jobs found for "${searchQuery}".`
                : "No jobs match your filters."}
            </p>
          </div>
        )}
        {pageItems.map(job => {
          const pct    = job.match_percentage || 0;
          const salary = job.salary_min && job.salary_max
            ? `MYR ${job.salary_min.toLocaleString()} – ${job.salary_max.toLocaleString()}`
            : "Salary not disclosed";
          const isOpen = selected?.job_id === job.job_id;
          const jobId  = String(job.job_id);
          const isSaved = savedIds.has(jobId);
          const isReplacing = replacingId === jobId;
          const isTarget = isCurrentTarget(job);

          return (
            <div key={job.job_id}
              className={`bg-white rounded-2xl border transition-all overflow-hidden
                ${isTarget ? "border-emerald-300 shadow-md shadow-emerald-50"
                 : isOpen ? "border-blue-200 shadow-md shadow-blue-50"
                         : "border-gray-100 shadow-sm hover:border-gray-200 hover:shadow-md"}`}>
              <div className="p-6">
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-blue-100
                                  to-indigo-100 flex items-center justify-center text-sm
                                  font-extrabold text-blue-700 border border-blue-100 flex-shrink-0">
                    {clean(job.company).slice(0,2).toUpperCase()}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-start justify-between gap-4">
                      <div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="font-bold text-gray-900 leading-snug">
                            {clean(job.title)}
                          </h3>
                          {/* Badges the user's currently active target
                              clearly, instead of showing a re-clickable
                              "Set as Target" as if nothing had happened yet. */}
                          {isTarget && (
                            <span className="flex items-center gap-1 bg-emerald-100 text-emerald-700
                                             text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0">
                              <CheckCircle2 size={11} /> Current Target
                            </span>
                          )}
                        </div>
                        <p className="text-sm text-gray-500 mt-0.5">{clean(job.company)}</p>
                      </div>
                      <div className="flex items-center gap-2 flex-shrink-0">
                        <button
                          onClick={() => toggleSave(job)}
                          disabled={savingId===jobId}
                          title={isSaved ? "Remove from saved" : "Save this job"}
                          className={`w-9 h-9 rounded-xl border flex items-center justify-center
                                      transition-colors disabled:opacity-40
                                      ${isSaved
                                        ? "bg-blue-600 border-blue-600 text-white"
                                        : "bg-white border-gray-200 text-gray-400 hover:border-blue-300 hover:text-blue-500"}`}>
                          {isSaved ? <BookmarkCheck size={15} /> : <Bookmark size={15} />}
                        </button>
                        <div className={`px-3 py-2 rounded-xl border text-xs
                                         font-extrabold ${matchBg(pct)}`}>
                          <span className={matchColor(pct)}>{pct}% match</span>
                        </div>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-4 mt-3 text-xs text-gray-400">
                      <span className="flex items-center gap-1"><MapPin size={12} />{clean(job.location)}</span>
                      <span className="flex items-center gap-1"><DollarSign size={12} />{salary}</span>
                      {/* experience_required comes from job_recommender_agent.py */}
                      {job.experience_required && job.experience_required !== "Not specified" && (
                        <span className="flex items-center gap-1">
                          <Clock size={12} />{job.experience_required} experience
                        </span>
                      )}
                    </div>
                    <div className="mt-3 h-2 bg-gray-100 rounded-full overflow-hidden">
                      <div className={`h-2 rounded-full ${matchBar(pct)}`}
                        style={{width:`${pct}%`}} />
                    </div>
                    <div className="flex flex-wrap gap-1.5 mt-3">
                      {job.matched_skills?.map(s => (
                        <span key={s} className="bg-blue-600 text-white text-xs font-semibold
                                                  px-2.5 py-1 rounded-full">{s}</span>
                      ))}
                      {job.missing_skills?.slice(0,4).map(s => (
                        <span key={s} className="border border-dashed border-gray-300 text-gray-400
                                                  text-xs px-2.5 py-1 rounded-full bg-gray-50">
                          {s}
                        </span>
                      ))}
                      {job.missing_skills?.length > 4 && (
                        <span className="text-xs text-gray-400 self-center">
                          +{job.missing_skills.length-4} more
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                <div className="flex justify-end mt-4">
                  <button onClick={() => setSelected(isOpen ? null : job)}
                    className={`text-xs font-bold px-5 py-2.5 rounded-xl transition-colors
                      ${isOpen ? "bg-gray-100 text-gray-600 hover:bg-gray-200"
                               : "bg-blue-600 text-white hover:bg-blue-700"}`}>
                    {isOpen ? "Close" : "View Skill Gap"}
                  </button>
                </div>
              </div>

              {isOpen && (
                <div className="border-t border-gray-100 bg-gray-50 p-6">
                  {job.description && (() => {
                    const cleanedDesc = clean(job.description);
                    const isLong = cleanedDesc.length > 320;
                    const isExpanded = expandedDescriptions.has(jobId);
                    const displayText = (isLong && !isExpanded)
                      ? cleanedDesc.slice(0, 320) + "..."
                      : cleanedDesc;
                    return (
                      <div className="bg-white border border-gray-200 rounded-xl p-4 mb-5">
                        <p className="text-xs text-gray-500 leading-relaxed">
                          {displayText}
                        </p>
                        {/* Full description available on demand instead of
                            a fixed-length truncation that could cut off
                            mid-sentence. */}
                        {isLong && (
                          <button
                            onClick={() => setExpandedDescriptions(prev => {
                              const next = new Set(prev);
                              if (isExpanded) next.delete(jobId); else next.add(jobId);
                              return next;
                            })}
                            className="text-xs font-bold text-blue-600 hover:text-blue-800
                                       mt-2 transition-colors">
                            {isExpanded ? "Show less" : "Show more"}
                          </button>
                        )}
                      </div>
                    );
                  })()}
                  <div className="grid grid-cols-2 gap-4 mb-5">
                    {[
                      { title:`Your Matched Skills (${job.matched_skills?.length||0})`,
                        items: job.matched_skills||[], color:"emerald", none:"No matched skills yet." },
                      { title:`Skills You Need (${job.missing_skills?.length||0})`,
                        items: job.missing_skills||[], color:"rose",
                        none:"You meet all requirements!" },
                    ].map(col => (
                      <div key={col.title}
                        className="bg-white rounded-xl border border-gray-200 p-5">
                        <p className="text-xs font-bold text-gray-500 uppercase tracking-wider mb-4">
                          {col.title}
                        </p>
                        {col.items.length === 0
                          ? <p className={`text-xs text-${col.color}-600 font-semibold`}>{col.none}</p>
                          : col.items.map(s => (
                              <div key={s} className="flex items-center gap-2 py-2
                                                      border-b border-gray-50 last:border-0">
                                <div className={`w-1.5 h-1.5 bg-${col.color}-500 rounded-full`} />
                                <span className="text-xs text-gray-700">{s}</span>
                              </div>
                            ))
                        }
                      </div>
                    ))}
                  </div>
                  {job.missing_skills?.length > 0 && (
                    <div className="bg-blue-50 border border-blue-200 rounded-xl px-5 py-3
                                    text-xs text-blue-700 mb-5">
                      Focus on: <strong>{job.missing_skills.slice(0,3).join(", ")}</strong> first.
                    </div>
                  )}
                  <div className="bg-white border-2 border-blue-200 rounded-xl p-5">
                    {isTarget ? (
                      // Not re-clickable for the job that's already the active target.
                      <div className="bg-emerald-50 border border-emerald-200 rounded-xl p-4
                                      flex items-center gap-3">
                        <CheckCircle2 size={20} className="text-emerald-600 flex-shrink-0" />
                        <div>
                          <p className="text-xs font-bold text-emerald-800">
                            This is your current target
                          </p>
                          <p className="text-xs text-emerald-600 mt-0.5">
                            Your roadmap is already built around this posting.
                          </p>
                        </div>
                      </div>
                    ) : isReplacing ? (
                      <div className="bg-blue-50 border border-blue-200 rounded-xl p-4
                                      flex items-center gap-3">
                        <div className="w-8 h-8 border-4 border-blue-200 border-t-blue-600
                                        rounded-full animate-spin flex-shrink-0" />
                        <div>
                          <p className="text-xs font-bold text-blue-800">
                            Updating your roadmap…
                          </p>
                          <p className="text-xs text-blue-600 mt-0.5">
                            Please don't navigate away until this finishes.
                          </p>
                        </div>
                      </div>
                    ) : confirmingJob === job ? (
                      <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
                        <p className="text-xs font-bold text-amber-800 mb-1">
                          Replace your current target?
                        </p>
                        <p className="text-xs text-amber-700 leading-relaxed mb-3">
                          {(job.required_skills?.length || 0) > 0
                            ? `Your skill gap will be calculated against THIS JOB's specific required skills (not just the generic "${job.role_category}" category), so it reflects how ready you actually are for this posting. `
                            : `This job listed no extractable skills, so your skill gap will use the generic "${job.role_category}" category instead. `}
                          Your current Roadmap Tracker progress will be reset, since the new roadmap will have different phases and skills.
                        </p>
                        <div className="flex gap-2">
                          <button onClick={() => confirmSetTarget(job)}
                            className="flex-1 bg-amber-600 hover:bg-amber-700 text-white
                                       text-xs font-bold px-4 py-2.5 rounded-xl transition-colors">
                            Yes, set as target
                          </button>
                          <button onClick={() => setConfirmingJob(null)}
                            className="flex-1 bg-white border border-amber-200 text-amber-700
                                       hover:bg-amber-50 text-xs font-bold px-4 py-2.5 rounded-xl
                                       transition-colors">
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="flex items-start justify-between gap-5">
                        <div>
                          <p className="font-bold text-gray-900 mb-1">Use This Job as Your Target?</p>
                          <p className="text-xs text-gray-500 leading-relaxed">
                            Replace your current roadmap target with{" "}
                            <strong>{clean(job.title)}</strong> at{" "}
                            <strong>{clean(job.company)}</strong>.
                          </p>
                        </div>
                        <button onClick={() => handleSetTarget(job)} disabled={!!replacingId}
                          className="flex-shrink-0 bg-blue-600 hover:bg-blue-700 text-white
                                     text-xs font-bold px-5 py-3 rounded-xl transition-colors
                                     disabled:opacity-50 whitespace-nowrap">
                          Set as Target
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {pageCount > 1 && (
        <div className="flex items-center justify-center gap-1.5 pt-2">
          <button onClick={() => setCurrentPage(p => Math.max(1, p-1))} disabled={safePage===1}
            className="p-2 rounded-lg border border-gray-200 text-gray-500 disabled:opacity-30
                       hover:bg-gray-50 transition-colors">
            <ChevronLeft size={16} />
          </button>
          {Array.from({length: pageCount}, (_, i) => i+1).map(p => (
            <button key={p} onClick={() => setCurrentPage(p)}
              className={`w-9 h-9 rounded-lg text-sm font-semibold transition-colors
                         ${p===safePage ? "bg-blue-600 text-white"
                                        : "text-gray-600 hover:bg-gray-100"}`}>
              {p}
            </button>
          ))}
          <button onClick={() => setCurrentPage(p => Math.min(pageCount, p+1))} disabled={safePage===pageCount}
            className="p-2 rounded-lg border border-gray-200 text-gray-500 disabled:opacity-30
                       hover:bg-gray-50 transition-colors">
            <ChevronRight size={16} />
          </button>
        </div>
      )}

      <p className="text-xs text-gray-400 text-center pb-2">
        Job Recommendation Agent
      </p>
    </div>
  );
}