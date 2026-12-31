import { useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  Check,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  MessageCircle,
  ShieldCheck,
  UserRound,
  X,
} from "lucide-react";
import { useAuth } from "../context/auth-context";

const SECURITY_QUESTIONS = [
  ["first_pet", "What was the name of your first pet?"],
  ["first_school", "What was the name of your first school?"],
  ["birth_city", "In what city were you born?"],
  ["favorite_teacher", "What was your favorite teacher's last name?"],
];

const PASSWORD_RULES = [
  {
    label: "At least 8 characters",
    test: (password) => password.length >= 8,
  },
  {
    label: "One uppercase letter (A–Z)",
    test: (password) => /[A-Z]/.test(password),
  },
  {
    label: "One lowercase letter (a–z)",
    test: (password) => /[a-z]/.test(password),
  },
  {
    label: "One number (0–9)",
    test: (password) => /[0-9]/.test(password),
  },
  {
    label: "One special character (e.g. !@#$%)",
    test: (password) => /[^A-Za-z0-9]/.test(password),
  },
];

function AuthPage({ mode }) {
  const isRegister = mode === "register";
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [formData, setFormData] = useState({
    first_name: "",
    last_name: "",
    username: "",
    email: "",
    password: "",
    security_question: "",
    security_answer: "",
  });
  const [error, setError] = useState(location.state?.message || "");
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const passwordChecks = useMemo(
    () => PASSWORD_RULES.map((rule) => rule.test(formData.password)),
    [formData.password]
  );
  const passwordScore = passwordChecks.filter(Boolean).length;
  const strength = passwordScore === 5
    ? "Strong"
    : passwordScore >= 3
      ? "Fair"
      : passwordScore > 0
        ? "Weak"
        : "Enter a strong password";
  const strengthTone = passwordScore === 5
    ? "strong"
    : passwordScore >= 3
      ? "fair"
      : passwordScore > 0
        ? "weak"
        : "empty";

  function handleChange(event) {
    setFormData((previous) => ({
      ...previous,
      [event.target.name]: event.target.value,
    }));
    if (error) setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    if (isRegister && passwordScore !== PASSWORD_RULES.length) {
      setError("Please meet every password requirement before continuing.");
      return;
    }

    setSubmitting(true);
    try {
      if (isRegister) {
        await register(formData);
        navigate("/login", {
          replace: true,
          state: { message: "Account created. You can now sign in." },
        });
        return;
      }

      await login({
        email: formData.email,
        password: formData.password,
      });
      navigate("/", { replace: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className={`auth-page${isRegister ? " auth-page-register" : ""}`}>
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
              A safer way to stay connected
            </span>
            <h2>
              {isRegister
                ? "Your conversations, closer to home."
                : "Welcome back to your circle."}
            </h2>
            <p>
              Create your account and keep conversations flowing across your
              local network.
            </p>
          </div>

          <ul className="auth-benefits">
            <li>
              <ShieldCheck size={18} />
              <span>
                <strong>Protected credentials</strong>
                Passwords and security answers are securely hashed.
              </span>
            </li>
            <li>
              <LockKeyhole size={18} />
              <span>
                <strong>Extra account detail</strong>
                Choose a security question during sign-up.
              </span>
            </li>
          </ul>
          <div className="auth-intro-footer">Simple. Private. Connected.</div>
        </aside>

        <section className="auth-form-panel">
          <div className="auth-form-heading">
            <span className="auth-eyebrow">
              {isRegister ? "GET STARTED" : "SIGN IN"}
            </span>
            <h2>{isRegister ? "Create your account" : "Welcome back"}</h2>
            <p>
              {isRegister
                ? "Add your details and set up account security."
                : "Sign in to continue to your messages."}
            </p>
          </div>

          {error && (
            <div className="auth-error" role="alert">
              {error}
            </div>
          )}

          <form className="auth-form" onSubmit={handleSubmit}>
            {isRegister && (
              <>
                <fieldset className="auth-section">
                  <legend>Personal information</legend>
                  <div className="auth-field-grid">
                    <label>
                      First name
                      <input
                        name="first_name"
                        value={formData.first_name}
                        onChange={handleChange}
                        autoComplete="given-name"
                        minLength={1}
                        maxLength={50}
                        required
                      />
                    </label>
                    <label>
                      Last name
                      <input
                        name="last_name"
                        value={formData.last_name}
                        onChange={handleChange}
                        autoComplete="family-name"
                        minLength={1}
                        maxLength={50}
                        required
                      />
                    </label>
                  </div>
                </fieldset>

                <label>
                  Username
                  <span className="auth-input-wrap">
                    <UserRound size={17} />
                    <input
                      name="username"
                      value={formData.username}
                      onChange={handleChange}
                      minLength={3}
                      maxLength={50}
                      autoComplete="username"
                      required
                    />
                  </span>
                  <small>Your username is how people find you.</small>
                </label>
              </>
            )}

            <label>
              Email address
              <span className="auth-input-wrap">
                <Mail size={17} />
                <input
                  name="email"
                  type="email"
                  value={formData.email}
                  onChange={handleChange}
                  autoComplete="email"
                  required
                />
              </span>
            </label>

            <label>
              Password
              <span className="auth-input-wrap auth-password-wrap">
                <LockKeyhole size={17} />
                <input
                  name="password"
                  type={showPassword ? "text" : "password"}
                  value={formData.password}
                  onChange={handleChange}
                  minLength={8}
                  maxLength={128}
                  autoComplete={isRegister ? "new-password" : "current-password"}
                  required
                />
                <button
                  type="button"
                  className="password-visibility"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                </button>
              </span>
            </label>

            {isRegister && (
              <>
                <section
                  className="password-strength"
                  aria-label={`Password strength: ${strength}`}
                >
                  <div className="strength-heading">
                    <strong>Password strength</strong>
                    <span className={`strength-label ${strengthTone}`}>
                      {strength}
                    </span>
                  </div>
                  <div className={`strength-meter ${strengthTone}`}>
                    {PASSWORD_RULES.map((rule, index) => (
                      <span
                        key={rule.label}
                        className={passwordChecks[index] ? "filled" : ""}
                      />
                    ))}
                  </div>
                  <ul className="password-requirements">
                    {PASSWORD_RULES.map((rule, index) => (
                      <li
                        key={rule.label}
                        className={passwordChecks[index] ? "met" : ""}
                      >
                        {passwordChecks[index] ? (
                          <Check size={14} />
                        ) : (
                          <X size={14} />
                        )}
                        {rule.label}
                      </li>
                    ))}
                  </ul>
                </section>

                <fieldset className="auth-section security-section">
                  <legend>Account security</legend>
                  <label>
                    Security question
                    <select
                      name="security_question"
                      value={formData.security_question}
                      onChange={handleChange}
                      required
                    >
                      <option value="" disabled>
                        Choose a question
                      </option>
                      {SECURITY_QUESTIONS.map(([value, question]) => (
                        <option key={value} value={value}>
                          {question}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Your answer
                    <input
                      name="security_answer"
                      value={formData.security_answer}
                      onChange={handleChange}
                      minLength={2}
                      maxLength={128}
                      autoComplete="off"
                      required
                    />
                    <small>
                      Answers are case-insensitive and stored as a secure hash.
                    </small>
                  </label>
                </fieldset>
              </>
            )}

            <button
              className="auth-submit"
              type="submit"
              disabled={
                submitting ||
                (isRegister && passwordScore !== PASSWORD_RULES.length)
              }
            >
              {submitting
                ? "Please wait..."
                : isRegister
                  ? "Create account"
                  : "Sign in"}
            </button>
          </form>

          {!isRegister && (
            <p className="auth-switch">
              <Link to="/forgot-password">Forgot your password?</Link>
            </p>
          )}

          <p className="auth-switch">
            {isRegister ? "Already have an account?" : "New to Messenger?"}{" "}
            <Link to={isRegister ? "/login" : "/register"}>
              {isRegister ? "Sign in" : "Create account"}
            </Link>
          </p>
        </section>
      </section>
    </main>
  );
}

export default AuthPage;
