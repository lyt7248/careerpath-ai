import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search, HelpCircle, BarChart2, Target, CheckCircle2, FileText, Briefcase, Database } from "lucide-react";

export default function Explainability() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  useEffect(() => {
    const c = localStorage.getItem("roadmap_result");
    if (!c) { navigate("/onboarding"); return; }
    setData(JSON.parse(c));
  }, []);
  if (!data) return null;

  const { explanation } = data;
  if (!explanation) return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Explainability</h1>
      </div>
      <div className="bg-amber-50 border border-amber-200 rounded-2xl p-6 text-amber-800 text-sm">
        No explanation data. Regenerate your roadmap from the Dashboard.
      </div>
    </div>
  );

  const COLORS = [
    { num:"bg-blue-600",   border:"border-blue-200",   bg:"bg-blue-50/50"   },
    { num:"bg-indigo-600", border:"border-indigo-200", bg:"bg-indigo-50/50" },
    { num:"bg-violet-600", border:"border-violet-200", bg:"bg-violet-50/50" },
  ];

  const PHASE_COLS = [
    { label:"Why This Phase",   Icon:HelpCircle, bg:"bg-white"         },
    { label:"Market Evidence",  Icon:BarChart2,  bg:"bg-gray-50"       },
    { label:"Expected Outcome", Icon:Target,     bg:"bg-blue-50/40"    },
  ];

  const DATA_SOURCES = [
    { Icon:FileText,  title:"ONET Occupational Data",  sub:"Skill frequency · Jul 2024–Jun 2025", color:"bg-blue-50 border-blue-100 text-blue-600"    },
    { Icon:Briefcase, title:"JobStreet Malaysia",       sub:"2,016 real ICT job postings",         color:"bg-indigo-50 border-indigo-100 text-indigo-600" },
    { Icon:Database,  title:"ChromaDB Vector Store",   sub:"RAG pipeline · all-MiniLM-L6-v2",    color:"bg-violet-50 border-violet-100 text-violet-600" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-gray-900">Explainability</h1>
        <p className="text-sm text-gray-400 mt-1">
          Why the AI recommended this roadmap : evidence-grounded reasoning
        </p>
      </div>

      {/* Summary banner */}
      <div className="bg-gradient-to-br from-blue-600 to-indigo-700 rounded-2xl p-7
                      text-white shadow-lg shadow-blue-100">
        <div className="flex items-center gap-3 mb-4">
          <div className="w-8 h-8 bg-white/20 rounded-lg flex items-center justify-center flex-shrink-0">
            <Search size={15} className="text-white" />
          </div>
          <span className="text-xs font-bold uppercase tracking-widest text-blue-200">
            AI Reasoning Summary
          </span>
        </div>
        <p className="text-sm leading-relaxed">{explanation.overall_summary || "—"}</p>
      </div>

      {/* Phase explanations */}
      <div className="space-y-5">
        {(explanation.phase_explanations || []).map((pe, idx) => {
          const col = COLORS[idx % 3];
          return (
            <div key={pe.phase}
              className={`bg-white rounded-2xl border shadow-sm overflow-hidden ${col.border}`}>
              <div className="px-6 py-4 border-b border-gray-100 flex items-center gap-3">
                <div className={`w-8 h-8 rounded-xl flex items-center justify-center
                                 text-white text-sm font-extrabold flex-shrink-0 ${col.num}`}>
                  {pe.phase}
                </div>
                <h3 className="font-bold text-gray-900">Phase {pe.phase} : AI Explanation</h3>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-3 divide-y lg:divide-y-0 lg:divide-x divide-gray-100">
                {PHASE_COLS.map((p, i) => {
                  const text = [pe.why_this_phase, pe.market_evidence, pe.expected_outcome][i];
                  return (
                    <div key={p.label} className={`p-6 ${p.bg}`}>
                      <div className="flex items-center gap-2 mb-3">
                        <p.Icon size={14} className="text-gray-400 flex-shrink-0" />
                        <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">
                          {p.label}
                        </span>
                      </div>
                      <p className="text-sm text-gray-700 leading-relaxed">{text || "—"}</p>
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* Trust indicators */}
      {(explanation.trust_indicators||[]).length > 0 && (
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
          <h3 className="font-bold text-gray-900 text-base mb-1">Evidence Supporting This Roadmap</h3>
          <p className="text-sm text-gray-400 mb-5">Data-grounded justifications</p>
          <div className="space-y-3">
            {explanation.trust_indicators.map((t,i) => (
              <div key={i} className="flex items-start gap-3 bg-emerald-50 border border-emerald-100
                                      rounded-xl px-5 py-4">
                <CheckCircle2 size={16} className="text-emerald-500 flex-shrink-0 mt-0.5" />
                <p className="text-sm text-emerald-800 leading-relaxed">{t}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Data sources */}
      <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
        <h3 className="font-bold text-gray-900 text-base mb-5">Data Sources Used</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {DATA_SOURCES.map(s => (
            <div key={s.title} className="bg-gray-50 border border-gray-200 rounded-xl p-5">
              <div className={`w-10 h-10 rounded-xl border flex items-center justify-center mb-4 ${s.color}`}>
                <s.Icon size={18} />
              </div>
              <p className="font-bold text-gray-900 text-sm">{s.title}</p>
              <p className="text-xs text-gray-400 mt-1.5">{s.sub}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}