import { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { validateResetToken, resetPassword } from "../api/client";
import { Lock, Eye, EyeOff, CheckCircle, AlertCircle } from "lucide-react";
import Logo from "../components/Logo";

// ── Shell is defined OUTSIDE ResetPassword so its identity is stable across
// re-renders. Defining a component inside another component gives React a new
// function reference every render, causing it to unmount/remount the subtree
// and steal focus from any focused input on each keystroke.
function Shell({ children }) {
  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 p-6">
      <div className="w-full max-w-sm">
        <div className="flex items-center gap-3 mb-8">
          <div className="w-10 h-10 flex items-center justify-center">
            <Logo size={40} />
          </div>
          <div>
            <div className="font-extrabold text-gray-900">CareerPath AI</div>
            <div className="text-xs text-gray-400">Multi-Agent System</div>
          </div>
        </div>
        {children}
      </div>
    </div>
  );
}

export default function ResetPassword() {
  const [params]     = useSearchParams();
  const navigate     = useNavigate();
  const token        = params.get("token") || "";

  // token validation state
  const [checking,   setChecking]   = useState(true);
  const [tokenOk,    setTokenOk]    = useState(false);
  const [tokenEmail, setTokenEmail] = useState("");

  // form state
  const [newPw,      setNewPw]      = useState("");
  const [confirmPw,  setConfirmPw]  = useState("");
  const [showNew,    setShowNew]    = useState(false);
  const [showConf,   setShowConf]   = useState(false);
  const [loading,    setLoading]    = useState(false);
  const [success,    setSuccess]    = useState(false);
  const [error,      setError]      = useState("");

  // Validate the token on page load — shows an error immediately rather than
  // only after the user fills in and submits the form.
  useEffect(() => {
    if (!token) { setChecking(false); return; }
    validateResetToken(token)
      .then(res => {
        setTokenOk(true);
        setTokenEmail(res.data?.email || "");
      })
      .catch(err => {
        const detail = err.response?.data?.detail;
        setError(typeof detail === "string" ? detail
          : "This reset link is invalid or has expired.");
      })
      .finally(() => setChecking(false));
  }, [token]);

  const pwMatch = newPw && confirmPw && newPw === confirmPw;

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    if (newPw.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (!pwMatch) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      await resetPassword(token, newPw);
      setSuccess(true);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Reset failed. Please try again.");
    }
    setLoading(false);
  }

  // ── Loading ───────────────────────────────────────────────────────────────
  if (checking) {
    return (
      <Shell>
        <p className="text-sm text-gray-400 text-center">Verifying reset link…</p>
      </Shell>
    );
  }

  // ── Success ───────────────────────────────────────────────────────────────
  if (success) {
    return (
      <Shell>
        <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-8 text-center">
          <CheckCircle className="mx-auto mb-4 text-emerald-500" size={40} />
          <h2 className="text-lg font-extrabold text-gray-900 mb-2">Password reset!</h2>
          <p className="text-sm text-gray-500 mb-6">
            Your password has been changed. You can now sign in with your new password.
          </p>
          <button
            onClick={() => navigate("/login")}
            className="w-full bg-blue-600 hover:bg-blue-700 text-white rounded-xl
                       py-3 text-sm font-bold transition-colors">
            Go to Sign In
          </button>
        </div>
      </Shell>
    );
  }

  // ── Invalid / expired token ───────────────────────────────────────────────
  if (!tokenOk) {
    return (
      <Shell>
        <div className="bg-red-50 border border-red-200 rounded-2xl p-8 text-center">
          <AlertCircle className="mx-auto mb-4 text-red-400" size={40} />
          <h2 className="text-lg font-extrabold text-gray-900 mb-2">
            Link expired or invalid
          </h2>
          <p className="text-sm text-gray-500 mb-6">
            {error || "This reset link is no longer valid. Reset links expire after 1 hour."}
          </p>
          <button
            onClick={() => navigate("/login")}
            className="w-full bg-blue-600 hover:bg-blue-700 text-white rounded-xl
                       py-3 text-sm font-bold transition-colors">
            Request a new link
          </button>
        </div>
      </Shell>
    );
  }

  // ── Reset form ────────────────────────────────────────────────────────────
  return (
    <Shell>
      <h2 className="text-2xl font-extrabold text-gray-900 mb-1">
        Choose a new password
      </h2>
      {tokenEmail && (
        <p className="text-sm text-gray-400 mb-6">
          for <span className="font-semibold text-gray-600">{tokenEmail}</span>
        </p>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">

        {/* New password */}
        <div>
          <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
            New password
          </label>
          <div className="relative">
            <Lock size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type={showNew ? "text" : "password"}
              placeholder="At least 8 characters"
              value={newPw}
              onChange={e => setNewPw(e.target.value)}
              required
              className="w-full border border-gray-200 bg-white rounded-xl
                         pl-10 pr-12 py-3 text-sm focus:outline-none
                         focus:ring-2 focus:ring-blue-500 transition-all"
            />
            <button
              type="button"
              tabIndex={-1}
              onClick={() => setShowNew(v => !v)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400
                         hover:text-gray-600 transition-colors p-1">
              {showNew ? <EyeOff size={15} /> : <Eye size={15} />}
            </button>
          </div>
        </div>

        {/* Confirm password */}
        <div>
          <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
            Confirm new password
          </label>
          <div className="relative">
            <Lock size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type={showConf ? "text" : "password"}
              placeholder="Repeat your new password"
              value={confirmPw}
              onChange={e => setConfirmPw(e.target.value)}
              required
              className={`w-full border bg-white rounded-xl pl-10 pr-12 py-3 text-sm
                          focus:outline-none focus:ring-2 transition-all
                          ${confirmPw
                            ? pwMatch
                              ? "border-emerald-400 focus:ring-emerald-400"
                              : "border-red-300  focus:ring-red-400"
                            : "border-gray-200  focus:ring-blue-500"}`}
            />
            <button
              type="button"
              tabIndex={-1}
              onClick={() => setShowConf(v => !v)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400
                         hover:text-gray-600 transition-colors p-1">
              {showConf ? <EyeOff size={15} /> : <Eye size={15} />}
            </button>
          </div>
          {/* Match indicator — only shown once both fields have content */}
          {newPw && confirmPw && (
            <p className={`text-xs mt-1.5 font-medium
                          ${pwMatch ? "text-emerald-600" : "text-red-500"}`}>
              {pwMatch ? "✓ Passwords match" : "✗ Passwords do not match"}
            </p>
          )}
        </div>

        {/* Error banner */}
        {error && (
          <div className="flex items-center gap-2.5 bg-red-50 border border-red-200
                          text-red-600 text-sm rounded-xl px-4 py-3">
            <AlertCircle size={15} className="flex-shrink-0" />
            {error}
          </div>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full bg-blue-600 hover:bg-blue-700 active:scale-95 text-white
                     rounded-xl py-3.5 text-sm font-bold mt-2 transition-all
                     disabled:opacity-50 shadow-sm shadow-blue-200">
          {loading ? "Resetting…" : "Reset password"}
        </button>
      </form>

      <button
        onClick={() => navigate("/login")}
        className="w-full text-center text-xs text-gray-400 hover:text-gray-600
                   transition-colors mt-5">
        Back to Sign In
      </button>
    </Shell>
  );
}