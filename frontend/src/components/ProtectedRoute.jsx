import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

// Sends signed-out visitors to /login, then back here after they sign in.
// When Supabase is not configured the page stays open, matching the backend.
function ProtectedRoute({ children }) {
  const { authConfigured, loading, user } = useAuth();
  const location = useLocation();

  if (!authConfigured) {
    return children;
  }

  if (loading) {
    return <p className="auth-checking">Checking your session...</p>;
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return children;
}

export default ProtectedRoute;
