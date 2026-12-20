import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import "./Auth.css";

const MIN_PASSWORD_LENGTH = 8;

// Shared form for the Login and Signup pages.
function AuthForm({ mode }) {
  const isSignup = mode === "signup";
  const { authConfigured, user, signIn, signUp } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from || "/documents";

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  if (user) {
    return <Navigate to={redirectTo} replace />;
  }

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setNotice("");

    if (isSignup && password.length < MIN_PASSWORD_LENGTH) {
      setError(`Password must be at least ${MIN_PASSWORD_LENGTH} characters.`);
      return;
    }

    setSubmitting(true);
    try {
      const { data, error: authError } = isSignup
        ? await signUp(email.trim(), password, fullName.trim())
        : await signIn(email.trim(), password);

      if (authError) {
        throw authError;
      }

      if (isSignup && !data.session) {
        // Email confirmation is on: the account exists but must be verified first.
        setNotice("Account created. Check your email for a confirmation link, then sign in.");
        setPassword("");
        return;
      }

      navigate(redirectTo, { replace: true });
    } catch (authError) {
      setError(authError.message || "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <section className="auth-card">
        <p className="auth-card__label">{isSignup ? "Create account" : "Welcome back"}</p>
        <h1>{isSignup ? "Sign up" : "Sign in"}</h1>
        <p className="auth-card__intro">
          {isSignup
            ? "Create an account to upload documents and run assessments."
            : "Sign in to upload documents, ask questions and run assessments."}
        </p>

        {!authConfigured && (
          <p className="auth-card__error" role="alert">
            Accounts are not set up yet: VITE_SUPABASE_URL and VITE_SUPABASE_PUBLISHABLE_KEY are missing.
          </p>
        )}

        <form className="auth-form" onSubmit={handleSubmit}>
          {isSignup && (
            <label>
              Full name
              <input
                type="text"
                autoComplete="name"
                value={fullName}
                onChange={(event) => setFullName(event.target.value)}
                required
              />
            </label>
          )}

          <label>
            Email
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </label>

          <label>
            Password
            <input
              type="password"
              autoComplete={isSignup ? "new-password" : "current-password"}
              minLength={isSignup ? MIN_PASSWORD_LENGTH : undefined}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>

          {error && (
            <p className="auth-card__error" role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p className="auth-card__notice" role="status">
              {notice}
            </p>
          )}

          <button type="submit" className="auth-form__submit" disabled={submitting || !authConfigured}>
            {submitting ? "Please wait..." : isSignup ? "Create account" : "Sign in"}
          </button>
        </form>

        <p className="auth-card__switch">
          {isSignup ? "Already have an account? " : "New here? "}
          <Link to={isSignup ? "/login" : "/signup"} state={location.state}>
            {isSignup ? "Sign in" : "Create an account"}
          </Link>
        </p>
      </section>
    </main>
  );
}

export default AuthForm;
