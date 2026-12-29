import React, { useEffect, useState } from "react";
import { Bell, Check, KeyRound, Package, Shield, Trash2 } from "lucide-react";
import { apiFetch, formatINR } from "../lib/api";
import { UserSummary } from "../types";

interface ProfileViewProps {
  user: UserSummary;
  initialTab?: "prefs" | "orders" | "notifications" | "privacy";
  onSignOut: () => void;
  onNotify: (msg: string) => void;
}

interface OrderRecord {
  id: string;
  status: string;
  total_inr: number;
  payment_mode: string;
  created_at: string;
  returns?: { action_type: string; reason: string; status: string }[];
  items: { product: { title: string }; quantity: number }[];
}

interface NotificationRecord {
  id: string;
  title: string;
  body: string;
  channel: string;
  is_read: boolean;
  created_at: string;
}

const AESTHETIC_OPTIONS = [
  "minimalist", "streetwear", "casual", "formal", "traditional",
  "indo-western", "luxury", "vintage", "korean fashion", "bohemian",
  "sporty", "contemporary",
];

const CONSENT_LABELS: Record<string, string> = {
  photo_processing: "Photo processing for Virtual Studio previews",
  ai_personalization: "Use profile preferences for AI styling & ranking",
  notifications: "Receive order & sustainability alerts",
  no_training_ack: "Acknowledge no biometric training without explicit opt-in",
};

