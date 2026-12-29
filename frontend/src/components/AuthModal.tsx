import React, { useState } from "react";
import { Eye, EyeOff, HelpCircle, ShieldCheck, Sparkles, User, X, Crown } from "lucide-react";
import { apiFetch, setToken } from "../lib/api";
import { UserSummary } from "../types";

type RoleChoice = "customer" | "auditor" | "admin" | "super_admin";
type AuthMode = "login" | "register" | "forgot";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (user: UserSummary) => void;
}

const ROLE_META: Record<
  RoleChoice,
  { label: string; badge: string; summary: string; icon: React.FC<{ className?: string }> }
> = {
  customer: {
    label: "Customer",
    badge: "Personal Workspace",
    summary: "Shop curated fashion, consult the AI Stylist, generate full-body looks, save outfits, and preview in 3D.",
    icon: User,
  },
  auditor: {
    label: "Stylist / Auditor",
    badge: "Intelligence Access",
    summary: "Review sustainability RAG citations, material transparency disclosures, and brand audit records.",
    icon: Sparkles,
  },
  admin: {
    label: "Admin",
    badge: "Operations Portal",
    summary: "Manage catalog inventory, users, roles, extraction logs, integrations, and security audit trails.",
    icon: ShieldCheck,
  },
  super_admin: {
    label: "Super Admin",
    badge: "Platform Owner",
    summary: "Manage platform-level access, integrations, operational settings, and security audit trails.",
    icon: Crown,
  },
};

