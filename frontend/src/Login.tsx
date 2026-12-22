import { useState } from "react";
import { ArrowRight, LockKeyhole, PhoneCall, ShieldCheck } from "lucide-react";
import { api, errorMessage } from "./api";

export default function Login({ onLogin }: { onLogin: () => void }) {
  const [pin, setPin] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/auth/login", { pin });
      onLogin();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="login-screen">
      <section className="login-brand">
        <div className="brand">
          <span className="brand-icon">
            <PhoneCall size={21} />
          </span>
          <span>
            callqueue<span className="brand-dot">.</span>
          </span>
        </div>
        <div className="login-intro">
          <p className="eyebrow">LENDING WORKSPACE</p>
          <h1>
            Make the next
            <br />
            call count.
          </h1>
          <p>
            Keep track of conversations, follow through on promises, and make
            every customer interaction intentional.
          </p>
        </div>
        <div className="login-art" aria-hidden="true">
          <div />
          <div />
          <div />
          <div />
          <div />
        </div>
        <div className="login-footer">
          <ShieldCheck size={17} /> Private lending workspace
        </div>
      </section>
      <section className="login-body">
        <form className="login-form" onSubmit={submit}>
          <div className="login-lock">
            <LockKeyhole size={23} />
          </div>
          <h2>Welcome back</h2>
          <p>Enter your workspace PIN to continue.</p>
          <label htmlFor="pin">Access PIN</label>
          <input
            id="pin"
            type="password"
            inputMode="numeric"
            autoComplete="current-password"
            value={pin}
            onChange={(e) => setPin(e.target.value)}
            required
            autoFocus
            placeholder="Enter your PIN"
          />
          {error && (
            <div className="notice error" role="alert">
              {error}
            </div>
          )}
          <button className="primary login-button" disabled={busy || !pin}>
            {busy ? "Signing in…" : "Open workspace"}
            <ArrowRight size={17} />
          </button>
          <small>
            PIN authentication protects access to the queue and call records.
          </small>
        </form>
      </section>
    </main>
  );
}
