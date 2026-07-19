import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { validateResetTac, resetPassword } from "../api/client";
import { Lock, Mail, KeyRound, Eye, EyeOff, CheckCircle, AlertCircle } from "lucide-react";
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

// The user navigates here directly and types both their email and the
// 6-digit code in by hand — no link, no URL token. Structured into two
// explicit steps: (1) verify email+code, revealing (2) the new-password
// form only once that's confirmed valid, so the user never fills in a
// form that's doomed to fail.
export default function ResetPassword() {
  const navigate = useNavigate();

  // Step 1 — verify email + code
  const [step,        setStep]        = useState(1); // 1 = verify code, 2 = new password
  const [email,       setEmail]       = useState("");
  const [tac,         setTac]         = useState("");
  const [verifying,   setVerifying]   = useState(false);
  const [verifyError, setVerifyError] = useState("");

  // Step 2 — new password form
  const [newPw,      setNewPw]      = useState("");
  const [confirmPw,  setConfirmPw]  = useState("");
  const [showNew,    setShowNew]    = useState(false);
  const [showConf,   setShowConf]   = useState(false);
  const [loading,    setLoading]    = useState(false);
  const [success,    setSuccess]    = useState(false);
  const [error,      setError]      = useState("");

  const pwMatch = newPw && confirmPw && newPw === confirmPw;

  async function handleVerify(e) {
    e.preventDefault();
    setVerifyError("");
    if (!email.trim()) {
      setVerifyError("Enter the email address you requested the reset for.");
      return;
    }
    if (tac.trim().length !== 6 || !/^\d{6}$/.test(tac.trim())) {
      setVerifyError("Enter the 6-digit code exactly as it appears in the email.");
      return;
    }
    setVerifying(true);
    try {
      await validateResetTac(email.trim(), tac.trim());
      setStep(2);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setVerifyError(typeof detail === "string" ? detail
        : "This code is invalid or has expired.");
    }
    setVerifying(false);
  }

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
      await resetPassword(email.trim(), tac.trim(), newPw);
      setSuccess(true);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Reset failed. Please try again.");
    }
    setLoading(false);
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

  // ── Step 1: enter email + code ───────────────────────────────────────────
  if (step === 1) {
    return (
      <Shell>
        <h2 className="text-2xl font-extrabold text-gray-900 mb-1">
          Enter your reset code
        </h2>
        <p className="text-sm text-gray-400 mb-6">
          Check your email for the 6-digit code we sent you. It expires in 1 hour.
        </p>

        <form onSubmit={handleVerify} className="space-y-4">
          <div>
            <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
              Email address
            </label>
            <div className="relative">
              <Mail size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={e => setEmail(e.target.value)}
                required
                className="w-full border border-gray-200 bg-white rounded-xl
                           pl-10 pr-4 py-3 text-sm focus:outline-none
                           focus:ring-2 focus:ring-blue-500 transition-all"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-bold text-gray-500 uppercase tracking-wider mb-2">
              6-digit code
            </label>
            <div className="relative">
              <KeyRound size={15} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="000000"
                value={tac}
                onChange={e => setTac(e.target.value.replace(/\D/g, "").slice(0, 6))}
                required
                className="w-full border border-gray-200 bg-white rounded-xl
                           pl-10 pr-4 py-3 text-sm tracking-[0.3em] font-bold
                           focus:outline-none focus:ring-2 focus:ring-blue-500 transition-all"
              />
            </div>
          </div>

          {verifyError && (
            <div className="flex items-center gap-2.5 bg-red-50 border border-red-200
                            text-red-600 text-sm rounded-xl px-4 py-3">
              <AlertCircle size={15} className="flex-shrink-0" />
              {verifyError}
            </div>
          )}

          <button
            type="submit"
            disabled={verifying}
            className="w-full bg-blue-600 hover:bg-blue-700 active:scale-95 text-white
                       rounded-xl py-3.5 text-sm font-bold mt-2 transition-all
                       disabled:opacity-50 shadow-sm shadow-blue-200">
            {verifying ? "Verifying…" : "Verify code"}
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

  // ── Step 2: new password form ─────────────────────────────────────────────
  return (
    <Shell>
      <h2 className="text-2xl font-extrabold text-gray-900 mb-1">
        Choose a new password
      </h2>
      <p className="text-sm text-gray-400 mb-6">
        for <span className="font-semibold text-gray-600">{email}</span>
      </p>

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
          {/* Live length feedback, matching Profile.jsx's Change Password
              section for consistency. */}
          {newPw && (
            <p className={`text-xs mt-1.5 font-medium
                          ${newPw.length >= 8 ? "text-emerald-600" : "text-amber-500"}`}>
              {newPw.length >= 8
                ? "✓ Meets minimum length (8+)"
                : `${8 - newPw.length} more character${8 - newPw.length !== 1 ? "s" : ""} needed`}
            </p>
          )}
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
        onClick={() => setStep(1)}
        className="w-full text-center text-xs text-gray-400 hover:text-gray-600
                   transition-colors mt-5">
        Back to code entry
      </button>
    </Shell>
  );
}