import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthContext";
import { AdminAssignmentsPage } from "./pages/AdminAssignmentsPage";
import { AdminAuditTrailPage } from "./pages/AdminAuditTrailPage";
import { AdminDashboard } from "./pages/AdminDashboard";
import { ComplainantAuthPage } from "./pages/ComplainantAuthPage";
import { ComplainantComplaintDetailPage } from "./pages/ComplainantComplaintDetailPage";
import { ComplainantDashboard } from "./pages/ComplainantDashboard";
import { ForbiddenPage, UnauthorizedPage } from "./pages/ErrorPages";
import { LandingPage } from "./pages/LandingPage";
import { NewComplaintPage } from "./pages/NewComplaintPage";
import { PoliceCasesPage } from "./pages/PoliceCasesPage";
import { PoliceCaseApciPage } from "./pages/PoliceCaseApciPage";
import { PoliceCaseAssistantPage } from "./pages/PoliceCaseAssistantPage";
import { PoliceCaseIntelligencePage } from "./pages/PoliceCaseIntelligencePage";
import { PoliceCaseReportsPage } from "./pages/PoliceCaseReportsPage";
import { PoliceCaseWorkspacePage } from "./pages/PoliceCaseWorkspacePage";
import { PoliceComplaintReviewPage } from "./pages/PoliceComplaintReviewPage";
import { PoliceDashboard } from "./pages/PoliceDashboard";
import { PoliceEvidenceDetailPage } from "./pages/PoliceEvidenceDetailPage";
import { PoliceEvidenceProcessingPage } from "./pages/PoliceEvidenceProcessingPage";
import { PoliceLoginPage } from "./pages/PoliceLoginPage";
import { PoliceQueuePage } from "./pages/PoliceQueuePage";
import { ProtectedRoute } from "./routes/ProtectedRoute";

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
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

          <Route path="/unauthorized" element={<UnauthorizedPage />} />
          <Route path="/forbidden" element={<ForbiddenPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
