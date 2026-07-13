import { useState, useEffect } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  TrendingUp,
  GitCompare,
  Map,
  Clock,
  Briefcase,
  Lightbulb,
  CheckSquare,
  UserCircle,
  LogOut,
} from "lucide-react";
import Logo from "../components/Logo";

const LINKS = [
  { path:"/",                Icon:LayoutDashboard, label:"Dashboard"        },
  { path:"/skill-gap",       Icon:TrendingUp,      label:"Skill Gap"        },
  { path:"/compare",         Icon:GitCompare,      label:"Compare Roles"    },
  { path:"/roadmap",         Icon:Map,             label:"Career Roadmap"   },
  { path:"/roadmap-history", Icon:Clock,           label:"Roadmap History"  },
  { path:"/jobs",            Icon:Briefcase,       label:"Job Matches"      },
  { path:"/explainability",  Icon:Lightbulb,       label:"Explainability"   },
  { path:"/tracker",         Icon:CheckSquare,     label:"Roadmap Tracker"  },
  { path:"/profile",         Icon:UserCircle,      label:"My Profile"       },
];

function readUser() {
  return JSON.parse(localStorage.getItem("user") || "{}");
}

export default function Sidebar() {
  const location = useLocation();
  const navigate  = useNavigate();
  // FIX: previously read localStorage once at render time with no way to
  // know it changed later, so editing name/email on Profile.jsx left the
  // Sidebar showing stale values until a full page reload. Now listens for
  // the "user-updated" event Profile.jsx dispatches after a successful
  // save, plus the native "storage" event for cross-tab consistency.
  const [user, setUser] = useState(readUser);
  useEffect(() => {
    const refresh = () => setUser(readUser());
    window.addEventListener("user-updated", refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener("user-updated", refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);
  const initials  = user.name?.split(" ").map(w=>w[0]).join("").slice(0,2).toUpperCase() || "??";

  return (
    <aside className="w-64 bg-white border-r border-gray-100 flex flex-col flex-shrink-0 h-screen">

      {/* Brand */}
      <div className="px-6 pt-6 pb-5 border-b border-gray-100">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 flex items-center justify-center flex-shrink-0">
            <Logo size={36} />
          </div>
          <div>
            <p className="font-extrabold text-gray-900 text-sm leading-tight">CareerPath AI</p>
            <p className="text-xs text-gray-400 mt-0.5">Multi-Agent System</p>
          </div>
        </div>
        <div className="mt-4 inline-flex items-center gap-2 bg-emerald-50
                        border border-emerald-100 rounded-full px-3 py-1.5">
          <span className="w-1.5 h-1.5 bg-emerald-500 rounded-full animate-pulse" />
          <span className="text-xs text-emerald-700 font-semibold">6 agents active</span>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 overflow-y-auto space-y-0.5">
        {LINKS.map(({ path, Icon, label }) => {
          const active = location.pathname === path;
          return (
            <Link key={path} to={path}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-xl
                          text-sm font-semibold transition-all duration-150
                          ${active
                            ? "bg-blue-600 text-white shadow-sm shadow-blue-200"
                            : "text-gray-500 hover:bg-gray-50 hover:text-gray-900"}`}>
              <Icon
                size={17}
                strokeWidth={active ? 2.5 : 2}
                className="flex-shrink-0"
              />
              {label}
              {active && <span className="ml-auto w-1.5 h-1.5 bg-white/60 rounded-full" />}
            </Link>
          );
        })}
      </nav>

      {/* User */}
      <div className="px-3 py-4 border-t border-gray-100">
        <div className="flex items-center gap-3 mb-3 px-1">
          <div className="w-8 h-8 bg-gradient-to-br from-blue-500 to-indigo-600
                          rounded-xl flex items-center justify-center text-white
                          text-xs font-extrabold flex-shrink-0">
            {initials}
          </div>
          <div className="min-w-0">
            <p className="text-sm font-bold text-gray-900 truncate">{user.name}</p>
            <p className="text-xs text-gray-400 truncate">{user.email}</p>
          </div>
        </div>
        <button
          onClick={() => { localStorage.clear(); navigate("/login"); }}
          className="w-full flex items-center justify-center gap-2 text-xs font-bold
                     text-gray-400 hover:text-rose-500 hover:bg-rose-50 bg-gray-50
                     rounded-xl py-2.5 transition-colors border border-gray-100">
          <LogOut size={13} strokeWidth={2} />
          Sign Out
        </button>
      </div>
    </aside>
  );
}