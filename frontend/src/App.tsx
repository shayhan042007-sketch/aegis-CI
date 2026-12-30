import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { ProtectedRoute } from "./routes/ProtectedRoute";

const LandingPage = lazy(() => import("./pages/LandingPage").then((module) => ({ default: module.LandingPage })));
const ComplainantAuthPage = lazy(() => import("./pages/ComplainantAuthPage").then((module) => ({ default: module.ComplainantAuthPage })));
const ComplainantComplaintDetailPage = lazy(() => import("./pages/ComplainantComplaintDetailPage").then((module) => ({ default: module.ComplainantComplaintDetailPage })));
const ComplainantDashboard = lazy(() => import("./pages/ComplainantDashboard").then((module) => ({ default: module.ComplainantDashboard })));
const ForbiddenPage = lazy(() => import("./pages/ErrorPages").then((module) => ({ default: module.ForbiddenPage })));
const UnauthorizedPage = lazy(() => import("./pages/ErrorPages").then((module) => ({ default: module.UnauthorizedPage })));
const NewComplaintPage = lazy(() => import("./pages/NewComplaintPage").then((module) => ({ default: module.NewComplaintPage })));
const PoliceCasesPage = lazy(() => import("./pages/PoliceCasesPage").then((module) => ({ default: module.PoliceCasesPage })));
const PoliceCaseApciPage = lazy(() => import("./pages/PoliceCaseApciPage").then((module) => ({ default: module.PoliceCaseApciPage })));
const PoliceCaseAssistantPage = lazy(() => import("./pages/PoliceCaseAssistantPage").then((module) => ({ default: module.PoliceCaseAssistantPage })));
const PoliceCaseIntelligencePage = lazy(() => import("./pages/PoliceCaseIntelligencePage").then((module) => ({ default: module.PoliceCaseIntelligencePage })));
const PoliceCaseReportsPage = lazy(() => import("./pages/PoliceCaseReportsPage").then((module) => ({ default: module.PoliceCaseReportsPage })));
const PoliceCaseWorkspacePage = lazy(() => import("./pages/PoliceCaseWorkspacePage").then((module) => ({ default: module.PoliceCaseWorkspacePage })));
const PoliceComplaintReviewPage = lazy(() => import("./pages/PoliceComplaintReviewPage").then((module) => ({ default: module.PoliceComplaintReviewPage })));
const PoliceDashboard = lazy(() => import("./pages/PoliceDashboard").then((module) => ({ default: module.PoliceDashboard })));
const PoliceEvidenceDetailPage = lazy(() => import("./pages/PoliceEvidenceDetailPage").then((module) => ({ default: module.PoliceEvidenceDetailPage })));
const PoliceEvidenceProcessingPage = lazy(() => import("./pages/PoliceEvidenceProcessingPage").then((module) => ({ default: module.PoliceEvidenceProcessingPage })));
const PoliceLoginPage = lazy(() => import("./pages/PoliceLoginPage").then((module) => ({ default: module.PoliceLoginPage })));
const PoliceQueuePage = lazy(() => import("./pages/PoliceQueuePage").then((module) => ({ default: module.PoliceQueuePage })));
const AdminAssignmentsPage = lazy(() => import("./pages/AdminAssignmentsPage").then((module) => ({ default: module.AdminAssignmentsPage })));
const AdminAuditTrailPage = lazy(() => import("./pages/AdminAuditTrailPage").then((module) => ({ default: module.AdminAuditTrailPage })));
const AdminDashboard = lazy(() => import("./pages/AdminDashboard").then((module) => ({ default: module.AdminDashboard })));
const AdminIntelligenceMonitoringPage = lazy(() => import("./pages/AdminIntelligenceMonitoringPage").then((module) => ({ default: module.AdminIntelligenceMonitoringPage })));
const PoliceIntelligenceCentrePage = lazy(() => import("./pages/PoliceIntelligenceCentrePage").then((module) => ({ default: module.PoliceIntelligenceCentrePage })));

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<div className="grid min-h-screen place-items-center bg-forest-50 text-sm font-medium text-ink-500"><div className="flex items-center gap-3"><span className="h-5 w-5 animate-spin rounded-full border-2 border-[#DCE3EC] border-t-forest-500" />Loading secure workspace…</div></div>}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/complainant/login" element={<ComplainantAuthPage mode="login" />} />
          <Route path="/complainant/register" element={<ComplainantAuthPage mode="register" />} />
          <Route path="/police/login" element={<PoliceLoginPage />} />

          <Route
            path="/complainant"
            element={
              <ProtectedRoute allowedRoles={["COMPLAINANT"]}>
                <ComplainantDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/complainant/new"
            element={
              <ProtectedRoute allowedRoles={["COMPLAINANT"]}>
                <NewComplaintPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/complainant/complaints/:id"
            element={
              <ProtectedRoute allowedRoles={["COMPLAINANT"]}>
                <ComplainantComplaintDetailPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/police"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/queue"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceQueuePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/complaints/:id"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceComplaintReviewPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/cases"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceCasesPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/intelligence-centre"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceIntelligenceCentrePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/cases/:id"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceCaseWorkspacePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/cases/:id/intelligence"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceCaseIntelligencePage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/cases/:id/apci"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceCaseApciPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/cases/:id/assistant"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceCaseAssistantPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/cases/:id/reports"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceCaseReportsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/evidence/:id"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceEvidenceDetailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/police/evidence/:id/process"
            element={
              <ProtectedRoute allowedRoles={["IO"]}>
                <PoliceEvidenceProcessingPage />
              </ProtectedRoute>
            }
          />

          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRoles={["ADMIN"]}>
                <AdminDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/assignments"
            element={
              <ProtectedRoute allowedRoles={["ADMIN"]}>
                <AdminAssignmentsPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/audit-trail"
            element={
              <ProtectedRoute allowedRoles={["ADMIN"]}>
                <AdminAuditTrailPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin/intelligence-monitoring"
            element={<ProtectedRoute allowedRoles={["ADMIN"]}><AdminIntelligenceMonitoringPage /></ProtectedRoute>}
          />

          <Route path="/unauthorized" element={<UnauthorizedPage />} />
          <Route path="/forbidden" element={<ForbiddenPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
