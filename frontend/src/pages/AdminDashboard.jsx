import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import axios from "axios";
import {
  Users, Map, Briefcase, Target,
  Database, Bot, LogOut, FileText, BookOpen,
  Shield, CheckCircle2, Trash2, AlertTriangle, RefreshCw
} from "lucide-react";
import Logo from "../components/Logo";

const API = "http://localhost:8000/api";

function StatCard({ Icon, iconColor, value, label, color = "text-gray-900" }) {
  return (
    <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-6">
      <div className={`w-10 h-10 rounded-xl flex items-center justify-center mb-3 ${iconColor}`}>
        <Icon size={18} />
      </div>
      <div className={`text-3xl font-extrabold leading-none ${color}`}>{value}</div>
      <div className="text-xs font-bold text-gray-400 uppercase tracking-wider mt-2">{label}</div>
    </div>
  );
}

export default function AdminDashboard() {
  const navigate = useNavigate();
  const [stats,    setStats]    = useState(null);
  const [users,    setUsers]    = useState([]);
  const [loading,  setLoading]  = useState(true);
  const [deleting, setDeleting] = useState(null);
  const [error,    setError]    = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [refreshMsg, setRefreshMsg] = useState("");
  const user = JSON.parse(localStorage.getItem("user") || "{}");

  // Pulled out into its own function so deleteUser() (see below) can call
  // it too, keeping the stat cards (Users, Roadmaps, DB Size, etc.) fresh
  // after later actions rather than frozen at page-load values.
  function loadStats() {
    return axios.get(`${API}/admin/stats?admin_id=${user.user_id}`)
      .then(res => setStats(res.data));
  }

  useEffect(() => {
    if (user.role !== "admin") { navigate("/"); return; }
    Promise.all([
      loadStats(),
      axios.get(`${API}/admin/users?admin_id=${user.user_id}`)
        .then(res => setUsers(res.data.users || []))
    ]).catch(err => {
      console.error(err);
      setError("Failed to load admin data. Check backend is running.");
    }).finally(() => setLoading(false));
  }, []);

  async function deleteUser(uid, name) {
    if (!confirm(`Delete "${name}"? This cannot be undone.`)) return;
    setDeleting(uid);
    try {
      await axios.delete(`${API}/admin/users/${uid}?admin_id=${user.user_id}`);
      setUsers(prev => prev.filter(u => u.user_id !== uid));
      // Re-fetches fresh stats from the backend (rather than guessing a
      // local decrement) since a deletion can affect derived numbers like
      // orphaned_roadmaps that a simple -1 wouldn't capture correctly.
      loadStats().catch(err => console.error("Failed to refresh stats after delete:", err));
    } catch { alert("Failed to delete user."); }
    setDeleting(null);
  }

  async function refreshEmbeddings() {
    setRefreshing(true); setRefreshMsg("");
    try {
      const res = await axios.post(`${API}/admin/refresh-embeddings?admin_id=${user.user_id}`);
      const count = res.data.roles_indexed;
      setRefreshMsg(`Refreshed${count != null ? ` : ${count} roles indexed` : ""}.`);
    } catch (e) {
      const detail = e.response?.data?.detail;
      setRefreshMsg(typeof detail === "string" ? detail : "Refresh failed, check backend logs.");
    }
    setRefreshing(false);
    setTimeout(() => setRefreshMsg(""), 6000);
  }

  if (loading) return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center">
      <div className="flex flex-col items-center gap-4">
        <div className="w-10 h-10 border-4 border-blue-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm text-gray-400">Loading admin panel...</p>
      </div>
    </div>
  );

  const STAT_CARDS = [
    { Icon:Users,    iconColor:"bg-blue-50 text-blue-600",    value:stats?.total_users,   label:"Users",    color:"text-blue-600"    },
    { Icon:Map,      iconColor:"bg-indigo-50 text-indigo-600",value:stats?.total_roadmaps,label:"Roadmaps", color:"text-indigo-600"  },
    { Icon:Briefcase,iconColor:"bg-gray-100 text-gray-600",   value:stats?.total_jobs,    label:"ICT Jobs", color:"text-gray-900"    },
    { Icon:Target,   iconColor:"bg-rose-50 text-rose-500",    value:stats?.total_roles,   label:"Roles",    color:"text-gray-900"    },
    { Icon:Database, iconColor:"bg-amber-50 text-amber-600",  value:`${stats?.db_size_kb}KB`, label:"DB Size", color:"text-gray-900" },
    { Icon:Bot,      iconColor:"bg-emerald-50 text-emerald-600",value:stats?.agents?.length||6, label:"Agents", color:"text-emerald-600" },
  ];

  const DATA_SOURCES = [
    { Icon:FileText,  iconColor:"bg-blue-50 text-blue-600",   title:"ONET Role Skills",   file:"role_skills.json",    desc:"ICT skill taxonomy · ONET Jul 2024–Jun 2025" },
    { Icon:Briefcase, iconColor:"bg-indigo-50 text-indigo-600",title:"JobStreet Malaysia", file:"ict_jobs.json",       desc:`${stats?.total_jobs||0} ICT job postings`    },
    { Icon:BookOpen,  iconColor:"bg-violet-50 text-violet-600",title:"Coursera Courses",   file:"courses_master.json", desc:"Learning resource recommendations"            },
  ];

  return (
    <div className="min-h-screen bg-gray-50">

      {/* Top bar */}
      <div className="bg-white border-b border-gray-200 px-8 py-4 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 flex items-center justify-center">
              <Logo size={36} />
            </div>
            <span className="font-extrabold text-gray-900">CareerPath AI</span>
            <div className="flex items-center gap-1.5 bg-amber-50 border border-amber-200
                            text-amber-700 text-xs font-bold px-2.5 py-1 rounded-full">
              <Shield size={11} />
              Admin Panel
            </div>
          </div>
          <div className="flex items-center gap-6">
            <span className="text-sm text-gray-500">
              Signed in as <strong>{user.name}</strong>
            </span>
            <button onClick={() => { localStorage.clear(); navigate("/login"); }}
              className="flex items-center gap-1.5 text-sm font-bold text-rose-500 hover:text-rose-600 transition-colors">
              <LogOut size={14} />
              Sign Out
            </button>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-8 py-10 space-y-8">

        {/* Page header */}
        <div>
          <h1 className="text-3xl font-extrabold text-gray-900">Admin Dashboard</h1>
          <p className="text-gray-400 mt-1 text-sm">System overview · User management · Backend status</p>
        </div>

        {error && (
          <div className="flex items-center gap-3 bg-rose-50 border border-rose-200
                          text-rose-700 rounded-2xl px-6 py-4 text-sm font-medium">
            <AlertTriangle size={16} className="flex-shrink-0" />
            {error}
          </div>
        )}

        {/* Stat cards */}
        {stats && (
          <div className="grid grid-cols-3 lg:grid-cols-6 gap-4">
            {STAT_CARDS.map(c => <StatCard key={c.label} {...c} />)}
          </div>
        )}

        {/* Agent status */}
        {stats?.agents && (
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
            <h2 className="font-bold text-gray-900 text-lg mb-6">Agent Status</h2>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
              {stats.agents.map((agent, i) => (
                <div key={agent} className="flex items-center gap-3 bg-emerald-50
                                            border border-emerald-100 rounded-xl px-4 py-4">
                  <span className="w-2 h-2 bg-emerald-500 rounded-full flex-shrink-0 animate-pulse" />
                  <div className="min-w-0">
                    <p className="text-xs font-bold text-gray-800">Agent {String(i+1).padStart(2,"0")}</p>
                    <p className="text-xs text-gray-500 mt-0.5 truncate">{agent}</p>
                  </div>
                  <span className="ml-auto text-xs font-bold text-emerald-600 flex-shrink-0">Active</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Data sources */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <div className="flex items-center justify-between mb-6">
            <h2 className="font-bold text-gray-900 text-lg">Data Sources</h2>
            <div className="flex items-center gap-3">
              {refreshMsg && (
                <span className="text-xs font-semibold text-gray-500">{refreshMsg}</span>
              )}
              <button onClick={refreshEmbeddings} disabled={refreshing}
                className="flex items-center gap-1.5 text-xs font-bold text-violet-600
                           hover:text-violet-700 disabled:opacity-50 bg-violet-50
                           border border-violet-200 px-3 py-2 rounded-xl transition-colors">
                <RefreshCw size={13} className={refreshing ? "animate-spin" : ""} />
                {refreshing ? "Refreshing..." : "Refresh Embeddings"}
              </button>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {DATA_SOURCES.map(src => (
              <div key={src.title} className="bg-gray-50 border border-gray-200 rounded-xl p-5">
                <div className={`w-10 h-10 rounded-xl flex items-center justify-center mb-4 ${src.iconColor}`}>
                  <src.Icon size={18} />
                </div>
                <p className="font-bold text-gray-900 text-sm">{src.title}</p>
                <p className="text-xs text-gray-400 font-mono mt-1">{src.file}</p>
                <p className="text-xs text-gray-500 mt-2">{src.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* User management */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h2 className="font-bold text-gray-900 text-lg">User Management</h2>
              <p className="text-sm text-gray-400 mt-1">{users.length} registered accounts</p>
            </div>
          </div>

          {users.length === 0 ? (
            <div className="text-center py-12 text-gray-400">
              <Users size={40} className="mx-auto mb-3 opacity-30" />
              <p className="text-sm">No users registered yet.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b-2 border-gray-100">
                    {["User","Email","Role","Target Role","Roadmap","Joined",""].map(h => (
                      <th key={h} className="text-left text-xs font-bold text-gray-400
                                             uppercase tracking-wider py-3 pr-6 last:pr-0">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {users.map(u => (
                    <tr key={u.user_id} className="hover:bg-gray-50 transition">
                      <td className="py-4 pr-6">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 bg-blue-100 rounded-xl flex items-center justify-center
                                          text-blue-700 text-xs font-bold flex-shrink-0">
                            {u.name?.slice(0,2).toUpperCase()}
                          </div>
                          <span className="font-semibold text-gray-900 text-sm">{u.name}</span>
                        </div>
                      </td>
                      <td className="py-4 pr-6 text-sm text-gray-500">{u.email}</td>
                      <td className="py-4 pr-6">
                        <div className={`inline-flex items-center gap-1.5 text-xs font-bold
                                         px-2.5 py-1 rounded-full
                          ${u.role==="admin" ? "bg-amber-100 text-amber-700" : "bg-blue-50 text-blue-600"}`}>
                          {u.role==="admin"
                            ? <><Shield size={10} /> Admin</>
                            : <><Users size={10} /> User</>}
                        </div>
                      </td>
                      <td className="py-4 pr-6 text-sm text-gray-600">{u.target_role||"—"}</td>
                      <td className="py-4 pr-6">
                        <div className={`inline-flex items-center gap-1.5 text-xs font-semibold
                                         px-2.5 py-1 rounded-full
                          ${u.has_roadmap ? "bg-emerald-50 text-emerald-600" : "bg-gray-100 text-gray-400"}`}>
                          {u.has_roadmap ? <><CheckCircle2 size={11} /> Generated</> : "Not yet"}
                        </div>
                      </td>
                      <td className="py-4 pr-6 text-sm text-gray-400">{u.created_at?.slice(0,10)||"—"}</td>
                      <td className="py-4">
                        {u.role !== "admin" && (
                          <button onClick={() => deleteUser(u.user_id, u.name)}
                            disabled={deleting===u.user_id}
                            className="flex items-center gap-1 text-xs font-bold px-3 py-1.5
                                       rounded-xl bg-rose-50 border border-rose-200 text-rose-600
                                       hover:bg-rose-100 disabled:opacity-40 transition-colors">
                            <Trash2 size={13} />
                            {deleting===u.user_id ? "..." : "Delete"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Backend config */}
        <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-7">
          <h2 className="font-bold text-gray-900 text-lg mb-6">Backend Configuration</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-x-12 gap-y-1">
            {[
              { label:"Framework",  value:"FastAPI + Uvicorn"           },
              { label:"LLM",        value:"GPT-4o-mini (OpenAI API)"    },
              { label:"Embeddings", value:"all-MiniLM-L6-v2"           },
              { label:"Vector DB",  value:"ChromaDB (local)"            },
              { label:"Database",   value:"SQLite"                      },
              { label:"Frontend",   value:"React + Vite + Tailwind CSS" },
            ].map(item => (
              <div key={item.label} className="flex items-center justify-between py-3
                                               border-b border-gray-100">
                <span className="text-sm text-gray-500 font-medium">{item.label}</span>
                <span className="text-sm font-bold text-gray-900">{item.value}</span>
              </div>
            ))}
          </div>
        </div>

        <p className="text-xs text-center text-gray-400 pb-4">
          CareerPath AI 
        </p>
      </div>
    </div>
  );
}