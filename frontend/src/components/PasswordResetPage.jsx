import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { LockKeyhole, Mail, MessageCircle, ShieldCheck } from "lucide-react";
import {
  confirmPasswordReset,
  requestPasswordReset,
} from "../api/auth";

const PASSWORD_RULES = [
  ["At least 8 characters", (value) => value.length >= 8],
  ["One uppercase letter", (value) => /[A-Z]/.test(value)],
  ["One lowercase letter", (value) => /[a-z]/.test(value)],
  ["One number", (value) => /[0-9]/.test(value)],
  ["One special character", (value) => /[^A-Za-z0-9]/.test(value)],
];

function PasswordResetPage({ mode }) {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const isConfirm = mode === "confirm";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const passwordChecks = useMemo(
    () => PASSWORD_RULES.map(([, test]) => test(password)),
    [password],
  );
  const passwordValid = passwordChecks.every(Boolean);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setMessage("");

    if (isConfirm && !passwordValid) {
      setError("Please meet every password requirement.");
      return;
    }
    if (isConfirm && password !== confirmation) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    try {
      if (isConfirm) {
        const result = await confirmPasswordReset(token, password);
        setMessage(result.message);
      } else {
        const result = await requestPasswordReset(email);
        setMessage(result.message);
      }
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-layout">
        <aside className="auth-intro">
          <div className="auth-brand">
            <span className="auth-brand-icon">
              <MessageCircle size={23} />
            </span>
            <div>
              <h1>LAN Messenger</h1>
              <span>PRIVATE MESSAGING</span>
            </div>
          </div>
          <div className="auth-intro-copy">
            <span className="auth-eyebrow">
              <ShieldCheck size={14} />
              Account security
            </span>
            <h2>{isConfirm ? "Choose a new password." : "Get back into your account."}</h2>
            <p>
              {isConfirm
                ? "Your reset link can only be used once and expires shortly."
                : "We will send a one-time password reset link to your email."}
            </p>
          </div>
          <div className="auth-intro-footer">Simple. Private. Connected.</div>
        </aside>

        <section className="auth-form-panel">
          <div className="auth-form-heading">
            <span className="auth-eyebrow">
              {isConfirm ? "RESET PASSWORD" : "ACCOUNT RECOVERY"}
            </span>
            <h2>{isConfirm ? "Set a new password" : "Forgot your password?"}</h2>
            <p>
              {isConfirm
                ? "Enter a strong password to secure your account."
                : "Enter your account email and we will send recovery instructions."}
            </p>
          </div>

          {error && <div className="auth-error" role="alert">{error}</div>}
          {message && <div className="auth-success" role="status">{message}</div>}

          {!(isConfirm && !token) && !message && (
            <form className="auth-form" onSubmit={handleSubmit}>
              {isConfirm ? (
                <>
                  <label>
                    New password
                    <span className="auth-input-wrap">
                      <LockKeyhole size={17} />
                      <input
                        type="password"
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        autoComplete="new-password"
                        minLength={8}
                        maxLength={128}
                        required
                      />
                    </span>
                  </label>
                  <ul className="password-requirements">
                    {PASSWORD_RULES.map(([label], index) => (
                      <li
                        key={label}
                        className={passwordChecks[index] ? "met" : ""}
                      >
                        {label}
                      </li>
                    ))}
                  </ul>
                  <label>
                    Confirm new password
                    <span className="auth-input-wrap">
                      <LockKeyhole size={17} />
                      <input
                        type="password"
                        value={confirmation}
                        onChange={(event) => setConfirmation(event.target.value)}
                        autoComplete="new-password"
                        minLength={8}
                        maxLength={128}
                        required
                      />
                    </span>
                  </label>
                </>
              ) : (
                <label>
                  Email address
                  <span className="auth-input-wrap">
                    <Mail size={17} />
                    <input
                      type="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      autoComplete="email"
                      required
                    />
                  </span>
                </label>
              )}
              <button
                className="auth-submit"
                type="submit"
                disabled={
                  submitting ||
                  (isConfirm && (!passwordValid || password !== confirmation))
                }
              >
                {submitting
                  ? "Please wait..."
                  : isConfirm
                    ? "Reset password"
                    : "Send reset link"}
              </button>
            </form>
          )}

          {isConfirm && !token && (
            <div className="auth-error" role="alert">
              This password reset link is invalid or incomplete.
            </div>
          )}

          <p className="auth-switch">
            <Link to="/login">Return to sign in</Link>
          </p>
        </section>
      </section>
    </main>
  );
}

export default PasswordResetPage;
