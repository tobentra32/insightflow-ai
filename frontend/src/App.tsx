
import {
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import ProtectedRoute from "./components/ProtectedRoute";

import LoginPage from "./pages/LoginPage";
import ChangePasswordPage from "./pages/ChangePasswordPage";
import DashboardPage from "./pages/DashboardPage";
import DatasetLibraryPage from "./pages/DatasetLibraryPage";
import DatasetUploadPage from "./pages/DatasetUploadPage";
import DatasetViewerPage from "./pages/DatasetViewerPage";

function HomeRedirect() {
  return (
    <ProtectedRoute>
      <Navigate to="/dashboard" replace />
    </ProtectedRoute>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<HomeRedirect />} />

      <Route path="/login" element={<LoginPage />} />

      <Route
        path="/change-password"
        element={
          <ProtectedRoute allowPasswordChange>
            <ChangePasswordPage />
          </ProtectedRoute>
        }
      />

      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <DashboardPage />
          </ProtectedRoute>
        }
      />

      <Route
        path="/datasets"
        element={
          <ProtectedRoute>
            <DatasetLibraryPage />
          </ProtectedRoute>
        }
      />

      <Route
        path="/datasets/upload"
        element={
          <ProtectedRoute>
            <DatasetUploadPage />
          </ProtectedRoute>
        }
      />

      <Route
        path="/datasets/:datasetId"
        element={
          <ProtectedRoute>
            <DatasetViewerPage />
          </ProtectedRoute>
        }
      />

      <Route
        path="*"
        element={<Navigate to="/" replace />}
      />
    </Routes>
  );
}