export const AuthModal: React.FC<AuthModalProps> = ({ open, onClose, onAuthenticated }) => {
  const [mode, setMode] = useState<AuthMode>("login");
  const [role, setRole] = useState<RoleChoice>("customer");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState(() => localStorage.getItem("fv_remember_email") || "");
  const [rememberEmail, setRememberEmail] = useState(() => Boolean(localStorage.getItem("fv_remember_email")));
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [showConfirmPw, setShowConfirmPw] = useState(false);
  const [recoveryCode, setRecoveryCode] = useState("");
  const [devCodeHint, setDevCodeHint] = useState<string | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  const activeMeta = ROLE_META[role];
  const RoleIcon = activeMeta.icon;

  const resetMessages = () => {
    setError(null);
    setSuccess(null);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    resetMessages();
    try {
      const res = await apiFetch<{ access_token: string; user: UserSummary }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password, expected_role: role }),
      });
      if (rememberEmail) localStorage.setItem("fv_remember_email", email.trim());
      else localStorage.removeItem("fv_remember_email");
      setToken(res.access_token);
      onAuthenticated(res.user);
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    if (password.length < 12) {
      setError("Please use a strong password of at least 12 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ access_token: string; user: UserSummary }>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName, email, password }),
      });
      if (rememberEmail) localStorage.setItem("fv_remember_email", email.trim());
      setToken(res.access_token);
      onAuthenticated(res.user);
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleRequestCode = async () => {
    if (!email.trim()) {
      setError("Enter your account email first.");
      return;
    }
    setLoading(true);
    resetMessages();
    setDevCodeHint(null);
    try {
      const res = await apiFetch<{ message: string; dev_recovery_code?: string }>("/auth/forgot", {
        method: "POST",
        body: JSON.stringify({ email, role }),
      });
      setSuccess(res.message);
      if (res.dev_recovery_code) {
        setDevCodeHint(res.dev_recovery_code);
        setRecoveryCode(res.dev_recovery_code);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    resetMessages();
    if (password.length < 12) {
      setError("New password must be at least 12 characters.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiFetch<{ message: string }>("/auth/reset", {
        method: "POST",
        body: JSON.stringify({
          email,
          role,
          recovery_code: recoveryCode,
          new_password: password,
        }),
      });
      setSuccess(res.message);
      setMode("login");
      setRecoveryCode("");
      setConfirmPassword("");
      setDevCodeHint(null);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-charcoal/55 backdrop-blur-[2px] flex items-center justify-center p-3 sm:p-4">
      <div className="bg-cream border border-stone w-full max-w-4xl max-h-[92vh] overflow-y-auto grid md:grid-cols-12 relative shadow-2xl">
        {/* Top Utility Buttons */}
        <div className="absolute top-3.5 right-3.5 z-10 flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setHelpOpen(!helpOpen)}
            aria-label="Account help"
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[10px] uppercase tracking-[0.12em] border border-stone bg-surface hover:border-olive transition-colors"
          >
            <HelpCircle className="w-3.5 h-3.5 text-olive" /> Help
          </button>
          <button onClick={onClose} aria-label="Close" className="p-1.5 border border-stone bg-surface hover:bg-ivory">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Left Role-Adaptive Editorial Column */}
        <div className="hidden md:flex md:col-span-5 bg-ivory border-r border-stone p-8 flex-col justify-between relative overflow-hidden">
          <div className="fv-bubble w-48 h-48 bg-olive/20 -top-12 -left-12 absolute" />
          <div className="fv-bubble-slow w-40 h-40 bg-sand/35 bottom-4 -right-10 absolute" />

          <div className="relative z-10">
            <p className="font-display text-2xl tracking-[0.06em]">
              FASHIONVERSE <span className="text-olive">AI</span>
            </p>
            <p className="text-[10px] uppercase tracking-[0.2em] text-charcoal/60 mt-1">
              {activeMeta.badge}
            </p>
          </div>

          <div className="relative z-10 space-y-4 my-8">
            <div className="w-12 h-12 rounded-full bg-surface border border-stone flex items-center justify-center shadow-sm">
              <RoleIcon className="w-5 h-5 text-olive-dark" />
            </div>
            <h3 className="font-display text-4xl leading-tight">{activeMeta.label} Portal</h3>
            <p className="text-sm text-charcoal/75 leading-relaxed">{activeMeta.summary}</p>
          </div>

          <div className="relative z-10 space-y-3">
            <div className="flex items-center gap-2">
              {(["customer", "auditor", "admin"] as RoleChoice[]).map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => {
                    setRole(r);
                    resetMessages();
                  }}
                  aria-label={`Select ${r} role`}
                  className={`h-1.5 rounded-full transition-all ${role === r ? "w-8 bg-olive" : "w-2 bg-charcoal/25"}`}
                />
              ))}
            </div>
            <p className="text-[10px] text-charcoal/55 leading-relaxed">
              Server-enforced RBAC · Salted scrypt hashing · Consent-gated biometric storage
            </p>
          </div>
        </div>

        {/* Right Form Column */}
        <div className="md:col-span-7 p-6 sm:p-8 flex flex-col justify-center">
          {helpOpen ? (
            <div className="space-y-4 py-4">
              <h3 className="font-display text-3xl">Account & Security Help</h3>
              <ul className="space-y-2.5 text-xs text-charcoal/75 leading-relaxed list-disc list-inside">
                <li><strong>Self-service registration</strong> creates a <code>Customer</code> account only. Stylist/Auditor and Admin roles are assigned strictly by administrators.</li>
                <li><strong>Password recovery</strong> uses a hashed single-use recovery code expiring in 15 minutes. In local dev mode, the code is shown inline because outbound Gmail/Outlook delivery requires Phase 8 credentials.</li>
                <li><strong>Privacy & photos:</strong> Reference photos and body measurements are protected by explicit consent toggles and can be deleted anytime in Profile → Privacy.</li>
                <li><strong>Sample data honesty:</strong> Items tagged <code>sample_seed</code> are demonstration entries, never fabricated live retail inventory.</li>
              </ul>
              <button type="button" onClick={() => setHelpOpen(false)} className="btn-primary">
                Got it
              </button>
            </div>
          ) : (
            <div className="space-y-4 pt-4 md:pt-0">
              <div>
                <p className="text-[10px] uppercase tracking-[0.2em] text-olive-dark">
                  {mode === "login" ? "Sign in to FashionVerse" : mode === "register" ? "Join FashionVerse" : "Account Recovery"}
                </p>
                <h3 className="font-display text-3xl sm:text-4xl mt-0.5">
                  {mode === "login" ? "Welcome Back" : mode === "register" ? "Create Account" : "Reset Password"}
                </h3>
                {mode === "register" && (
                  <p className="text-xs text-charcoal/65 mt-1">
                    New accounts are created with the <strong>Customer</strong> role. Admin/Auditor access is assigned separately.
                  </p>
                )}
              </div>

              {/* Role Selector Cards (Login & Forgot) */}
              {mode !== "register" && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2" role="group" aria-label="Role">
                  {(["customer", "auditor", "admin", "super_admin"] as RoleChoice[]).map((r) => {
                    const meta = ROLE_META[r];
                    const Icon = meta.icon;
                    const active = role === r;
                    return (
                      <button
                        key={r}
                        type="button"
                        onClick={() => { setRole(r); resetMessages(); }}
                        className={`p-2.5 border text-left transition-all ${
                          active
                            ? "border-olive bg-olive-soft/70 text-charcoal"
                            : "border-stone bg-surface text-charcoal/65 hover:border-charcoal/40"
                        }`}
                      >
                        <Icon className={`w-3.5 h-3.5 mb-1 ${active ? "text-olive-dark" : ""}`} />
                        <span className="block text-[10px] uppercase tracking-[0.1em] font-medium truncate">
                          {meta.label}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}

              {mode === "login" && (
                <form onSubmit={handleLogin} className="space-y-3">
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Email address"
                    className="input-editorial"
                    required
                  />
                  <div className="relative">
                    <input
                      type={showPw ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter your password"
                      className="input-editorial pr-10"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPw(!showPw)}
                      aria-label={showPw ? "Hide password" : "Show password"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-charcoal/55 hover:text-charcoal"
                    >
                      {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <label className="inline-flex items-center gap-2 text-charcoal/70">
                      <input
                        type="checkbox"
                        checked={rememberEmail}
                        onChange={(e) => setRememberEmail(e.target.checked)}
                        className="accent-olive"
                      />
                      Remember my email
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setMode("forgot");
                        setPassword("");
                        setConfirmPassword("");
                        resetMessages();
                      }}
                      className="underline text-olive-dark"
                    >
                      Forgot password?
                    </button>
                  </div>
                  {error && <p className="text-xs text-red-700 bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 p-2.5">{error}</p>}
                  {success && <p className="text-xs text-olive-dark bg-olive-soft border border-olive p-2.5">{success}</p>}
                  <button type="submit" disabled={loading} className="btn-primary w-full">
                    {loading ? "Signing in…" : `Sign in as ${activeMeta.label}`}
                  </button>
                </form>
              )}

              {mode === "register" && (
                <form onSubmit={handleRegister} className="space-y-3">
                  <input
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Full name"
                    className="input-editorial"
                    required
                  />
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="Email address"
                    className="input-editorial"
                    required
                  />
                  <div className="relative">
                    <input
                      type={showPw ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Password (min 12 characters)"
                      className="input-editorial pr-10"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPw(!showPw)}
                      aria-label={showPw ? "Hide password" : "Show password"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-charcoal/55"
                    >
                      {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <div className="relative">
                    <input
                      type={showConfirmPw ? "text" : "password"}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="Confirm password"
                      className="input-editorial pr-10"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPw(!showConfirmPw)}
                      aria-label={showConfirmPw ? "Hide password" : "Show password"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-charcoal/55"
                    >
                      {showConfirmPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  {error && <p className="text-xs text-red-700 bg-red-50 dark:bg-red-950/40 border border-red-200 p-2.5">{error}</p>}
                  <button type="submit" disabled={loading} className="btn-primary w-full">
                    {loading ? "Creating account…" : "Create Customer Account"}
                  </button>
                </form>
              )}

              {mode === "forgot" && (
                <form onSubmit={handleResetPassword} className="space-y-3">
                  <div className="flex gap-2">
                    <input
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="Registered email"
                      className="input-editorial"
                      required
                    />
                    <button type="button" onClick={() => void handleRequestCode()} disabled={loading} className="btn-secondary shrink-0 !px-3">
                      Get Code
                    </button>
                  </div>
                  {devCodeHint && (
                    <p className="text-[11px] bg-ivory border border-olive p-2 text-charcoal/80">
                      Dev recovery code (local mode only): <strong>{devCodeHint}</strong>
                    </p>
                  )}
                  <input
                    value={recoveryCode}
                    onChange={(e) => setRecoveryCode(e.target.value)}
                    placeholder="One-time recovery code (e.g., FV-XXXXXXXX)"
                    className="input-editorial"
                    required
                  />
                  <div className="relative">
                    <input
                      type={showPw ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="New password (min 12 characters)"
                      className="input-editorial pr-10"
                      required
                    />
                    <button
                      type="button"
                      onClick={() => setShowPw(!showPw)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-charcoal/55"
                    >
                      {showPw ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <input
                    type="password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    placeholder="Confirm new password"
                    className="input-editorial"
                    required
                  />
                  {error && <p className="text-xs text-red-700 bg-red-50 dark:bg-red-950/40 border border-red-200 p-2.5">{error}</p>}
                  {success && <p className="text-xs text-olive-dark bg-olive-soft border border-olive p-2.5">{success}</p>}
                  <button type="submit" disabled={loading} className="btn-primary w-full">
                    {loading ? "Resetting…" : "Reset Password"}
                  </button>
                </form>
              )}

              <div className="pt-3 border-t border-stone flex flex-wrap justify-between gap-2 text-[11px] text-charcoal/65">
                {mode === "login" ? (
                  <button
                    type="button"
                    onClick={() => {
                      setMode("register");
                      setRole("customer");
                      setPassword("");
                      setConfirmPassword("");
                      resetMessages();
                    }}
                    className="underline text-olive-dark"
                  >
                    New to FashionVerse? Create account
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      setMode("login");
                      resetMessages();
                    }}
                    className="underline text-olive-dark"
                  >
                    Back to sign in
                  </button>
                )}
                <span>Use your own account credentials. Demo access is local-development only.</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
