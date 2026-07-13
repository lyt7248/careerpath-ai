// frontend/src/pages/CompareRoles.jsx
import { useEffect, useState } from "react";
import { GitCompare, DollarSign, TrendingUp, Award, ListChecks, AlertCircle } from "lucide-react";
import { compareRoles, getAvailableRoles } from "../api/client";

const FALLBACK_ROLES = [
  "Data Analyst", "Software Developer", "Cybersecurity Analyst", "Cloud Engineer",
  "AI/ML Engineer", "DevOps Engineer", "IT Project Manager", "Network Engineer",
];

export default function CompareRoles() {
  const cached = JSON.parse(localStorage.getItem("roadmap_result") || "{}");
  const profile = cached.profile || {};
  const currentSkills = profile.current_skills || [];

  const [roles, setRoles] = useState(FALLBACK_ROLES);
  const [roleA, setRoleA] = useState(profile.target_role || FALLBACK_ROLES[0]);
  const [roleB, setRoleB] = useState(
    FALLBACK_ROLES.find(r => r !== (profile.target_role || FALLBACK_ROLES[0])) || FALLBACK_ROLES[1]
  );
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getAvailableRoles()
      .then(r => { if (r.data?.roles?.length) setRoles(r.data.roles); })
      .catch(() => {}); // fallback list is already set
  }, []);

  useEffect(() => {
    if (!roleA || !roleB || roleA === roleB) return;
    runCompare();
  }, [roleA, roleB]);

  async function runCompare() {
    setLoading(true); setError("");
    try {
      const res = await compareRoles(currentSkills, roleA, roleB);
      setResult(res.data);
    } catch (err) {
      const d = err.response?.data?.detail;
      setError(typeof d === "string" ? d : "Comparison failed. Try again.");
      setResult(null);
    }
    setLoading(false);
  }

  const demandLabel = t => (t || "").replace(/-/g, " ").replace(/\b\w/g, c => c.toUpperCase());

  function RoleCard({ data, label, isWinner }) {
    if (!data) return null;
    const matchScore = 100 - (data.gap_percentage || 0);
    return (
      <div className={`bg-white rounded-2xl border-2 shadow-sm p-7 relative
                       ${isWinner ? "border-emerald-300" : "border-gray-100"}`}>
        {isWinner && (
          <span className="absolute -top-3 left-7 bg-emerald-500 text-white text-xs
                           font-bold px-3 py-1 rounded-full shadow-sm">
            Closer skill match
          </span>
        )}
        <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-1">{label}</p>
        <h3 className="font-extrabold text-gray-900 text-lg mb-5">{data.target_role}</h3>

        <div className="mb-6">
          <div className="flex justify-between text-xs text-gray-500 mb-2">
            <span>Skill Match</span>
            <span className="font-extrabold text-blue-600">{matchScore}%</span>
          </div>
          <div className="h-3 bg-gray-100 rounded-full overflow-hidden">
            <div className="h-3 bg-gradient-to-r from-blue-500 to-blue-600 rounded-full"
              style={{ width: `${matchScore}%` }} />
          </div>
          <p className="text-xs text-gray-400 mt-2">
            {data.matched_skills?.length || 0} matched ·{" "}
            {(data.missing_required_skills?.length || 0)} required gaps ·{" "}
            {(data.missing_advanced_skills?.length || 0)} advanced gaps
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 mb-5">
          <div className="bg-gray-50 border border-gray-100 rounded-xl p-4">
            <div className="flex items-center gap-1.5 text-gray-400 mb-1">
              <DollarSign size={12} /><span className="text-xs">Avg Salary</span>
            </div>
            <p className="font-bold text-gray-900 text-sm">
              MYR {(data.avg_salary_myr || 0).toLocaleString()}
            </p>
          </div>
          <div className="bg-gray-50 border border-gray-100 rounded-xl p-4">
            <div className="flex items-center gap-1.5 text-gray-400 mb-1">
              <TrendingUp size={12} /><span className="text-xs">Demand</span>
            </div>
            <p className="font-bold text-gray-900 text-sm">{demandLabel(data.demand_trend)}</p>
          </div>
        </div>

        <div className="mb-5">
          <div className="flex items-center gap-1.5 mb-3">
            <Award size={12} className="text-gray-400" />
            <p className="text-xs font-bold text-gray-400 uppercase tracking-wider">Certifications</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {(data.certifications || []).map(c => (
              <span key={c} className="bg-blue-50 border border-blue-100 text-blue-700
                                       text-xs font-semibold px-3 py-1.5 rounded-full">{c}</span>
            ))}
          </div>
        </div>

        {data.missing_required_with_priority?.length > 0 && (
          <div className="mb-5">
            <div className="flex items-center gap-1.5 mb-3">
              <ListChecks size={12} className="text-gray-400" />
              <p className="text-xs font-bold text-gray-400 uppercase tracking-wider">Top Skill Gaps</p>
            </div>
            <div className="space-y-1.5">
              {data.missing_required_with_priority.slice(0, 4).map(s => (
                <div key={s.skill} className="flex items-center justify-between text-xs">
                  <span className="text-gray-700">{s.skill}</span>
                  <span className={`px-2 py-0.5 rounded-full font-bold
                    ${s.priority === "high" ? "bg-red-50 text-red-500"
                      : s.priority === "medium" ? "bg-amber-50 text-amber-500"
                      : "bg-gray-100 text-gray-400"}`}>{s.priority}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {data.core_tasks?.length > 0 && (
          <div>
            <p className="text-xs font-bold text-gray-400 uppercase tracking-wider mb-3">What You'd Do</p>
            <ul className="space-y-1.5">
              {data.core_tasks.slice(0, 3).map(t => (
                <li key={t} className="text-xs text-gray-600 flex items-start gap-2">
                  <span className="w-1 h-1 bg-gray-400 rounded-full mt-1.5 flex-shrink-0" />{t}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    );
  }

  const winnerIsA = result && result.role_a.gap_percentage < result.role_b.gap_percentage;
  const winnerIsB = result && result.role_b.gap_percentage < result.role_a.gap_percentage;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Compare Roles</h1>
        <p className="text-sm text-gray-400 mt-1">
          See how your current skills stack up against two different ICT career paths
        </p>
      </div>

      {/* Role pickers */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
        <div className="flex items-center gap-4">
          <div className="flex-1">
            <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">Role A</label>
            <select value={roleA} onChange={e => setRoleA(e.target.value)}
              className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm font-semibold
                         text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500">
              {roles.map(r => <option key={r} value={r}>{r}</option>)}
            </select>
          </div>
          <div className="flex-shrink-0 mt-6">
            <GitCompare size={20} className="text-gray-300" />
          </div>
          <div className="flex-1">
            <label className="text-xs font-bold text-gray-400 uppercase tracking-wider block mb-2">Role B</label>
            <select value={roleB} onChange={e => setRoleB(e.target.value)}
              className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm font-semibold
                         text-gray-800 focus:outline-none focus:ring-2 focus:ring-blue-500">
              {roles.map(r => <option key={r} value={r}>{r}</option>)}
            </select>
          </div>
        </div>
        {roleA === roleB && (
          <p className="text-xs text-amber-600 bg-amber-50 border border-amber-200
                        rounded-xl px-4 py-3 mt-4 font-medium">
            Pick two different roles to compare.
          </p>
        )}
        <p className="text-xs text-gray-400 mt-4">
          Based on your {currentSkills.length} current skills from your profile.
        </p>
      </div>

      {error && (
        <div className="flex items-center gap-3 bg-rose-50 border border-rose-200
                        text-rose-700 rounded-2xl px-6 py-4 text-sm font-medium">
          <AlertCircle size={16} className="flex-shrink-0" />{error}
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center h-56">
          <div className="text-center">
            <div className="w-10 h-10 border-4 border-blue-600 border-t-transparent
                            rounded-full animate-spin mx-auto mb-3" />
            <p className="text-sm text-gray-400 font-medium">Comparing roles...</p>
          </div>
        </div>
      ) : result && roleA !== roleB && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <RoleCard data={result.role_a} label="Role A" isWinner={winnerIsA} />
          <RoleCard data={result.role_b} label="Role B" isWinner={winnerIsB} />
        </div>
      )}
    </div>
  );
}