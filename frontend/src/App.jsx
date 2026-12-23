import { useEffect, useState } from "react";
import {
  Bell,
  Dumbbell,
  Droplets,
  Flame,
  Send,
  Utensils,
} from "lucide-react";

const API_BASE = import.meta.env.VITE_API_BASE || "https://fitguard.onrender.com";
const STORAGE_KEY = "fitguard_user_id";

// Strips emojis and safely renders **bold** markdown without raw asterisks
function FormattedText({ text }) {
  if (!text) return null;
  const cleaned = String(text)
    .replace(/[\p{Extended_Pictographic}\uFE0F]/gu, "")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
  const parts = cleaned.split(/(\*\*.*?\*\*)/g);
  return (
    <span className="whitespace-pre-line font-bold">
      {parts.map((part, i) =>
        part.startsWith("**") && part.endsWith("**") ? (
          <strong key={i} className="font-black">
            {part.slice(2, -2)}
          </strong>
        ) : (
          <span key={i}>{part}</span>
        )
      )}
    </span>
  );
}

function RecordMetric({ label, value, goal, unit, accentBg, icon: Icon, code }) {
  const pct = Math.min(100, Math.round((value / Math.max(goal, 1)) * 100));
  return (
    <div className="border-2 border-[#141413] bg-[#FAF6EE] p-5 shadow-[4px_4px_0px_#141413] transition-transform hover:-translate-y-0.5">
      <div className="mb-3 flex items-center justify-between border-b-2 border-[#141413]/15 pb-2">
        <span className="flex items-center gap-2 font-mono text-[11px] font-bold uppercase tracking-[0.18em] text-[#141413]">
          <Icon className="h-3.5 w-3.5 stroke-[2.5]" />
          {label}
        </span>
        <span className="border border-[#141413] bg-[#EAE2D3] px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-[#141413]">
          {code}
        </span>
      </div>

      <div className="mb-3 flex items-baseline justify-between gap-2">
        <div className="font-mono text-3xl font-black tracking-tight text-[#141413] tabular-nums">
          {value}
          <span className="ml-1 text-xs font-bold uppercase text-[#5C5952]">
            {unit}
          </span>
        </div>
        <div className="font-mono text-xs font-bold text-[#5C5952] tabular-nums">
          / {goal} {unit}
        </div>
      </div>

      {/* Vintage ruler-style progress bar */}
      <div className="h-3.5 w-full overflow-hidden border-2 border-[#141413] bg-[#E8E0D0]">
        <div
          className={`h-full transition-all duration-500 ${accentBg}`}
          style={{ width: `${pct}%` }}
        />
      </div>

      <div className="mt-2 flex items-center justify-between font-mono text-[11px] font-bold uppercase tracking-wider text-[#5C5952]">
        <span>DAILY RECORD</span>
        <span className="text-[#141413] tabular-nums">{pct}%</span>
      </div>
    </div>
  );
}

