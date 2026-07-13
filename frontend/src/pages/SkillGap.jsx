import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2 } from "lucide-react";

export default function SkillGap() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  useEffect(() => {
    const c = localStorage.getItem("roadmap_result");
    if (!c) { navigate("/onboarding"); return; }
    setData(JSON.parse(c));
  }, []);
  if (!data) return null;

  const { skill_gap, market_data } = data;
  const missingReq = skill_gap?.missing_required_with_priority || [];
  const missingAdv = skill_gap?.missing_advanced_skills || [];
  const matched    = skill_gap?.matched_skills || [];
  const gapPct     = skill_gap?.gap_percentage || 0;
  const matchPct   = 100 - gapPct;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Skill Gap Analysis</h1>
        <p className="text-sm text-gray-400 mt-1">
          Your profile vs Malaysia ICT market demands
        </p>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-4 gap-5">
        {[
          { v:`${gapPct}%`,        l:"Skill Gap",       c:"text-rose-600",    bg:"bg-rose-50 border-rose-100" },
          { v:missingReq.length,   l:"Critical Gaps",   c:"text-amber-600",   bg:"bg-amber-50 border-amber-100" },
          { v:missingAdv.length,   l:"Moderate Gaps",   c:"text-gray-700",    bg:"bg-gray-50 border-gray-200" },
          { v:matched.length,      l:"Skills Matched",  c:"text-emerald-600", bg:"bg-emerald-50 border-emerald-100" },
        ].map((s,i) => (
          <div key={i} className={`rounded-2xl border p-6 ${s.bg}`}>
            <div className={`text-4xl font-extrabold leading-none ${s.c}`}>{s.v}</div>
            <div className="text-xs font-bold text-gray-500 uppercase tracking-wider mt-3">{s.l}</div>
          </div>
        ))}
      </div>

      {/* Readiness bar */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-bold text-gray-900">Overall Role Readiness</h3>
            <p className="text-xs text-gray-400 mt-1">Based on ONET occupational skill requirements</p>
          </div>
          <span className="text-3xl font-extrabold text-blue-600">{matchPct}%</span>
        </div>
        <div className="h-3 bg-gray-100 rounded-full overflow-hidden">
          <div className="h-3 bg-gradient-to-r from-blue-500 to-blue-600 rounded-full"
            style={{width:`${matchPct}%`}} />
        </div>
        <div className="flex justify-between text-xs text-gray-400 mt-2">
          <span>0% : Starting out</span>
          <span>100% : Job-ready</span>
        </div>
      </div>

      {/* Gap columns */}
      <div className="grid grid-cols-2 gap-6">
        {/* Critical */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <div className="flex items-start justify-between mb-6">
            <div>
              <h3 className="font-bold text-gray-900">Critical Gaps</h3>
              <p className="text-xs text-gray-400 mt-1">Required skills with highest demand</p>
            </div>
            <span className="bg-rose-50 border border-rose-100 text-rose-600 text-xs
                             font-bold px-3 py-1.5 rounded-full">
              {missingReq.length} skills
            </span>
          </div>
          {missingReq.length === 0
            ? <p className="text-sm text-gray-400 text-center py-6">No critical gaps!</p>
            : <div className="space-y-5">
                {missingReq.map(item => {
                  const f = Math.min(item.frequency||0,100);
                  const s = item.priority==="high"
                    ? {bar:"bg-rose-500",  badge:"bg-rose-50 text-rose-600"}
                    : item.priority==="medium"
                    ? {bar:"bg-amber-400", badge:"bg-amber-50 text-amber-600"}
                    : {bar:"bg-gray-400",  badge:"bg-gray-100 text-gray-500"};
                  return (
                    <div key={item.skill}>
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="text-sm font-semibold text-gray-800 truncate">
                            {item.skill}
                          </span>
                          <span className={`text-xs px-2 py-0.5 rounded-full font-bold
                                           flex-shrink-0 ${s.badge}`}>
                            {item.priority}
                          </span>
                        </div>
                        <span className="text-xs font-bold text-gray-400 ml-2">{f}%</span>
                      </div>
                      <div className="h-2 bg-gray-100 rounded-full">
                        <div className={`h-2 rounded-full ${s.bar}`} style={{width:`${f}%`}} />
                      </div>
                    </div>
                  );
                })}
              </div>
          }
        </div>

        {/* Moderate */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <div className="flex items-start justify-between mb-6">
            <div>
              <h3 className="font-bold text-gray-900">Moderate Gaps</h3>
              <p className="text-xs text-gray-400 mt-1">Advanced skills to acquire over time</p>
            </div>
            <span className="bg-gray-100 text-gray-600 text-xs font-bold
                             px-3 py-1.5 rounded-full">
              {missingAdv.length} skills
            </span>
          </div>
          {missingAdv.length === 0
            ? <p className="text-sm text-gray-400 text-center py-6">No moderate gaps.</p>
            : <div className="space-y-5">
                {missingAdv.map(skill => (
                  <div key={skill}>
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-sm font-semibold text-gray-700">{skill}</span>
                      <span className="text-xs text-gray-400">Advanced</span>
                    </div>
                    <div className="h-2 bg-gray-100 rounded-full">
                      <div className="h-2 bg-gray-300 rounded-full w-2/5" />
                    </div>
                  </div>
                ))}
              </div>
          }
        </div>
      </div>

      {/* Bottom row */}
      <div className="grid grid-cols-2 gap-6">
        {/* Matched */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <div className="flex items-start justify-between mb-6">
            <div>
              <div className="flex items-center gap-2">
                <CheckCircle2 size={16} className="text-emerald-500 flex-shrink-0" />
                <h3 className="font-bold text-gray-900">Matched Skills</h3>
              </div>
              <p className="text-xs text-gray-400 mt-1">Skills you have that apply here</p>
            </div>
            <span className="bg-emerald-50 border border-emerald-100 text-emerald-600
                             text-xs font-bold px-3 py-1.5 rounded-full">
              {matched.length} matched
            </span>
          </div>
          {matched.length === 0
            ? <p className="text-xs text-gray-400">No matches yet.</p>
            : <div className="flex flex-wrap gap-2">
                {matched.map(skill => (
                  <span key={skill} className="text-xs bg-blue-600 text-white font-semibold
                                               px-3 py-1.5 rounded-full">{skill}</span>
                ))}
              </div>
          }
        </div>

        {/* Market */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <h3 className="font-bold text-gray-900 mb-1">Market Intelligence · MY</h3>
          <p className="text-xs text-gray-400 mb-6">ONET + JobStreet 2024–2025</p>
          <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-1">
            Recommended Certifications
          </p>
          <p className="text-[11px] text-gray-400 mb-3">For this role, not certifications you currently hold</p>
          <div className="space-y-2 mb-6">
            {market_data?.top_certifications?.map(c => (
              <div key={c} className="flex items-center gap-2 bg-blue-50 border
                                      border-blue-100 rounded-xl px-3 py-2.5
                                      text-xs text-blue-800 font-medium">
                <span className="w-1.5 h-1.5 bg-blue-500 rounded-full flex-shrink-0" />
                {c}
              </div>
            ))}
          </div>
          <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">
            Related Roles
          </p>
          <div className="flex flex-wrap gap-2">
            {market_data?.related_roles?.map(r => (
              <span key={r} className="text-xs bg-gray-50 border border-gray-200
                                       text-gray-600 px-3 py-1 rounded-full">
                {r}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Core tasks */}
      {skill_gap?.core_tasks?.length > 0 && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <h3 className="font-bold text-gray-900 mb-1">Core Tasks in This Role</h3>
          <p className="text-xs text-gray-400 mb-6">Day-to-day responsibilities</p>
          <div className="grid grid-cols-2 gap-3">
            {skill_gap.core_tasks.map((t,i) => (
              <div key={i} className="flex items-start gap-3 bg-gray-50 rounded-xl p-4">
                <span className="w-6 h-6 bg-blue-100 text-blue-700 rounded-lg flex
                                 items-center justify-center text-xs font-bold
                                 flex-shrink-0">{i+1}</span>
                <span className="text-xs text-gray-700 leading-relaxed">{t}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}