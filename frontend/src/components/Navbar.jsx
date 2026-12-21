import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import useTheme from "../hooks/useTheme";
import "./Navbar.css";

function Navbar() {
  const { authConfigured, user, signOut } = useAuth();
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const nextTheme = theme === "dark" ? "light" : "dark";
  const displayName = user?.user_metadata?.full_name || user?.email;

  const handleSignOut = async () => {
    await signOut();
    navigate("/login");
  };

  return (
    <header className="navbar">
      <div className="navbar__inner">
        <NavLink to="/" className="navbar__brand" end>
          <span className="navbar__brand-mark">R</span>
          <span>RAG Document Assessment</span>
        </NavLink>

        <nav className="navbar__links" aria-label="Main navigation">
          <NavLink to="/" end className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Home
          </NavLink>
          <NavLink to="/documents" className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Documents
          </NavLink>
          <NavLink to="/assessment" className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Assessment
          </NavLink>
          <NavLink to="/evaluation" className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
            Evaluation
          </NavLink>
          {authConfigured && !user && (
            <>
              <NavLink to="/login" className={({ isActive }) => `navbar__link ${isActive ? "active" : ""}`}>
                Sign in
              </NavLink>
              <NavLink to="/signup" className="navbar__link navbar__link--primary">
                Sign up
              </NavLink>
            </>
          )}
          {user && (
            <>
              <span className="navbar__user" title={user.email}>
                {displayName}
              </span>
              <button type="button" className="navbar__link navbar__signout" onClick={handleSignOut}>
                Sign out
              </button>
            </>
          )}
          <button
            type="button"
            className="navbar__theme"
            onClick={toggleTheme}
            aria-label={`Switch to ${nextTheme} mode`}
            title={`Switch to ${nextTheme} mode`}
          >
            <span aria-hidden="true">{theme === "dark" ? "☀️" : "🌙"}</span>
          </button>
        </nav>
      </div>
    </header>
  );
}

export default Navbar;