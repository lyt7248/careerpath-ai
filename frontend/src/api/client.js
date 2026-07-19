import axios from "axios";

const API = axios.create({
  baseURL: "http://localhost:8000/api",
});

export const register  = (data) => API.post("/auth/register", data);
export const login     = (data) => API.post("/auth/login", data);
export const loginUser = (data) => API.post("/auth/login", data); // alias
export const updateProfile = (data) => API.put("/auth/update", data);

export const runAnalysis = (data)   => API.post("/analyze/run", data);
export const loadRoadmap = (userId) => API.get(`/analyze/load/${userId}`);

export const getJobs = (profile, topN = 10) =>
  API.post("/jobs/recommend", { profile, top_n: topN });
export const searchJobs = (profile, query, limit = 30) =>
  API.post("/jobs/search", { profile, query, limit });

export const saveProgress = (userId, progress, completedCount = 0, totalCount = 0) =>
  API.post("/progress/save", {
    user_id: userId, progress,
    completed_count: completedCount, total_count: totalCount
  });
export const loadProgress = (userId) =>
  API.get(`/progress/load/${userId}`);
export const getProgressHistory = (userId) =>
  API.get(`/progress/history/${userId}`);
export const getChecklistHistory = (userId) =>
  API.get(`/progress/checklist-history/${userId}`);
export const syncSkillCompletion = (userId, skillName, completed = true) =>
  API.post("/analyze/sync-skill-completion", { user_id: userId, skill_name: skillName, completed });

export const notifyMilestoneComplete = (userId, phaseName, phaseNumber, totalPhases, targetRole) =>
  API.post("/notify/milestone-complete", {
    user_id: userId, phase_name: phaseName, phase_number: phaseNumber,
    total_phases: totalPhases, target_role: targetRole
  });

// Full target-role switch (Jobs.jsx "Set as Target")
export const updateTarget = (userId, targetRole, jobTitle, company, jobRequiredSkills = [], jobPreferredSkills = [], jobSalaryMin = null, jobSalaryMax = null) =>
  API.post("/analyze/update-target", {
    user_id: userId, target_role: targetRole, job_title: jobTitle, company,
    job_required_skills: jobRequiredSkills, job_preferred_skills: jobPreferredSkills,
    job_salary_min: jobSalaryMin, job_salary_max: jobSalaryMax
  });

// Resume parsing (Phase 0)
export const parseResume = (file) => {
  const formData = new FormData();
  formData.append("file", file);
  return API.post("/resume/parse", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
};

// Bookmarked jobs (Phase 3)
export const saveJob        = (userId, job) => API.post("/jobs/save", { user_id: userId, job });
export const getSavedJobs   = (userId)      => API.get(`/jobs/saved/${userId}`);
export const deleteSavedJob = (userId, jobId) => API.delete(`/jobs/saved/${userId}/${jobId}`);

// Structured profile updates, no GPT re-parse
export const updateProfileFields = (payload) => API.post("/analyze/update-profile", payload);

// Custom skill/certification entry classification (Onboarding + Profile
// "Add a skill/certification we missed" boxes) — fast pattern match on the
// backend, LLM fallback only when genuinely ambiguous. See analyze.py's
// /classify-entry for the actual matching logic.
export const classifyEntry = (text, intendedCategory) =>
  API.post("/analyze/classify-entry", { text, intended_category: intendedCategory });

// Roadmap PDF export — direct file download, not JSON
export const roadmapPdfUrl = (userId) =>
  `${API.defaults.baseURL}/export/roadmap-pdf/${userId}`;

// Compare 2 Roles (Phase 4)
export const compareRoles     = (currentSkills, roleA, roleB) =>
  API.post("/compare/roles", { current_skills: currentSkills, role_a: roleA, role_b: roleB });
export const getAvailableRoles = () => API.get("/compare/available-roles");

// Roadmap History (view + restore)
export const getRoadmapHistory      = (userId)               => API.get(`/analyze/history/${userId}`);
export const getRoadmapHistoryEntry = (userId, historyId)    => API.get(`/analyze/history/${userId}/${historyId}`);
export const restoreFromHistory     = (userId, historyId)    => API.post(`/analyze/history/${userId}/${historyId}/restore`);

// Forgot / Reset password
//
// The backend emails a 6-digit TAC rather than a reset link (see auth.py,
// database.py's create_reset_tac/validate_reset_tac/use_reset_tac), so
// both functions below take email+tac together, matching the request
// bodies. validateResetTac is a POST (request body) rather than a GET
// with a query param, since the user types both fields in by hand —
// there's no URL to read a parameter from.
export const forgotPassword = (email) =>
  API.post("/auth/forgot-password", { email });
export const resetPassword = (email, tac, new_password) =>
  API.post("/auth/reset-password", { email, tac, new_password });
export const validateResetTac = (email, tac) =>
  API.post("/auth/reset-password/validate", { email, tac });