import React, { useEffect, useState } from "react";
import {
  CreditCard,
  HelpCircle,
  KeyRound,
  Moon,
  PanelLeftOpen,
  Shield,
  Sun,
} from "lucide-react";
import { apiFetch, formatINR } from "../lib/api";
import { useTheme } from "../contexts/ThemeContext";
import { UserSummary } from "../types";

interface PaymentItem {
  id: string;
  order_id: string;
  provider: string;
  provider_order_id: string;
  provider_payment_id: string | null;
  amount_paise: number;
  currency: string;
  status: string;
  order_status: string;
  created_at: string;
}

interface PaymentStatus {
  razorpay_mode: string;
  razorpay_test_configured: boolean;
  live_payments_enabled: boolean;
}

export const PaymentsView: React.FC<{ user: UserSummary | null; onSignIn: () => void }> = ({
  user,
  onSignIn,
}) => {
  const [status, setStatus] = useState<PaymentStatus | null>(null);
  const [payments, setPayments] = useState<PaymentItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void apiFetch<PaymentStatus>("/payments/status")
      .then(setStatus)
      .catch(() => setStatus(null));
    if (user) {
      void apiFetch<{ items: PaymentItem[] }>("/payments/my")
        .then((res) => setPayments(res.items || []))
        .catch((err) => setError((err as Error).message));
    }
  }, [user]);

  return (
    <section className="space-y-6 max-w-4xl">
      <div className="border-b border-stone pb-4">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Billing & Transactions</p>
        <h2 className="font-display text-4xl mt-1">Payments</h2>
      </div>

      <div className="fv-layer-panel p-5 space-y-2 text-xs">
        <p className="text-[11px] uppercase tracking-[0.14em] text-olive-dark font-medium flex items-center gap-1.5">
          <CreditCard className="w-4 h-4" /> Gateway Configuration Status
        </p>
        {status ? (
          <div className="flex flex-wrap gap-4 text-charcoal/80 pt-1">
            <span>Mode: <strong className="uppercase">{status.razorpay_mode}</strong></span>
            <span>Test Keys Configured: <strong>{status.razorpay_test_configured ? "Yes" : "No (503 until set)"}</strong></span>
            <span>Live Payments Enabled: <strong>{status.live_payments_enabled ? "Yes" : "No (locked off)"}</strong></span>
          </div>
        ) : (
          <p className="text-charcoal/60">Checking payment gateway status…</p>
        )}
        <p className="text-[11px] text-charcoal/55 pt-1">
          Raw card numbers and CVV are never stored. Verified payments require Razorpay server-side HMAC signature confirmation and signed webhooks.
        </p>
      </div>

      {!user ? (
        <div className="fv-neumorphic p-6 space-y-3">
          <p className="text-sm text-charcoal/70">Sign in to view your persisted transaction and refund history.</p>
          <button type="button" onClick={onSignIn} className="btn-primary">Sign In</button>
        </div>
      ) : error ? (
        <p className="text-xs text-red-700">{error}</p>
      ) : payments.length === 0 ? (
        <div className="fv-neumorphic-inset p-8 text-center text-sm text-charcoal/60">
          No verified payment transactions recorded for your account yet.
        </div>
      ) : (
        <div className="space-y-3">
          {payments.map((p) => (
            <div key={p.id} className="fv-layer-panel p-4 flex flex-wrap justify-between gap-4 text-xs">
              <div>
                <span className="px-2 py-0.5 text-[10px] uppercase tracking-[0.12em] bg-olive text-cream">
                  {p.status}
                </span>
                <p className="font-display text-2xl mt-1">Order {p.order_id}</p>
                <p className="text-charcoal/60">Provider Order: {p.provider_order_id}</p>
                {p.provider_payment_id && <p className="text-charcoal/60">Payment ID: {p.provider_payment_id}</p>}
              </div>
              <div className="text-right space-y-1">
                <p className="text-lg font-semibold">{formatINR(p.amount_paise / 100)}</p>
                <p className="text-charcoal/55 uppercase text-[10px]">{p.provider} · {p.currency}</p>
                <p className="text-charcoal/55 text-[11px]">{new Date(p.created_at).toLocaleString()}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
};

export const SettingsView: React.FC<{
  navCollapsed: boolean;
  onToggleSidebar: () => void;
  onOpenPrivacy: () => void;
  onOpenProfile: () => void;
  user: UserSummary | null;
  onSignIn: () => void;
}> = ({ navCollapsed, onToggleSidebar, onOpenPrivacy, onOpenProfile, user, onSignIn }) => {
  const { theme, toggleTheme } = useTheme();
  return (
    <section className="space-y-6 max-w-3xl">
      <div className="border-b border-stone pb-4">
        <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Preferences & Workspace</p>
        <h2 className="font-display text-4xl mt-1">Settings</h2>
      </div>

      <div className="fv-layer-panel p-5 flex items-center justify-between gap-4">
        <div>
          <p className="font-medium text-sm flex items-center gap-2">
            {theme === "dark" ? <Moon className="w-4 h-4 text-olive" /> : <Sun className="w-4 h-4 text-olive" />}
            Appearance Theme
          </p>
          <p className="text-xs text-charcoal/65 mt-0.5">
            Switch between Cream Light Editorial and Warm Obsidian Dark Editorial modes.
          </p>
        </div>
        <button type="button" onClick={toggleTheme} className="btn-secondary !py-2">
          {theme === "dark" ? "Use Light Mode" : "Use Dark Mode"}
        </button>
      </div>

      <div className="fv-layer-panel p-5 flex items-center justify-between gap-4">
        <div>
          <p className="font-medium text-sm flex items-center gap-2">
            <PanelLeftOpen className="w-4 h-4 text-olive" /> Navigation Sidebar
          </p>
          <p className="text-xs text-charcoal/65 mt-0.5">
            Currently {navCollapsed ? "collapsed to icons" : "expanded with labels"} (saved in browser).
          </p>
        </div>
        <button type="button" onClick={onToggleSidebar} className="btn-secondary !py-2">
          {navCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
        </button>
      </div>

      <div className="fv-layer-panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="font-medium text-sm flex items-center gap-2">
            <Shield className="w-4 h-4 text-olive" /> Privacy, Consent & Security
          </p>
          <p className="text-xs text-charcoal/65 mt-0.5">
            Manage photo consent, biometric deletion, fashion measurements, and password changes.
          </p>
        </div>
        <div className="flex gap-2">
          {user ? (
            <>
              <button type="button" onClick={onOpenProfile} className="btn-secondary !py-2">Edit Profile</button>
              <button type="button" onClick={onOpenPrivacy} className="btn-primary !py-2">
                <KeyRound className="w-3.5 h-3.5" /> Security & Consent
              </button>
            </>
          ) : (
            <button type="button" onClick={onSignIn} className="btn-primary !py-2">Sign In</button>
          )}
        </div>
      </div>
    </section>
  );
};

export const HelpSupportView: React.FC = () => (
  <section className="space-y-6 max-w-4xl">
    <div className="border-b border-stone pb-4">
      <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Documentation & Transparency</p>
      <h2 className="font-display text-4xl mt-1 flex items-center gap-2">
        <HelpCircle className="w-7 h-7 text-olive" /> Help & Support
      </h2>
    </div>

    <div className="grid md:grid-cols-2 gap-4 text-xs">
      <div className="fv-layer-panel p-5 space-y-2">
        <h3 className="font-display text-2xl">Sample Catalog vs. Real Orders</h3>
        <p className="text-charcoal/75 leading-relaxed">
          Items marked <strong>Sample Seed</strong> are curated demonstration records using representative photography and cannot be purchased (`409 Conflict`). Real non-sample SKUs with stock can proceed through Razorpay test checkout once test credentials are configured.
        </p>
      </div>
      <div className="fv-layer-panel p-5 space-y-2">
        <h3 className="font-display text-2xl">AI Model & Virtual Try-On</h3>
        <p className="text-charcoal/75 leading-relaxed">
          Free zero-key image generation uses Pollinations (small watermark, ~1 req/45s IP limit). Pixel-accurate try-on on an uploaded personal photograph activates when <code>VTON_PROVIDER=fashn</code> and <code>VTON_API_KEY</code> are set. Continuous runway video activates with <code>VIDEO_GEN_PROVIDER</code>.
        </p>
      </div>
      <div className="fv-neumorphic p-5 space-y-2">
        <h3 className="font-display text-2xl">Privacy & Consent Controls</h3>
        <p className="text-charcoal/75 leading-relaxed">
          Uploaded photos are validated strictly after explicit consent and are never used for AI model training. Visit <strong>My Profile → Privacy & Consent</strong> to withdraw consent or delete saved measurements and avatar data anytime.
        </p>
      </div>
      <div className="fv-neumorphic p-5 space-y-2">
        <h3 className="font-display text-2xl">External Integrations</h3>
        <p className="text-charcoal/75 leading-relaxed">
          WhatsApp, Gmail, Outlook, Telegram, Gemini, Hugging Face, Redis, Supabase, and Razorpay remain honestly marked unconfigured/dry-run until official credentials are set in backend environment variables or the Admin Console.
        </p>
      </div>
    </div>
  </section>
);
