
import { Navigate, useLocation } from "react-router-dom";

import { useAuth } from "../hooks/useAuth";

interface ProtectedRouteProps {
  children: React.ReactNode;
  allowPasswordChange?: boolean;
}

export default function ProtectedRoute({
  children,
  allowPasswordChange = false,
}: ProtectedRouteProps) {
  const {
    user,
    isLoading,
    isError,
    refetchUser,
  } = useAuth();

  const location = useLocation();

  // Wait until the backend session check finishes.
  if (isLoading) {
    return (
      <div className="auth-loading">
        <p>Checking your session...</p>
      </div>
    );
  }

  // Do not mistake a network/server failure for a logged-out user.
  if (isError) {
    return (
      <div className="auth-loading">
        <p>Unable to verify your session.</p>

        <button onClick={() => void refetchUser()}>
          Try again
        </button>
      </div>
    );
  }

  // Employees without a valid session must log in.
  if (!user) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location }}
      />
    );
  }

  // Newly created employees must change their temporary password.
  if (user.must_change_password && !allowPasswordChange) {
    return <Navigate to="/change-password" replace />;
  }

  // Employees who have already changed their password
  // should not revisit the mandatory password-change page.
  if (!user.must_change_password && allowPasswordChange) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}
