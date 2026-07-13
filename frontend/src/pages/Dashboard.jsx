import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { loadRoadmap } from "../api/client";

export default function Dashboard() {
  const navigate = useNavigate();
  const [data, setData]       = useState(null);
  const [loading, setLoading] = useState(true);
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  useEffect(() => {
    const cached = localStorage.getItem("roadmap_result");
    if (cached) { setData(JSON.parse(cached)); setLoading(false); return; }
    loadRoadmap(user.user_id)
      .then(res => { setData(res.data); localStorage.setItem("roadmap_result", JSON.stringify(res.data)); })
      .catch(() => navigate("/onboarding"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return (
    <div className="flex items-center justify-center h-72">
      <div className="text-center">
        <div className="w-12 h-12 border-4 border-blue-600 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
        <p className="text-sm text-gray-400 font-medium">Loading your dashboard...</p>
      </div>
    </div>
  );
  if (!data) return null;

  const { profile, skill_gap, market_data } = data;
  const matched    = skill_gap?.matched_skills || [];
  const missingReq = skill_gap?.missing_required_with_priority || [];
  const missingAdv = skill_gap?.missing_advanced_skills || [];
  const matchScore = 100 - (skill_gap?.gap_percentage || 0);
  const demand     = (market_data?.demand_trend || "").replace(/-/g," ").replace(/\b\w/g,c=>c.toUpperCase());

  return (
    <div className="space-y-6">

      {/* Page title */}
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Dashboard</h1>
        <p className="text-sm text-gray-400 mt-1">Your AI-generated career overview</p>
      </div>

      {/* Banner */}
      <div className="bg-gradient-to-br from-blue-600 to-indigo-700 rounded-2xl p-7 text-white shadow-lg shadow-blue-100">
        <p className="text-xs font-bold uppercase tracking-widest text-blue-200 mb-2">
          Career Guidance · 6 AI Agents Active
        </p>
        <h2 className="text-2xl font-extrabold mb-2">Welcome back, {user.name?.split(" ")[0]} </h2>
        <p className="text-blue-100 text-sm mb-5 leading-relaxed">
          Targeting <strong className="text-white">{profile?.target_job_title || profile?.target_role}</strong>
          {profile?.target_company && (
            <> at <strong className="text-white">{profile.target_company}</strong></>
          )} from{" "}
          <span className="text-blue-200">{profile?.current_role}</span>.
          {profile?.target_job_title && profile.target_job_title !== profile?.target_role && (
            <span className="text-blue-300 text-xs"> (tracked as {profile.target_role})</span>
          )}
        </p>
        <div className="flex flex-wrap gap-2">
          {[
            `${profile?.experience_years} yrs experience`,
            `${skill_gap?.gap_percentage}% skill gap`,
            `${matched.length} skills matched`,
          ].map(t => (
            <span key={t} className="bg-white/15 border border-white/20 text-white
                                     text-xs font-semibold px-3 py-1.5 rounded-full">{t}</span>
          ))}
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { v:`${matchScore}%`,   l:"Role Match",     s:`${skill_gap?.gap_percentage}% to close`, accent:true },
          { v:missingReq.length+missingAdv.length, l:"Skill Gaps", s:`${missingReq.length} critical` },
          { v:matched.length,     l:"Skills Matched", s:matched[0] || "—" },
          { v:`MYR ${(skill_gap?.avg_salary_myr ?? market_data?.avg_salary_myr ?? 0).toLocaleString()}`, l:"Avg Salary", s:demand },
        ].map((c,i) => (
          <div key={i} className={`rounded-2xl p-5 flex flex-col gap-2
            ${c.accent ? "bg-blue-600 text-white shadow-md shadow-blue-100"
                       : "bg-white border border-gray-100 shadow-sm"}`}>
            <span className={`text-3xl font-extrabold leading-none tracking-tight
              ${c.accent ? "text-white" : "text-gray-900"}`}>{c.v}</span>
            <span className={`text-xs font-bold uppercase tracking-wider
              ${c.accent ? "text-blue-200" : "text-gray-400"}`}>{c.l}</span>
            <span className={`text-xs ${c.accent ? "text-blue-300" : "text-gray-400"}`}>{c.s}</span>
          </div>
        ))}
      </div>

      {/* Content grid */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
        <div className="flex items-start justify-between mb-6">
          <div>
            <h3 className="font-bold text-gray-900 text-base">Critical Skill Gaps</h3>
            <p className="text-sm text-gray-400 mt-1">Highest demand skills you are missing</p>
          </div>
          <span className="bg-red-50 border border-red-100 text-red-600 text-xs
                           font-bold px-3 py-1.5 rounded-full flex-shrink-0 ml-3">
            {missingReq.length} critical
          </span>
        </div>
        <div className="space-y-5">
          {missingReq.slice(0,5).map(item => {
            const f = Math.min(item.frequency||0,100);
            return (
              <div key={item.skill}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-sm font-semibold text-gray-800 truncate">{item.skill}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-bold flex-shrink-0
                      ${item.priority==="high"   ? "bg-red-50 text-red-500"
                      : item.priority==="medium" ? "bg-amber-50 text-amber-500"
                      : "bg-gray-100 text-gray-400"}`}>{item.priority}</span>
                  </div>
                  <span className="text-xs font-bold text-gray-400 ml-2">{f}%</span>
                </div>
                <div className="h-2 bg-gray-100 rounded-full overflow-hidden">
                  <div className="h-2 bg-blue-600 rounded-full" style={{width:`${f}%`}} />
                </div>
              </div>
            );
          })}
        </div>
        {missingAdv.length > 0 && (
          <div className="mt-6 pt-5 border-t border-gray-100">
            <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">Advanced Gaps</p>
            <div className="flex flex-wrap gap-2">
              {missingAdv.map(s => (
                <span key={s} className="text-xs border border-dashed border-gray-300
                                         text-gray-400 px-3 py-1 rounded-full bg-gray-50">{s}</span>
              ))}
            </div>
          </div>
        )}
        <div className="mt-6 pt-5 border-t border-gray-100">
          <button onClick={() => navigate("/skill-gap")}
            className="text-sm font-semibold text-blue-600 hover:text-blue-700">
            View full skill gap analysis, matched skills, and market intelligence →
          </button>
        </div>
      </div>

    </div>
  );
}