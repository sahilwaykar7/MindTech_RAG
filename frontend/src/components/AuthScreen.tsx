import { Brain, LogIn, UserPlus } from "lucide-react";
import { useState } from "react";

interface Props {
  loading: boolean;
  error: string | null;
  onLogin: (email: string, password: string) => void;
  onSignup: (name: string, email: string, password: string) => void;
}

export function AuthScreen({ loading, error, onLogin, onSignup }: Props) {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const submit = () => {
    if (loading) return;
    if (mode === "signup") {
      onSignup(name.trim(), email.trim(), password);
      return;
    }
    onLogin(email.trim(), password);
  };

  return (
    <div className="min-h-screen flex items-center justify-center px-4 bg-surface">
      <div className="w-full max-w-md glass-panel p-6">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-accent to-indigo-600 flex items-center justify-center shadow-glow">
            <Brain className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="font-display text-xl font-bold text-white">
              MindTech RAG
            </h1>
            <p className="text-xs text-slate-500">
              Sign in to track your token usage
            </p>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 mb-5">
          <button
            type="button"
            className={mode === "login" ? "btn-primary" : "btn-ghost"}
            onClick={() => setMode("login")}
          >
            <LogIn className="w-4 h-4" />
            Login
          </button>
          <button
            type="button"
            className={mode === "signup" ? "btn-primary" : "btn-ghost"}
            onClick={() => setMode("signup")}
          >
            <UserPlus className="w-4 h-4" />
            Signup
          </button>
        </div>

        <div className="space-y-3">
          {mode === "signup" && (
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Name"
              className="w-full rounded-xl bg-surface border border-border px-4 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-accent/40"
            />
          )}
          <input
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="Email"
            type="email"
            className="w-full rounded-xl bg-surface border border-border px-4 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-accent/40"
          />
          <input
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="Password"
            type="password"
            className="w-full rounded-xl bg-surface border border-border px-4 py-3 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-accent/40"
            onKeyDown={(event) => {
              if (event.key === "Enter") submit();
            }}
          />
        </div>

        {error && (
          <p className="mt-4 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
        )}

        <button
          type="button"
          className="btn-primary w-full mt-5"
          onClick={submit}
          disabled={
            loading ||
            !email.trim() ||
            !password ||
            (mode === "signup" && !name.trim())
          }
        >
          {mode === "signup" ? (
            <UserPlus className="w-4 h-4" />
          ) : (
            <LogIn className="w-4 h-4" />
          )}
          {loading
            ? "Please wait"
            : mode === "signup"
              ? "Create account"
              : "Login"}
        </button>
      </div>
    </div>
  );
}