export const ProfileView: React.FC<ProfileViewProps> = ({ user, initialTab = "prefs", onSignOut, onNotify }) => {
  const [tab, setTab] = useState<"prefs" | "orders" | "notifications" | "privacy">(initialTab);
  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);
  const [aesthetics, setAesthetics] = useState<string[]>([]);
  const [colours, setColours] = useState("Cream, Muted Olive, Charcoal");
  const [fabrics, setFabrics] = useState("Linen, Organic Cotton, Lyocell");
  const [occasions, setOccasions] = useState("college, office, weddings");
  const [budgetMin, setBudgetMin] = useState(500);
  const [budgetMax, setBudgetMax] = useState(5000);
  const [size, setSize] = useState("M");
  const [city, setCity] = useState("");
  const [climate, setClimate] = useState("tropical");
  const [heightCm, setHeightCm] = useState("");
  const [chestCm, setChestCm] = useState("");
  const [waistCm, setWaistCm] = useState("");
  const [hipCm, setHipCm] = useState("");
  const [consents, setConsents] = useState<Record<string, { granted: number | boolean }>>({});
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [saving, setSaving] = useState(false);
  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");

  const loadAll = async () => {
    try {
      const [prof, ord, notifs] = await Promise.all([
        apiFetch<{
          preferences: {
            aesthetics: string[];
            preferred_colours: string[];
            preferred_fabrics: string[];
            occasions: string[];
            budget_min_inr: number;
            budget_max_inr: number;
            clothing_size: string;
            location_city: string;
            climate: string;
          };
          measurements: { height_cm?: number; chest_cm?: number; waist_cm?: number; hip_cm?: number } | null;
          consents: Record<string, { granted: number | boolean }>;
        }>("/profile"),
        apiFetch<{ items: OrderRecord[] }>("/orders"),
        apiFetch<{ items: NotificationRecord[] }>("/notifications"),
      ]);
      const p = prof.preferences;
      setAesthetics(p.aesthetics || []);
      setColours((p.preferred_colours || []).join(", "));
      setFabrics((p.preferred_fabrics || []).join(", "));
      setOccasions((p.occasions || []).join(", "));
      setBudgetMin(p.budget_min_inr ?? 500);
      setBudgetMax(p.budget_max_inr ?? 5000);
      setSize(p.clothing_size || "M");
      setCity(p.location_city || "");
      setClimate(p.climate || "tropical");
      setHeightCm(prof.measurements?.height_cm ? String(prof.measurements.height_cm) : "");
      setChestCm(prof.measurements?.chest_cm ? String(prof.measurements.chest_cm) : "");
      setWaistCm(prof.measurements?.waist_cm ? String(prof.measurements.waist_cm) : "");
      setHipCm(prof.measurements?.hip_cm ? String(prof.measurements.hip_cm) : "");
      setConsents(prof.consents || {});
      setOrders(ord.items || []);
      setNotifications(notifs.items || []);
    } catch (err) {
      onNotify((err as Error).message);
    }
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const toggleAesthetic = (item: string) => {
    setAesthetics((prev) => (prev.includes(item) ? prev.filter((x) => x !== item) : [...prev, item]));
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch("/profile", {
        method: "PUT",
        body: JSON.stringify({
          aesthetics,
          preferred_colours: colours.split(",").map((s) => s.trim()).filter(Boolean),
          preferred_fabrics: fabrics.split(",").map((s) => s.trim()).filter(Boolean),
          occasions: occasions.split(",").map((s) => s.trim()).filter(Boolean),
          budget_min_inr: budgetMin,
          budget_max_inr: budgetMax,
          clothing_size: size,
          location_city: city,
          climate,
          height_cm: heightCm ? Number(heightCm) : null,
          chest_cm: chestCm ? Number(chestCm) : null,
          waist_cm: waistCm ? Number(waistCm) : null,
          hip_cm: hipCm ? Number(hipCm) : null,
        }),
      });
      onNotify("Fashion profile & measurements saved.");
    } catch (err) {
      onNotify((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const toggleConsent = async (consentType: string, granted: boolean) => {
    await apiFetch("/profile/consent", {
      method: "POST",
      body: JSON.stringify({ consent_type: consentType, granted }),
    });
    setConsents((prev) => ({ ...prev, [consentType]: { granted } }));
    onNotify("Privacy consent updated.");
  };

  const markRead = async (id: string) => {
    await apiFetch(`/notifications/${id}/read`, { method: "POST" });
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  return (
    <section className="space-y-6">
      <div className="border-b border-stone pb-5 flex flex-wrap justify-between gap-4 items-end">
        <div>
          <p className="text-[11px] uppercase tracking-[0.2em] text-olive-dark">Customer Workspace</p>
          <h2 className="font-display text-4xl md:text-5xl mt-1">{user.full_name}</h2>
          <p className="text-xs text-charcoal/65 mt-1">
            {user.email} · Role: <code className="uppercase">{user.role}</code>
          </p>
        </div>
        <button onClick={onSignOut} className="btn-secondary">
          Sign Out
        </button>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-stone pb-3">
        {(
          [
            ["prefs", "Fashion Profile"],
            ["orders", `Orders (${orders.length})`],
            ["notifications", `Notifications (${notifications.filter((n) => !n.is_read).length})`],
            ["privacy", "Privacy & Consent"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`px-4 py-2 text-[11px] uppercase tracking-[0.14em] border transition-colors ${
              tab === id ? "bg-charcoal text-cream border-charcoal" : "bg-white border-stone hover:border-charcoal"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "prefs" && (
        <form onSubmit={saveProfile} className="editorial-card p-6 space-y-6">
          <div>
            <p className="text-xs uppercase tracking-[0.14em] text-charcoal/70 mb-2">Preferred Aesthetics</p>
            <div className="flex flex-wrap gap-2">
              {AESTHETIC_OPTIONS.map((a) => (
                <button
                  type="button"
                  key={a}
                  onClick={() => toggleAesthetic(a)}
                  className={`px-3 py-1.5 text-[11px] capitalize border transition-colors ${
                    aesthetics.includes(a)
                      ? "bg-olive text-cream border-olive"
                      : "bg-cream border-stone text-charcoal hover:border-olive"
                  }`}
                >
                  {a}
                </button>
              ))}
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
              Preferred Colours
              <input value={colours} onChange={(e) => setColours(e.target.value)} className="input-editorial mt-1.5" />
            </label>
            <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
              Preferred Fabrics
              <input value={fabrics} onChange={(e) => setFabrics(e.target.value)} className="input-editorial mt-1.5" />
            </label>
            <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
              Frequent Occasions
              <input value={occasions} onChange={(e) => setOccasions(e.target.value)} className="input-editorial mt-1.5" />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
                Clothing Size
                <select value={size} onChange={(e) => setSize(e.target.value)} className="input-editorial mt-1.5">
                  {["XS", "S", "M", "L", "XL", "XXL"].map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </label>
              <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
                Climate
                <select value={climate} onChange={(e) => setClimate(e.target.value)} className="input-editorial mt-1.5">
                  <option value="tropical">Tropical / Humid</option>
                  <option value="dry">Dry / Warm</option>
                  <option value="temperate">Temperate</option>
                  <option value="cold">Cold</option>
                </select>
              </label>
            </div>
            <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
              Budget Min (INR)
              <input type="number" min={0} value={budgetMin} onChange={(e) => setBudgetMin(Number(e.target.value))} className="input-editorial mt-1.5" />
            </label>
            <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70">
              Budget Max (INR)
              <input type="number" min={0} value={budgetMax} onChange={(e) => setBudgetMax(Number(e.target.value))} className="input-editorial mt-1.5" />
            </label>
            <label className="text-xs uppercase tracking-[0.12em] text-charcoal/70 md:col-span-2">
              City / Location (optional)
              <input value={city} onChange={(e) => setCity(e.target.value)} placeholder="e.g., Bengaluru" className="input-editorial mt-1.5" />
            </label>
          </div>

          <div className="pt-4 border-t border-stone">
            <p className="text-xs uppercase tracking-[0.14em] text-olive-dark mb-3">
              Optional Body Measurements (cm) — Private & Deletable Anytime
            </p>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <input type="number" placeholder="Height (cm)" value={heightCm} onChange={(e) => setHeightCm(e.target.value)} className="input-editorial" />
              <input type="number" placeholder="Chest (cm)" value={chestCm} onChange={(e) => setChestCm(e.target.value)} className="input-editorial" />
              <input type="number" placeholder="Waist (cm)" value={waistCm} onChange={(e) => setWaistCm(e.target.value)} className="input-editorial" />
              <input type="number" placeholder="Hip (cm)" value={hipCm} onChange={(e) => setHipCm(e.target.value)} className="input-editorial" />
            </div>
          </div>

          <button type="submit" disabled={saving} className="btn-primary">
            {saving ? "Saving…" : "Save Fashion Profile"}
          </button>
        </form>
      )}

      {tab === "orders" && (
        <div className="space-y-3">
          {orders.length === 0 ? (
            <div className="editorial-card p-8 text-center text-sm text-charcoal/60">
              <Package className="w-7 h-7 mx-auto text-olive mb-2" />
              No orders placed yet.
            </div>
          ) : (
            orders.map((o) => (
              <div key={o.id} className="editorial-card p-5 flex flex-wrap justify-between gap-4">
                <div>
                  <span className="text-[10px] uppercase tracking-[0.14em] bg-olive text-cream px-2 py-0.5">
                    {o.status} · {o.payment_mode}
                  </span>
                  <h3 className="font-display text-2xl mt-1">{o.id}</h3>
                  <p className="text-xs text-charcoal/65">
                    {o.items.map((it) => `${it.product.title} ×${it.quantity}`).join(", ")}
                  </p>
                </div>
                <div className="text-right space-y-1.5">
                  <p className="font-semibold text-sm">{formatINR(o.total_inr)}</p>
                  <p className="text-[11px] text-charcoal/55">{new Date(o.created_at).toLocaleString()}</p>
                  {o.status !== "cancelled" && (
                    <div className="flex gap-2 justify-end pt-1">
                      <button
                        onClick={() => {
                          void apiFetch(`/orders/${o.id}/cancel`, {
                            method: "POST",
                            body: JSON.stringify({ reason: "Customer requested cancellation" }),
                          })
                            .then(() => {
                              onNotify(`Order ${o.id} cancelled.`);
                              void loadAll();
                            })
                            .catch((err) => onNotify((err as Error).message));
                        }}
                        className="text-[10px] uppercase tracking-[0.12em] underline text-red-700"
                      >
                        Cancel
                      </button>
                      <button
                        onClick={() => {
                          void apiFetch(`/orders/${o.id}/return`, {
                            method: "POST",
                            body: JSON.stringify({ reason: "Size/fit exchange request" }),
                          })
                            .then(() => {
                              onNotify(`Return requested for ${o.id}.`);
                              void loadAll();
                            })
                            .catch((err) => onNotify((err as Error).message));
                        }}
                        className="text-[10px] uppercase tracking-[0.12em] underline text-olive-dark"
                      >
                        Request Return
                      </button>
                    </div>
                  )}
                  {o.returns && o.returns.length > 0 && (
                    <p className="text-[10px] text-olive-dark">
                      {o.returns[0].action_type.toUpperCase()}: {o.returns[0].status}
                    </p>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {tab === "notifications" && (
        <div className="space-y-3">
          {notifications.map((n) => (
            <div
              key={n.id}
              className={`editorial-card p-4 flex justify-between gap-4 items-start ${
                n.is_read ? "opacity-70" : "border-l-2 border-l-olive"
              }`}
            >
              <div className="flex gap-3">
                <Bell className="w-4 h-4 text-olive mt-1 shrink-0" />
                <div>
                  <p className="text-sm font-medium">{n.title}</p>
                  <p className="text-xs text-charcoal/70 mt-0.5">{n.body}</p>
                  <p className="text-[10px] text-charcoal/45 mt-1 uppercase tracking-[0.1em]">
                    {n.channel} · {new Date(n.created_at).toLocaleString()}
                  </p>
                </div>
              </div>
              {!n.is_read && (
                <button onClick={() => void markRead(n.id)} className="text-[10px] uppercase tracking-[0.12em] underline inline-flex items-center gap-1 shrink-0">
                  <Check className="w-3 h-3" /> Mark Read
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "privacy" && (
        <div className="editorial-card p-6 space-y-5">
          <h3 className="font-display text-2xl flex items-center gap-2">
            <Shield className="w-5 h-5 text-olive" /> Consent Records
          </h3>
          <div className="space-y-3">
            {Object.entries(CONSENT_LABELS).map(([key, label]) => {
              const active = Boolean(consents[key]?.granted);
              return (
                <label key={key} className="flex items-center justify-between gap-4 border border-stone p-3.5 bg-cream/60 text-xs">
                  <span>{label}</span>
                  <input
                    type="checkbox"
                    checked={active}
                    onChange={(e) => void toggleConsent(key, e.target.checked)}
                    className="w-4 h-4 accent-olive"
                  />
                </label>
              );
            })}
          </div>
          <div className="pt-4 border-t border-stone space-y-3">
            <h4 className="font-display text-2xl flex items-center gap-2">
              <KeyRound className="w-4 h-4 text-olive" /> Change Password
            </h4>
            <div className="grid sm:grid-cols-3 gap-3">
              <input
                type="password"
                placeholder="Current password"
                value={currentPw}
                onChange={(e) => setCurrentPw(e.target.value)}
                className="input-editorial"
              />
              <input
                type="password"
                placeholder="New password (min 12)"
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
                className="input-editorial"
              />
              <input
                type="password"
                placeholder="Confirm new password"
                value={confirmPw}
                onChange={(e) => setConfirmPw(e.target.value)}
                className="input-editorial"
              />
            </div>
            <button
              type="button"
              onClick={() => {
                if (newPw.length < 12) {
                  onNotify("New password must be at least 12 characters.");
                  return;
                }
                if (newPw !== confirmPw) {
                  onNotify("New passwords do not match.");
                  return;
                }
                void apiFetch<{ message: string }>("/auth/change-password", {
                  method: "POST",
                  body: JSON.stringify({ current_password: currentPw, new_password: newPw }),
                })
                  .then((r) => {
                    setCurrentPw("");
                    setNewPw("");
                    setConfirmPw("");
                    onNotify(r.message);
                  })
                  .catch((err) => onNotify((err as Error).message));
              }}
              className="btn-secondary"
            >
              Update Password
            </button>
          </div>

          <div className="pt-4 border-t border-stone">
            <button
              onClick={() => {
                void apiFetch("/profile/biometric-data", { method: "DELETE" }).then(() => {
                  setHeightCm("");
                  setChestCm("");
                  setWaistCm("");
                  setHipCm("");
                  onNotify("Deleted all saved avatar and body measurement records.");
                });
              }}
              className="btn-secondary !border-red-300 !text-red-800 hover:!bg-red-50"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete My Avatar & Body Measurements
            </button>
          </div>
        </div>
      )}
    </section>
  );
};
