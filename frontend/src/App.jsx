import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import Login          from "./pages/Login";
import ResetPassword  from "./pages/ResetPassword";
import Onboarding     from "./pages/Onboarding";
import UpdateGoals    from "./pages/UpdateGoals";
import CompareRoles   from "./pages/CompareRoles";
import Dashboard      from "./pages/Dashboard";
import SkillGap       from "./pages/SkillGap";
import Roadmap        from "./pages/Roadmap";
import Jobs           from "./pages/Jobs";
import Explainability from "./pages/Explainability";
import Tracker        from "./pages/Tracker";
import Profile        from "./pages/Profile";
import RoadmapHistory from "./pages/RoadmapHistory";
import Sidebar        from "./components/Sidebar";
import AdminDashboard from "./pages/AdminDashboard";

function RequireAuth({ children }) {
  const user = JSON.parse(localStorage.getItem("user") || "null");
  if (!user) return <Navigate to="/login" replace />;
  return children;
}
function RequireAdmin({ children }) {
  const user = JSON.parse(localStorage.getItem("user") || "null");
  if (!user) return <Navigate to="/login" replace />;
  // FIX: this used to redirect to "/admin" — the exact same route
  // RequireAdmin itself guards. A non-admin landing here never actually
  // went anywhere: React just re-rendered this same check against the same
  // URL, so the route rendered nothing instead of bouncing to somewhere
  // useful. UserLayout's mirror-image check below already does this
  // correctly (admins get sent to "/admin"); this makes RequireAdmin send
  // non-admins to "/", the same way.
  if (user.role !== "admin") return <Navigate to="/" replace />;
  return children;
}

function UserLayout({ children }) {
  const user = JSON.parse(localStorage.getItem("user") || "null");
  if (!user) return <Navigate to="/login" replace />;
  if (user.role === "admin") return <Navigate to="/admin" replace />;
  return (
    <div style={{ display:"flex", height:"100vh", background:"#f9fafb", overflow:"hidden" }}>
      <Sidebar />
      <main style={{ flex:1, overflowY:"auto", minWidth:0 }}>
        <div style={{ padding:"28px 36px" }}>
          {children}
        </div>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition:true, v7_relativeSplatPath:true }}>
      <Routes>
        <Route path="/login"          element={<Login />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/admin"          element={<RequireAdmin><AdminDashboard /></RequireAdmin>} />
        <Route path="/onboarding"     element={<RequireAuth><Onboarding /></RequireAuth>} />
        <Route path="/update-goals"   element={<RequireAuth><UpdateGoals /></RequireAuth>} />
        <Route path="/"               element={<UserLayout><Dashboard /></UserLayout>} />
        <Route path="/skill-gap"      element={<UserLayout><SkillGap /></UserLayout>} />
        <Route path="/compare"        element={<UserLayout><CompareRoles /></UserLayout>} />
        <Route path="/roadmap"        element={<UserLayout><Roadmap /></UserLayout>} />
        <Route path="/roadmap-history" element={<UserLayout><RoadmapHistory /></UserLayout>} />
        <Route path="/jobs"           element={<UserLayout><Jobs /></UserLayout>} />
        <Route path="/explainability" element={<UserLayout><Explainability /></UserLayout>} />
        <Route path="/tracker"        element={<UserLayout><Tracker /></UserLayout>} />
        <Route path="/profile"        element={<UserLayout><Profile /></UserLayout>} />
        <Route path="*"               element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}