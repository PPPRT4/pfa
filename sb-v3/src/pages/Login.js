import React, { useState } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Brand, ThemeButton } from "../components/Brand";
import { signIn } from "../utils/api";
import "./Login.css";

export default function Login() {
  const [register, setRegister] = useState(false);
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  async function submit(event) {
    event.preventDefault();
    if (loading) return;
    const form = new FormData(event.currentTarget);
    const username = form.get("username")?.trim();
    if (register && !username) return setError("Enter a username.");
    setError("");
    setLoading(true);
    try {
      await signIn(form.get("email").trim(), form.get("password"), username);
      navigate("/notes", { replace: true });
    } catch (err) {
      setError(err instanceof TypeError ? "Can’t reach the server. Please try again." : err.message);
    } finally {
      setLoading(false);
    }
  }

  function switchMode() {
    setRegister(!register);
    setVisible(false);
    setError("");
  }

  return (
    <main className="auth">
      <div className="print" aria-hidden="true" />
      <section className="access">
        <ThemeButton />
        <div className="credentials">
          <Link to="/" style={{ color: "inherit", textDecoration: "none" }}><Brand /></Link>
          <h1>{register ? "Create account" : "Welcome back"}<span>.</span></h1>
          <p>{register ? "Start a personal notebook of your own." : "Sign in to your personal notebook."}</p>
          <form onSubmit={submit}>
            {register && (
              <label>Username
                <input name="username" autoComplete="nickname" placeholder="Your name" required maxLength={80} />
              </label>
            )}
            <label>Email address
              <input type="email" name="email" autoComplete="username" placeholder="you@example.com" required />
            </label>
            <div className="password">
              <label>Password
                <input key={register} name="password" type={visible ? "text" : "password"}
                  autoComplete={register ? "new-password" : "current-password"}
                  required minLength={register ? 8 : 1}
                  placeholder={register ? "At least 8 characters" : "Enter your password"} />
              </label>
              <button className="icon-button" type="button" aria-label={visible ? "Hide password" : "Show password"}
                onClick={() => setVisible(!visible)}>
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </div>
            {error && <p role="alert">{error}</p>}
            <button className="btn-primary" disabled={loading}>
              {loading ? "Please wait…" : register ? "Create account" : "Sign in"}
              <ArrowRight />
            </button>
          </form>
          <p className="switch">{register ? "Already have an account?" : "New to Second Brain?"}{" "}
            <button className="link" disabled={loading} onClick={switchMode}>
              {register ? "Sign in" : "Create an account"}
            </button>
          </p>
        </div>
      </section>
    </main>
  );
}
