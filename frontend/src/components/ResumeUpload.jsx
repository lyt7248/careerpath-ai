// frontend/src/components/ResumeUpload.jsx
// Reusable drag-and-drop resume upload + parse widget.
// Used in Onboarding Step 1, and intended for reuse on the future
// "Update Goals" page (Phase 2).

import { useState, useRef } from "react";
import { UploadCloud, FileText, CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { parseResume } from "../api/client";

const ACCEPTED = [".pdf", ".docx", ".doc"];
const MAX_MB = 5;

export default function ResumeUpload({ onParsed, onReset, initialParsed, initialFileName }) {
  const [status, setStatus]     = useState(initialParsed ? "done" : "idle"); // idle | dragging | parsing | done | error
  const [fileName, setFileName] = useState(initialFileName || "");
  const [error, setError]       = useState("");
  const [parsed, setParsed]     = useState(initialParsed || null);
  const inputRef = useRef(null);

  function validate(file) {
    const ext = "." + file.name.split(".").pop().toLowerCase();
    if (!ACCEPTED.includes(ext)) return "Only PDF and DOCX files are supported.";
    if (file.size > MAX_MB * 1024 * 1024) return `File is too large : max ${MAX_MB}MB.`;
    return null;
  }

  async function handleFile(file) {
    const validationError = validate(file);
    if (validationError) { setError(validationError); setStatus("error"); return; }

    setFileName(file.name);
    setError("");
    setStatus("parsing");
    try {
      const res = await parseResume(file);
      const profile = res.data.parsed;
      setParsed(profile);
      setStatus("done");
      onParsed?.(profile, file.name);
    } catch (e) {
      const detail = e.response?.data?.detail;
      setError(
        typeof detail === "string"
          ? detail
          : "Couldn't parse this file. Try again or enter your details manually."
      );
      setStatus("error");
    }
  }

  function onDrop(e) {
    e.preventDefault();
    setStatus("idle");
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  }

  function reset() {
    setStatus("idle"); setParsed(null); setFileName(""); setError("");
    onReset?.();
  }

  if (status === "done" && parsed) {
    const extras = parsed.current_skills?.length || 0;
    // NEW — certifications are extracted by the same resume parse call
    // (run_profile_agent already returns them) but were previously never
    // shown here, only skills were. Shown read-only here for transparency;
    // Step 5 is still where the user actually reviews/edits them.
    const certs = parsed.certifications?.length || 0;
    return (
      <div className="border-2 border-emerald-200 bg-emerald-50 rounded-xl p-5">
        <div className="flex items-center gap-2 mb-3">
          <CheckCircle2 size={18} className="text-emerald-600 flex-shrink-0" />
          <p className="text-sm font-bold text-emerald-800">Extracted from {fileName}</p>
        </div>
        <div className="space-y-1.5 text-sm text-emerald-900 mb-4">
          <p>Target role: <strong>{parsed.target_role}</strong></p>
          <p>Detected current role: {parsed.current_role}</p>
          <p>Experience: {parsed.experience_years} year{parsed.experience_years === 1 ? "" : "s"}</p>
          <p>{extras} skill{extras === 1 ? "" : "s"} detected</p>
          {certs > 0 && <p>{certs} certification{certs === 1 ? "" : "s"} detected</p>}
        </div>

        <p className="text-xs text-emerald-700/80 bg-white/60 border border-emerald-200
                      rounded-lg px-3 py-2 mb-4">
          We inferred the target role from your skills and projects, since most resumes
          don't state a goal directly. Change it on the next step if it's not right.
        </p>
        {extras > 0 && (
          <div className="flex flex-wrap gap-2 mb-4">
            {parsed.current_skills.map(s => (
              <span key={s} className="bg-white border border-emerald-200 text-emerald-700
                                       text-xs font-semibold px-3 py-1.5 rounded-full">
                {s}
              </span>
            ))}
          </div>
        )}
        {certs > 0 && (
          <div className="mb-4">
            <p className="text-[11px] font-bold text-emerald-700 uppercase tracking-wider mb-2">
              Certifications
            </p>
            <div className="flex flex-wrap gap-2">
              {parsed.certifications.map(c => (
                <span key={c} className="bg-white border border-emerald-300 text-emerald-800
                                         text-xs font-semibold px-3 py-1.5 rounded-full">
                  {c}
                </span>
              ))}
            </div>
          </div>
        )}
        <button onClick={reset}
          className="text-xs font-bold text-emerald-700 hover:text-emerald-900 underline">
          Upload a different file
        </button>
      </div>
    );
  }

  return (
    <div>
      <div
        onDragOver={e => { e.preventDefault(); setStatus("dragging"); }}
        onDragLeave={() => setStatus(s => (s === "dragging" ? "idle" : s))}
        onDrop={onDrop}
        onClick={() => status !== "parsing" && inputRef.current?.click()}
        className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer
                    transition-colors
                    ${status === "dragging" ? "border-blue-500 bg-blue-50"
                      : status === "parsing" ? "border-blue-300 bg-blue-50/50 cursor-default"
                      : "border-gray-300 hover:border-blue-400 hover:bg-gray-50"}`}>
        <input
          ref={inputRef} type="file" accept={ACCEPTED.join(",")} className="hidden"
          onChange={e => e.target.files?.[0] && handleFile(e.target.files[0])}
        />

        {status === "parsing" ? (
          <>
            <Loader2 size={28} className="text-blue-500 mx-auto mb-3 animate-spin" />
            <p className="text-sm font-bold text-gray-700">Extracting details from {fileName}...</p>
            <p className="text-xs text-gray-400 mt-1">This usually takes a few seconds</p>
          </>
        ) : (
          <>
            <UploadCloud size={28} className="text-gray-400 mx-auto mb-3" />
            <p className="text-sm font-bold text-gray-700">
              Drag & drop your resume, or <span className="text-blue-600">browse files</span>
            </p>
            <p className="text-xs text-gray-400 mt-1">PDF or DOCX, up to {MAX_MB}MB</p>
          </>
        )}
      </div>

      {status === "error" && (
        <div className="flex items-center gap-2 mt-3 text-xs text-rose-600 bg-rose-50
                        border border-rose-200 rounded-xl px-4 py-3 font-medium">
          <XCircle size={14} className="flex-shrink-0" />
          {error}
        </div>
      )}

      <p className="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
        <FileText size={12} className="flex-shrink-0" />
        Your file is only used to extract text, it isn't stored.
      </p>
    </div>
  );
}