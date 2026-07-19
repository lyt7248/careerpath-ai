import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login as loginApi, register, loadRoadmap, forgotPassword } from "../api/client";
import {
  User, Mail, Lock, AlertCircle, CheckCircle, Eye, EyeOff,
  UserCheck, Target, BarChart2, Map, Search, Briefcase, Bot, ArrowLeft
} from "lucide-react";
import Logo from "../components/Logo";

const AGENTS = [
  { Icon:UserCheck,  label:"Profile Agent"       },
  { Icon:Target,     label:"Skill Gap Agent"      },
  { Icon:BarChart2,  label:"Market Intelligence"  },
  { Icon:Map,        label:"Roadmap Agent"        },
  { Icon:Search,     label:"Explainability"       },
  { Icon:Briefcase,  label:"Job Recommender"      },
];

// mode: "login" | "register" | "forgot"
export default function Login() {
  const navigate  = useNavigate();
  const [mode,    setMode]    = useState("login");
  const [form,    setForm]    = useState({ name:"", email:"", password:"" });
  const [showPassword, setShowPassword] = useState(false);
  const [error,   setError]   = useState("");
  const [loading, setLoading] = useState(false);

  // Forgot-password state
  const [fpEmail,   setFpEmail]   = useState("");
  const [fpSent,    setFpSent]    = useState(false);
  const [fpLoading, setFpLoading] = useState(false);
  const [fpError,   setFpError]   = useState("");

  // ── Login / Register handler ────────────────────────────────────────────
  async function handleSubmit(e) {
    e.preventDefault();
    // Mirrors the backend's 8-character minimum (auth.py) for an
    // immediate hint instead of a round-trip.
    if (mode === "register" && form.password.length < 8) {
      setError("Password must be at least 8 characters."); return;
    }
    setLoading(true); setError("");
    try {
      const res = mode === "login"
        ? await loginApi({ email: form.email, password: form.password })
        : await register({ name: form.name, email: form.email, password: form.password, role: "user" });

      const user = res.data;
      localStorage.setItem("user", JSON.stringify(user));

      if (user.role === "admin") { navigate("/admin"); return; }

      try {
        const roadmapRes = await loadRoadmap(user.user_id);
        if (roadmapRes?.data && roadmapRes.data.profile) {
          localStorage.setItem("roadmap_result", JSON.stringify(roadmapRes.data));
          navigate("/"); return;
        }
      } catch (_) {}
      navigate("/onboarding");
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Something went wrong.");
    }
    setLoading(false);
  }

  // ── Forgot-password handler ─────────────────────────────────────────────
  async function handleForgotSubmit(e) {
    e.preventDefault();
    setFpLoading(true); setFpError("");
    try {
      await forgotPassword(fpEmail);
      setFpSent(true);        // always show success (API never reveals if email exists)
    } catch (err) {
      const detail = err.response?.data?.detail;
      setFpError(typeof detail === "string" ? detail : "Something went wrong. Please try again.");
    }
    setFpLoading(false);
  }

  function switchMode(next) {
    setMode(next);
    setError(""); setFpError(""); setFpSent(false);
    setForm({ name:"", email:"", password:"" });
    setShowPassword(false);
    setFpEmail("");
  }

  // ── Left panel (shared) ─────────────────────────────────────────────────
  const LeftPanel = () => (
    <div className="hidden lg:flex w-1/2 bg-gradient-to-br from-blue-700 to-indigo-800
                    flex-col justify-center items-center p-16 relative overflow-hidden">
      <div className="absolute top-0 right-0 w-72 h-72 bg-white/5 rounded-full -translate-y-1/2 translate-x-1/2" />
      <div className="absolute bottom-0 left-0 w-56 h-56 bg-white/5 rounded-full translate-y-1/2 -translate-x-1/2" />
      <div className="relative text-white text-center max-w-sm">
        <div className="w-16 h-16 bg-white/80 border border-white/90 rounded-2xl
                        flex items-center justify-center mx-auto mb-6">
          <Logo size={36} />
        </div>
        <h1 className="text-3xl font-extrabold mb-3 tracking-tight">CareerPath AI</h1>
        <p className="text-blue-200 text-sm leading-relaxed mb-8">
          A 6-agent AI system that analyses your ICT skills, identifies gaps against
          real Malaysian job market data, and generates a personalised learning roadmap.
        </p>
        <div className="grid grid-cols-2 gap-2">
          {AGENTS.map(({ Icon, label }) => (
            <div key={label} className="bg-white/10 backdrop-blur-sm rounded-xl px-3 py-3
                                        flex items-center gap-2.5 text-left">
              <Icon size={15} className="text-blue-200 flex-shrink-0" />
              <span className="text-xs text-blue-100 font-semibold">{label}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );

  // ── Mobile brand header (shared) ────────────────────────────────────────
  const MobileBrand = () => (
    <div className="flex items-center gap-3 mb-10 lg:hidden">
      <div className="w-10 h-10 flex items-center justify-center">
        <Logo size={40} />
      </div>
      <div>
        <div className="font-extrabold text-gray-900">CareerPath AI</div>
        <div className="text-xs text-gray-400">Multi-Agent System</div>
      </div>
    </div>
  );

  // ── Forgot-password panel ───────────────────────────────────────────────
  if (mode === "forgot") {
    return (
      <div className="min-h-screen flex">
        <LeftPanel />
        <div className="flex-1 flex items-center justify-center bg-gray-50 p-8">
          <div className="w-full max-w-sm">
            <MobileBrand />

            {/* Back link */}
            <button onClick={() => switchMode("login")}
              className="flex items-center gap-1.5 text-xs font-semibold text-gray-400
                         hover:text-gray-700 transition-colors mb-8">
              <ArrowLeft size={13} />
              Back to Sign In
            </button>

            <h2 className="text-2xl font-extrabold text-gray-900 mb-1">
              Forgot password?
            </h2>
            <p className="text-sm text-gray-400 mb-8">
              Enter your registered email and we will send a 6-digit code valid for 1 hour.
            </p>

            {fpSent ? (
              /* Success state */
              <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-6 text-center">
                <CheckCircle className="mx-auto mb-3 text-emerald-500" size={36} />
                <p className="text-sm font-semibold text-emerald-800 mb-1">Check your inbox</p>
                <p className="text-xs text-emerald-700 leading-relaxed">
                  If <strong>{fpEmail}</strong> is registered, you will receive a 6-digit
                  code shortly. Check your spam folder if it does not arrive within a minute.
                </p>
                {/* A TAC has no link to click, so this button is how the
                    user reaches the page to type the code in. */}
                <button onClick={() => navigate("/reset-password")}
                  className="mt-5 w-full bg-blue-600 hover:bg-blue-700 text-white rounded-xl
                             py-3 text-sm font-bold transition-colors">
                  Enter my code
                </button>
                <button onClick={() => switchMode("login")}
                  className="mt-2.5 w-full text-xs font-semibold text-gray-400
                             hover:text-gray-600 transition-colors py-2">
                  Back to Sign In
                </button>
              </div>
            ) : (
              /* Request form */
              <form onSubmit={handleForgotSubmit} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
                    <input
                      type="email"
                      placeholder="you@example.com"
                      value={fpEmail}
                      onChange={e => setFpEmail(e.target.value)}
                      required
                      className="w-full border border-gray-200 bg-white rounded-xl
                                 pl-10 pr-4 py-3 text-sm focus:outline-none
                                 focus:ring-2 focus:ring-blue-500 transition-all"
                    />
                  </div>
                </div>

                {fpError && (
                  <div className="flex items-center gap-2.5 bg-red-50 border border-red-200
                                  text-red-600 text-sm rounded-xl px-4 py-3">
                    <AlertCircle size={15} className="flex-shrink-0" />
                    {fpError}
                  </div>
                )}

                <button type="submit" disabled={fpLoading}
                  className="w-full bg-blue-600 hover:bg-blue-700 active:scale-95
                             text-white rounded-xl py-3.5 text-sm font-bold
                             transition-all disabled:opacity-50 shadow-sm shadow-blue-200 mt-2">
                  {fpLoading ? "Sending…" : "Send reset code"}
                </button>
              </form>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ── Login / Register panel ──────────────────────────────────────────────
  return (
    <div className="min-h-screen flex">
      <LeftPanel />

      <div className="flex-1 flex items-center justify-center bg-gray-50 p-8">
        <div className="w-full max-w-sm">
          <MobileBrand />

          <h2 className="text-2xl font-extrabold text-gray-900 mb-1">
            {mode === "login" ? "Sign in" : "Create account"}
          </h2>
          <p className="text-sm text-gray-400 mb-8">
            {mode === "login"
              ? "Your roadmap will be restored automatically"
              : "Set up your personalised ICT career plan"}
          </p>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
                  Full Name
                </label>
                <div className="relative">
                  <User size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input type="text" placeholder="e.g. Lee Yi Ting" value={form.name}
                    onChange={e => setForm({...form, name: e.target.value})} required
                    className="w-full border border-gray-200 bg-white rounded-xl
                               pl-10 pr-4 py-3 text-sm focus:outline-none
                               focus:ring-2 focus:ring-blue-500 transition-all" />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
                Email Address
              </label>
              <div className="relative">
                <Mail size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
                <input type="email" placeholder="you@example.com" value={form.email}
                  onChange={e => setForm({...form, email: e.target.value})} required
                  className="w-full border border-gray-200 bg-white rounded-xl
                             pl-10 pr-4 py-3 text-sm focus:outline-none
                             focus:ring-2 focus:ring-blue-500 transition-all" />
              </div>
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider">
                  Password
                </label>
                {/* Forgot password link — only shown in login mode */}
                {mode === "login" && (
                  <button type="button"
                    onClick={() => switchMode("forgot")}
                    className="text-xs font-semibold text-blue-600 hover:text-blue-700
                               transition-colors">
                    Forgot password?
                  </button>
                )}
              </div>
              <div className="relative">
                <Lock size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
                <input type={showPassword ? "text" : "password"}
                  placeholder={mode === "register" ? "At least 8 characters" : "••••••••"}
                  value={form.password}
                  onChange={e => setForm({...form, password: e.target.value})} required
                  className="w-full border border-gray-200 bg-white rounded-xl
                             pl-10 pr-12 py-3 text-sm focus:outline-none
                             focus:ring-2 focus:ring-blue-500 transition-all" />
                <button
                  type="button"
                  tabIndex={-1}
                  onClick={() => setShowPassword(v => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400
                             hover:text-gray-600 transition-colors p-1">
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
              {/* Live length feedback, same pattern as Profile.jsx's
                  Change Password section. */}
              {mode === "register" && form.password && (
                <p className={`text-xs mt-1.5 font-medium
                              ${form.password.length >= 8 ? "text-emerald-600" : "text-amber-500"}`}>
                  {form.password.length >= 8
                    ? "✓ Meets minimum length (8+)"
                    : `${8 - form.password.length} more character${8 - form.password.length !== 1 ? "s" : ""} needed`}
                </p>
              )}
            </div>

            {error && (
              <div className="flex items-center gap-2.5 bg-red-50 border border-red-200
                              text-red-600 text-sm rounded-xl px-4 py-3">
                <AlertCircle size={15} className="flex-shrink-0" />
                {error}
              </div>
            )}

            <button type="submit" disabled={loading}
              className="w-full bg-blue-600 hover:bg-blue-700 active:scale-95
                         text-white rounded-xl py-3.5 text-sm font-bold
                         transition-all disabled:opacity-50 shadow-sm shadow-blue-200 mt-2">
              {loading ? "Please wait…"
               : mode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>

          <div className="relative my-6">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-gray-200" />
            </div>
            <div className="relative flex justify-center text-xs text-gray-400">
              <span className="bg-gray-50 px-3">or</span>
            </div>
          </div>

          <button onClick={() => switchMode(mode === "login" ? "register" : "login")}
            className="w-full border border-gray-200 bg-white hover:bg-gray-50
                       text-gray-700 rounded-xl py-3 text-sm font-semibold transition-colors">
            {mode === "login" ? "Create a new account" : "Sign in to existing account"}
          </button>

          <p className="text-center text-xs text-gray-400 mt-5">
            Admin accounts are created by the system administrator.
          </p>
        </div>
      </div>
    </div>
  );
}