export default function App() {
  const [phone, setPhone] = useState(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) || "";
    } catch {
      return "";
    }
  });
  const [activePhone, setActivePhone] = useState(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) || "";
    } catch {
      return "";
    }
  });
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);
  const [chatHistory, setChatHistory] = useState([]);

  const fetchDashboard = async (targetPhone = activePhone) => {
    const cleanPhone = (targetPhone || "").trim();
    if (!cleanPhone) {
      setData(null);
      setError("");
      return;
    }

    setLoading(true);
    setError("");
    try {
      const res = await fetch(
        `${API_BASE}/api/dashboard?phone=${encodeURIComponent(cleanPhone)}`
      );
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      setData(json);
    } catch (err) {
      setError(`Backend error: ${err.message}. Is FastAPI running on port 8002?`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activePhone) {
      try {
        localStorage.setItem(STORAGE_KEY, activePhone);
      } catch {
        // ignore storage errors
      }
      fetchDashboard(activePhone);
    } else {
      setData(null);
    }
  }, [activePhone]);

  const handleLoadCard = () => {
    const trimmed = phone.trim();
    if (!trimmed) {
      setActivePhone("");
      try {
        localStorage.removeItem(STORAGE_KEY);
      } catch {
        // ignore storage errors
      }
      setData(null);
      setError("Enter your Telegram ID (e.g., telegram:123456789) from /start in the bot.");
      return;
    }
    setActivePhone(trimmed);
  };

  const toggleSetting = async (field, nextValue) => {
    if (!activePhone) {
      setError("Load your Telegram ID first to update reminder settings.");
      return;
    }
    try {
      const res = await fetch(
        `${API_BASE}/api/settings?phone=${encodeURIComponent(activePhone)}`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ [field]: nextValue }),
        }
      );
      if (!res.ok) throw new Error("Failed to update setting");
      const json = await res.json();
      setData((prev) => (prev ? { ...prev, user: json.user } : prev));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSendChat = async (e) => {
    e.preventDefault();
    const msg = chatInput.trim();
    if (!msg) return;

    if (!activePhone) {
      setError("Load your Telegram ID first before sending a log.");
      return;
    }

    setChatLoading(true);
    setChatHistory((prev) => [...prev, { role: "user", text: msg }]);
    setChatInput("");

    try {
      const res = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: activePhone, message: msg }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      setChatHistory((prev) => [
        ...prev,
        {
          role: "agent",
          intent: json.intent,
          action: json.action_summary,
          text: json.reply,
        },
      ]);
      await fetchDashboard(activePhone);
    } catch (err) {
      setChatHistory((prev) => [
        ...prev,
        { role: "agent", intent: "error", text: `Error: ${err.message}` },
      ]);
    } finally {
      setChatLoading(false);
    }
  };

  const user = data?.user;
  const totals = data?.totals || {
    calories: 0,
    protein: 0,
    carbs: 0,
    fat: 0,
    water_ml: 0,
  };
  const logs = data?.logs || [];
  const workouts = data?.workouts || [];

  return (
    <div
      className="min-h-screen bg-[#F4EFE6] p-4 text-[#141413] md:p-8"
      style={{
        backgroundImage: "radial-gradient(#14141312 1px, transparent 1px)",
        backgroundSize: "18px 18px",
      }}
    >
      <div className="mx-auto max-w-6xl space-y-6">
        {/* Masthead / Vintage Gym Ledger Header */}
        <header className="border-2 border-[#141413] bg-[#FAF6EE] p-5 shadow-[6px_6px_0px_#141413]">
          <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
            <div>
              <h1 className="text-4xl font-black uppercase leading-none tracking-[-0.04em] text-[#141413] md:text-5xl">
                FITGUARD <span className="text-[#9E2A2B]">RECORD</span>
              </h1>
              <p className="mt-1.5 font-mono text-xs font-medium uppercase tracking-wider text-[#5C5952]">
                Daily Training, Macro &amp; Hydration Logbook — Telegram Synced
              </p>
            </div>

            <div className="flex flex-col gap-1.5 sm:flex-row sm:items-center">
              <input
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleLoadCard()}
                className="border-2 border-[#141413] bg-[#F4EFE6] px-3 py-2 font-mono text-xs font-bold text-[#141413] placeholder:text-[#8A857B] focus:bg-white focus:outline-none sm:w-56"
                placeholder="telegram:YOUR_CHAT_ID"
              />
              <button
                onClick={handleLoadCard}
                className="cursor-pointer whitespace-nowrap border-2 border-[#141413] bg-[#141413] px-5 py-2 font-mono text-xs font-black uppercase tracking-[0.18em] text-[#FAF6EE] transition-colors hover:bg-[#9E2A2B]"
              >
                LOAD CARD
              </button>
            </div>
          </div>
        </header>

        {error && (
          <div className="border-2 border-[#9E2A2B] bg-[#FDECEC] p-3 font-mono text-xs font-bold text-[#9E2A2B]">
            [ERROR] {error}
          </div>
        )}

        {/* Daily Progress Cards */}
        <section className="grid gap-5 md:grid-cols-3">
          <RecordMetric
            label="Calories"
            code="KCAL"
            value={totals.calories}
            goal={user?.calorie_goal || 2200}
            unit="kcal"
            accentBg="bg-[#9E2A2B]"
            icon={Flame}
          />
          <RecordMetric
            label="Protein"
            code="PRO"
            value={totals.protein}
            goal={user?.protein_goal || 120}
            unit="g"
            accentBg="bg-[#141413]"
            icon={Utensils}
          />
          <RecordMetric
            label="Water"
            code="H2O"
            value={totals.water_ml}
            goal={user?.water_goal_ml || 3000}
            unit="ml"
            accentBg="bg-[#2B4C7E]"
            icon={Droplets}
          />
        </section>

        {/* Reminder Toggles + Dispatch Console */}
        <section className="grid gap-6 lg:grid-cols-3">
          {/* Controls */}
          <div className="space-y-4 border-2 border-[#141413] bg-[#FAF6EE] p-5 shadow-[4px_4px_0px_#141413]">
            <div className="flex items-center justify-between border-b-2 border-[#141413] pb-2.5">
              <h2 className="flex items-center gap-2 font-mono text-xs font-black uppercase tracking-[0.18em] text-[#141413]">
                <Bell className="h-4 w-4 stroke-[2.5] text-[#9E2A2B]" />
                DISPATCH ALERTS
              </h2>
              <span
                className={`h-2.5 w-2.5 rounded-full border border-[#141413] ${
                  activePhone ? "bg-[#2D6A4F]" : "bg-[#EAE2D3]"
                }`}
              />
            </div>

            <label className="flex cursor-pointer items-center justify-between border-2 border-[#141413] bg-[#F4EFE6] p-3.5 transition-colors hover:bg-[#EAE2D3]">
              <div>
                <p className="font-mono text-xs font-black uppercase tracking-wider text-[#141413]">
                  Water Reminders
                </p>
                <p className="mt-0.5 font-mono text-[11px] text-[#5C5952]">
                  Every 2h • 09:00–21:00 IST
                </p>
              </div>
              <input
                type="checkbox"
                checked={user?.water_reminders_enabled ?? true}
                onChange={(e) =>
                  toggleSetting("water_reminders_enabled", e.target.checked)
                }
                disabled={!activePhone}
                className="h-5 w-5 cursor-pointer accent-[#141413] disabled:opacity-40"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-between border-2 border-[#141413] bg-[#F4EFE6] p-3.5 transition-colors hover:bg-[#EAE2D3]">
              <div>
                <p className="font-mono text-xs font-black uppercase tracking-wider text-[#141413]">
                  Meal Check-Ins
                </p>
                <p className="mt-0.5 font-mono text-[11px] text-[#5C5952]">
                  Breakfast • Lunch • Dinner
                </p>
              </div>
              <input
                type="checkbox"
                checked={user?.food_reminders_enabled ?? true}
                onChange={(e) =>
                  toggleSetting("food_reminders_enabled", e.target.checked)
                }
                disabled={!activePhone}
                className="h-5 w-5 cursor-pointer accent-[#9E2A2B] disabled:opacity-40"
              />
            </label>

            <p className="border-t border-dashed border-[#141413]/30 pt-3 font-mono text-[10px] font-bold uppercase tracking-wider text-[#5C5952]">
              {!activePhone
                ? "STATUS: NO CARD LOADED"
                : loading
                ? "SYNCING LEDGER..."
                : "STATUS: SYNCED WITH BACKEND SCHEDULER"}
            </p>
          </div>

          {/* Live Agent Chat */}
          <div className="flex flex-col border-2 border-[#141413] bg-[#FAF6EE] p-5 shadow-[4px_4px_0px_#141413] lg:col-span-2">
            <div className="mb-3 flex items-center justify-between border-b-2 border-[#141413] pb-2.5">
              <h2 className="font-mono text-xs font-black uppercase tracking-[0.18em] text-[#141413]">
                COACH TERMINAL
              </h2>
              <span className="border border-[#141413] bg-[#141413] px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-widest text-[#FAF6EE]">
                {activePhone ? "LIVE" : "LOCKED"}
              </span>
            </div>

            <div className="mb-3 h-56 space-y-3 overflow-y-auto border-2 border-[#141413] bg-[#F4EFE6] p-3.5 font-mono text-xs font-bold">
              {chatHistory.map((m, idx) => (
                <div
                  key={idx}
                  className={`flex flex-col ${
                    m.role === "user" ? "items-end" : "items-start"
                  }`}
                >
                  <div
                    className={`max-w-[85%] border-2 border-[#141413] px-3.5 py-2.5 font-mono text-xs font-bold ${
                      m.role === "user"
                        ? "bg-[#141413] text-[#FAF6EE]"
                        : "bg-[#FAF6EE] text-[#141413] shadow-[2px_2px_0px_#141413]"
                    }`}
                  >
                    {m.intent && (
                      <div className="mb-1.5 inline-block border border-[#9E2A2B] bg-[#9E2A2B]/10 px-1.5 py-0.5 font-mono text-[9px] font-black uppercase tracking-[0.18em] text-[#9E2A2B]">
                        {m.intent}
                      </div>
                    )}
                    <div className="leading-relaxed">
                      <FormattedText text={m.text} />
                    </div>
                    {m.action && m.action !== "NOT_LOGGED_MISSING_DETAILS" && (
                      <p className="mt-2 border-t border-dashed border-[#141413]/25 pt-1.5 font-mono text-[10px] font-bold text-[#2D6A4F]">
                        {m.action}
                      </p>
                    )}
                  </div>
                </div>
              ))}
            </div>

            <form onSubmit={handleSendChat} className="flex gap-2">
              <input
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                disabled={!activePhone}
                placeholder={
                  activePhone
                    ? "LOG FOOD, WATER, OR WORKOUT SET..."
                    : "LOAD YOUR TELEGRAM ID TO START..."
                }
                className="flex-1 border-2 border-[#141413] bg-[#F4EFE6] px-3 py-2.5 font-mono text-xs font-bold text-[#141413] placeholder:text-[#8A857B] focus:bg-white focus:outline-none disabled:opacity-60"
              />
              <button
                disabled={chatLoading || !activePhone}
                className="flex cursor-pointer items-center gap-1.5 border-2 border-[#141413] bg-[#9E2A2B] px-5 py-2.5 font-mono text-xs font-black uppercase tracking-[0.16em] text-[#FAF6EE] transition-colors hover:bg-[#141413] disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                {chatLoading ? "..." : "LOG"}
              </button>
            </form>
          </div>
        </section>

        {/* Ledger Tables: Logs & Workouts */}
        <section className="grid gap-6 md:grid-cols-2">
          {/* Nutrition & Hydration Log */}
          <div className="border-2 border-[#141413] bg-[#FAF6EE] p-5 shadow-[4px_4px_0px_#141413]">
            <div className="mb-3 flex items-center justify-between border-b-2 border-[#141413] pb-2.5">
              <h2 className="flex items-center gap-2 font-mono text-xs font-black uppercase tracking-[0.18em] text-[#141413]">
                <Utensils className="h-4 w-4 stroke-[2.5] text-[#9E2A2B]" />
                NUTRITION &amp; H2O LEDGER
              </h2>
              <span className="font-mono text-[10px] font-bold uppercase text-[#5C5952] tabular-nums">
                {logs.length} {logs.length === 1 ? "ENTRY" : "ENTRIES"}
              </span>
            </div>

            <div className="divide-y-2 divide-[#141413]/15 font-mono text-xs">
              {logs.length === 0 ? (
                <p className="py-4 text-[#5C5952]">
                  {activePhone ? "No entries stamped today." : "Load a card to view entries."}
                </p>
              ) : (
                logs.map((log) => (
                  <div
                    key={log.id}
                    className="flex items-center justify-between gap-3 py-3"
                  >
                    <div>
                      <p className="font-bold text-[#141413]">{log.raw_text}</p>
                      <p className="mt-0.5 text-[10px] font-bold uppercase tracking-wider text-[#5C5952]">
                        {log.log_type === "water"
                          ? "HYDRATION"
                          : log.estimated
                          ? "ESTIMATED"
                          : "LOGGED"}
                      </p>
                    </div>
                    <div className="shrink-0 text-right font-black tabular-nums">
                      {log.log_type === "water" ? (
                        <span className="border border-[#2B4C7E] bg-[#2B4C7E]/10 px-2 py-0.5 text-[#2B4C7E]">
                          {log.water_ml} ML
                        </span>
                      ) : (
                        <span className="border border-[#141413] bg-[#EAE2D3] px-2 py-0.5 text-[#141413]">
                          {log.calories} KCAL • {log.protein}G P
                        </span>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Iron / Training Log */}
          <div className="border-2 border-[#141413] bg-[#FAF6EE] p-5 shadow-[4px_4px_0px_#141413]">
            <div className="mb-3 flex items-center justify-between border-b-2 border-[#141413] pb-2.5">
              <h2 className="flex items-center gap-2 font-mono text-xs font-black uppercase tracking-[0.18em] text-[#141413]">
                <Dumbbell className="h-4 w-4 stroke-[2.5] text-[#141413]" />
                IRON &amp; TRAINING LOG
              </h2>
              <span className="font-mono text-[10px] font-bold uppercase text-[#5C5952] tabular-nums">
                {workouts.length} {workouts.length === 1 ? "ENTRY" : "ENTRIES"}
              </span>
            </div>

            <div className="divide-y-2 divide-[#141413]/15 font-mono text-xs">
              {workouts.length === 0 ? (
                <p className="py-4 text-[#5C5952]">
                  {activePhone ? "No lifts recorded today." : "Load a card to view lifts."}
                </p>
              ) : (
                workouts.map((w) => (
                  <div
                    key={w.id}
                    className="flex items-center justify-between gap-3 py-3"
                  >
                    <p className="font-bold uppercase text-[#141413]">
                      {w.exercise}
                    </p>
                    <span className="shrink-0 border border-[#141413] bg-[#141413] px-2 py-0.5 font-black text-[#FAF6EE] tabular-nums">
                      {w.sets === 1 && w.reps === 1 && Number(w.weight_kg) === 0
                        ? "CARDIO / ACTIVITY"
                        : Number(w.weight_kg) === 0
                        ? `${w.sets}×${w.reps} BW`
                        : `${w.sets}×${w.reps} @ ${w.weight_kg} KG`}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}