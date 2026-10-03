import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { usePlans } from "../api/billing.js";
import { useAuth } from "../context/AuthContext.jsx";
import { formatCurrency } from "../utils/format.js";
import ThemeToggle from "../components/ui/ThemeToggle.jsx";
import Icon from "../components/ui/Icon.jsx";

// Live construction site behind the hero — tower cranes over a building under
// scaffolding. Hotlinked from Unsplash (loads in the browser); the brand
// gradient sits on top for legibility, and the underlying colour still shows if
// the image ever fails to load. Landscape framing on purpose: the hero is wide,
// so a portrait shot would crop to a narrow centre slice. The dark scaffolded
// side sits on the left, under the heaviest part of the gradient, which is where
// the headline goes.
const HERO_IMAGE =
  "https://images.unsplash.com/photo-1599707254554-027aeb4deacd?auto=format&fit=crop&w=1920&q=80";

const FEATURES = [
  { icon: "document", title: "Bidding & contracts", desc: "Post bids, receive competitor-isolated proposals, and award contracts that spin up live projects." },
  { icon: "wallet", title: "Budgets & expenses", desc: "Plan budgets by category, track actual spend, and get alerts before you go over." },
  { icon: "users", title: "Workforce & attendance", desc: "Manage your roster, assign crews to projects, and capture daily attendance in seconds." },
  { icon: "cube", title: "Materials & stock", desc: "Track stock-in / stock-out movements and reorder before you run below threshold." },
  { icon: "badgeCheck", title: "Payment certificates", desc: "Engineer, consultant and finance approval flow, fully audited end to end." },
  { icon: "sparkles", title: "AI insights", desc: "Smart, plain-language recommendations on budget health, stock risk and workforce balance." },
];

const STEPS = [
  { n: "1", title: "Create your workspace", desc: "Sign up your organisation as a Client, Contractor or Consultant." },
  { n: "2", title: "Invite your team", desc: "Add teammates with the right roles — from site engineers to finance controllers." },
  { n: "3", title: "Run your projects", desc: "Bid, budget, build and bill — all in one secure, multi-tenant platform." },
];

const STATS = [
  { value: "3-in-1", label: "Client · Contractor · Consultant" },
  { value: "9", label: "Purpose-built roles" },
  { value: "ETB", label: "Native currency & reporting" },
  { value: "100%", label: "Audited approval trail" },
];

const WORKFLOW = [
  { icon: "megaphone", title: "Bid", desc: "Client posts scope, BOQ & deadline." },
  { icon: "trophy", title: "Award", desc: "Winning contractor + consultant linked." },
  { icon: "building", title: "Build", desc: "Tasks, progress & materials tracked live." },
  { icon: "search", title: "Certify", desc: "Consultant verifies measured work." },
  { icon: "card", title: "Pay", desc: "Finance releases audited payments." },
];

function Logo({ className = "" }) {
  return (
    <div className={`flex items-center gap-2 ${className}`}>
      <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand font-bold text-white">W</div>
      <span className="text-lg font-semibold">WCPMS</span>
    </div>
  );
}

// Fade/slide element into view on scroll (falls back to visible if unsupported).
function Reveal({ children, className = "", delay = 0 }) {
  const ref = useRef(null);
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setShown(true);
      return;
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setShown(true);
          io.disconnect();
        }
      },
      { threshold: 0.12 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <div
      ref={ref}
      style={{ transitionDelay: `${delay}ms` }}
      className={`transition-all duration-700 ease-out ${
        shown ? "translate-y-0 opacity-100" : "translate-y-6 opacity-0"
      } ${className}`}
    >
      {children}
    </div>
  );
}

export default function Landing() {
  const { user } = useAuth();
  const { data: plans } = usePlans();
  const planList = Array.isArray(plans) ? plans : [];
  const [navOpen, setNavOpen] = useState(false);

  return (
    <div className="min-h-screen scroll-smooth bg-white text-slate-800 dark:bg-slate-900 dark:text-slate-100">
      {/* Nav */}
      <header className="sticky top-0 z-30 border-b border-slate-200/70 bg-white/70 backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/70">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3.5 sm:px-6">
          <Logo />
          <nav className="flex items-center gap-2 sm:gap-4">
            <a href="#features" className="hidden text-sm font-medium text-slate-600 hover:text-brand sm:block dark:text-slate-300">Features</a>
            <a href="#workflow" className="hidden text-sm font-medium text-slate-600 hover:text-brand sm:block dark:text-slate-300">Workflow</a>
            <a href="#pricing" className="hidden text-sm font-medium text-slate-600 hover:text-brand sm:block dark:text-slate-300">Pricing</a>
            <ThemeToggle />
            {user ? (
              // Below `sm` the label would push the row past a 320px viewport, so
              // the CTA collapses to its icon.
              <Link to="/dashboard" className="btn-primary px-3 sm:px-4" aria-label="Go to dashboard">
                <Icon name="dashboard" className="h-4 w-4 sm:hidden" />
                <span className="hidden sm:inline">Go to dashboard</span>
              </Link>
            ) : (
              <>
                <Link to="/login" className="btn-ghost hidden sm:inline-flex">Sign in</Link>
                <Link to="/register" className="btn-primary px-3 sm:px-4">
                  <span className="sm:hidden">Start</span>
                  <span className="hidden sm:inline">Get started</span>
                </Link>
              </>
            )}
            {/* Phone-only disclosure for the links hidden above. */}
            <button
              type="button"
              onClick={() => setNavOpen((v) => !v)}
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 sm:hidden"
              aria-label={navOpen ? "Close menu" : "Open menu"}
              aria-expanded={navOpen}
              aria-controls="landing-mobile-nav"
            >
              <Icon name={navOpen ? "close" : "menu"} className="h-5 w-5" />
            </button>
          </nav>
        </div>

        {navOpen && (
          <div
            id="landing-mobile-nav"
            className="border-t border-slate-200/70 px-4 pb-4 pt-2 dark:border-slate-800 sm:hidden"
          >
            <a href="#features" onClick={() => setNavOpen(false)} className="block rounded-lg px-2 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">Features</a>
            <a href="#workflow" onClick={() => setNavOpen(false)} className="block rounded-lg px-2 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">Workflow</a>
            <a href="#pricing" onClick={() => setNavOpen(false)} className="block rounded-lg px-2 py-2.5 text-sm font-medium text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">Pricing</a>
            {user ? (
              <Link to="/dashboard" onClick={() => setNavOpen(false)} className="btn-primary mt-2 w-full">Go to dashboard</Link>
            ) : (
              <div className="mt-2 flex flex-col gap-2 border-t border-slate-200/70 pt-3 dark:border-slate-800">
                <Link to="/login" onClick={() => setNavOpen(false)} className="btn-ghost w-full">Sign in</Link>
                <Link to="/register" onClick={() => setNavOpen(false)} className="btn-primary w-full">Get started</Link>
              </div>
            )}
          </div>
        )}
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden bg-brand text-white">
        {/* base backdrop: local modern skyline — always renders, needs no network */}
        <img
          src="/hero-bg.svg"
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full object-cover"
        />
        {/* enhancement: a modern photo when the browser has internet; if it can't
            load this layer is simply transparent and the skyline above shows through */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-cover bg-center"
          style={{ backgroundImage: `url(${HERO_IMAGE})` }}
        />
        {/* brand tint — lighter than before so the image reads; text stays legible */}
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-brand-800/85 via-brand-800/60 to-brand-700/35" />
        {/* soft blobs */}
        <div className="pointer-events-none absolute -left-24 -top-24 h-72 w-72 rounded-full bg-gold/25 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 right-0 h-80 w-80 rounded-full bg-brand-100/15 blur-3xl" />

        <div className="relative mx-auto max-w-6xl px-6 py-24 lg:py-32">
          <Reveal className="max-w-3xl">
            <span className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-gold ring-1 ring-white/20">
              <span className="h-1.5 w-1.5 rounded-full bg-gold" />
              Construction project management, reimagined
            </span>
            <h1 className="mt-5 text-5xl font-bold leading-[1.05] tracking-tight [text-shadow:0_2px_18px_rgba(0,0,0,0.45)] sm:text-6xl lg:text-7xl">
              Build smarter.<br /><span className="text-gold">Deliver faster.</span>
            </h1>
            <p className="mt-6 max-w-xl text-xl leading-relaxed text-brand-100/95 [text-shadow:0_1px_10px_rgba(0,0,0,0.35)]">
              WCPMS unifies bidding, budgets, workforce, materials and payment certificates for
              clients, contractors and consultants — on one secure, multi-tenant platform.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={user ? "/dashboard" : "/register"}
                className="rounded-lg bg-gold px-5 py-3 text-sm font-semibold text-brand-800 shadow-lg shadow-black/10 transition hover:-translate-y-0.5 hover:bg-gold-600">
                {user ? "Open dashboard" : "Start for free"}
              </Link>
              <a href="#features"
                className="rounded-lg border border-white/30 px-5 py-3 text-sm font-semibold text-white transition hover:bg-white/10">
                Explore features
              </a>
            </div>
            <p className="mt-4 text-sm text-brand-100/70">Free plan available · No credit card required</p>
          </Reveal>
        </div>

        {/* Stat strip */}
        <div className="relative border-t border-white/10 bg-black/10">
          <div className="mx-auto grid max-w-6xl grid-cols-2 gap-6 px-6 py-8 sm:grid-cols-4">
            {STATS.map((s) => (
              <div key={s.label} className="text-center">
                <div className="text-2xl font-bold text-gold sm:text-3xl">{s.value}</div>
                <div className="mt-1 text-xs text-brand-100/80">{s.label}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-6xl px-6 py-20">
        <Reveal className="mx-auto max-w-2xl text-center">
          <h2 className="text-4xl font-bold">Everything your project needs</h2>
          <p className="mt-3 text-lg text-slate-500 dark:text-slate-400">From the first bid to the final payment certificate.</p>
        </Reveal>
        <div className="mt-12 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f, i) => (
            <Reveal key={f.title} delay={(i % 3) * 80}>
              <div className="card h-full border border-transparent transition hover:-translate-y-1 hover:border-brand/20 hover:shadow-lg">
                <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-brand-50 text-brand dark:bg-slate-700 dark:text-gold"><Icon name={f.icon} className="h-6 w-6" /></div>
                <h3 className="mt-4 text-lg font-semibold">{f.title}</h3>
                <p className="mt-1 text-base text-slate-500 dark:text-slate-400">{f.desc}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section className="bg-slate-50 dark:bg-slate-800/40">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <Reveal className="mx-auto max-w-2xl text-center">
            <h2 className="text-4xl font-bold">Up and running in minutes</h2>
            <p className="mt-3 text-lg text-slate-500 dark:text-slate-400">Three steps from sign-up to your first managed project.</p>
          </Reveal>
          <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-3">
            {STEPS.map((s, i) => (
              <Reveal key={s.n} delay={i * 100}>
                <div className="card h-full text-center">
                  <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-brand text-lg font-bold text-white">{s.n}</div>
                  <h3 className="mt-4 text-lg font-semibold">{s.title}</h3>
                  <p className="mt-1 text-base text-slate-500 dark:text-slate-400">{s.desc}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* Workflow */}
      <section id="workflow" className="mx-auto max-w-6xl px-6 py-20">
        <Reveal className="mx-auto max-w-2xl text-center">
          <h2 className="text-4xl font-bold">One workflow, three parties</h2>
          <p className="mt-3 text-lg text-slate-500 dark:text-slate-400">
            Bids and awarded projects are the only things that cross organisations — everything else stays isolated per tenant.
          </p>
        </Reveal>
        <div className="mt-12 grid grid-cols-1 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {WORKFLOW.map((w, i) => (
            <Reveal key={w.title} delay={i * 80}>
              <div className="relative card h-full text-center">
                <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-brand-50 text-brand dark:bg-slate-700 dark:text-gold"><Icon name={w.icon} className="h-6 w-6" /></div>
                <div className="text-xs font-semibold uppercase tracking-wide text-brand dark:text-gold">Step {i + 1}</div>
                <h3 className="mt-1 text-base font-semibold">{w.title}</h3>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{w.desc}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* Pricing */}
      <section id="pricing" className="bg-slate-50 dark:bg-slate-800/40">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <Reveal className="mx-auto max-w-2xl text-center">
            <h2 className="text-4xl font-bold">Simple, transparent pricing</h2>
            <p className="mt-3 text-lg text-slate-500 dark:text-slate-400">Start free and upgrade as your portfolio grows.</p>
          </Reveal>
          <div className="mt-12 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {planList.map((p, i) => (
              <Reveal key={p.id} delay={(i % 4) * 70}>
                <div className={`card flex h-full flex-col ${i === 2 ? "ring-2 ring-brand" : ""}`}>
                  {i === 2 && <div className="mb-2 inline-flex w-fit rounded-full bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand dark:bg-slate-700 dark:text-gold">Popular</div>}
                  <div className="text-lg font-semibold">{p.name}</div>
                  <div className="mt-1 text-3xl font-bold text-brand dark:text-gold">
                    {Number(p.price_monthly) === 0 ? "Free" : formatCurrency(p.price_monthly)}
                    {Number(p.price_monthly) > 0 && <span className="text-sm font-normal text-slate-400">/mo</span>}
                  </div>
                  <ul className="mt-4 flex-1 space-y-2 text-base text-slate-500 dark:text-slate-400">
                    <li className="flex items-center gap-2"><Icon name="check" className="h-4 w-4 shrink-0 text-status-healthy" strokeWidth={2.5} /> {p.max_projects == null ? "Unlimited" : p.max_projects} projects</li>
                    <li className="flex items-center gap-2"><Icon name="check" className="h-4 w-4 shrink-0 text-status-healthy" strokeWidth={2.5} /> {p.max_users == null ? "Unlimited" : p.max_users} users</li>
                    <li className="flex items-center gap-2"><Icon name="check" className="h-4 w-4 shrink-0 text-status-healthy" strokeWidth={2.5} /> {p.max_storage_mb == null ? "Unlimited" : `${(p.max_storage_mb / 1024).toFixed(0)} GB`} storage</li>
                  </ul>
                  <Link to="/register" className="btn-primary mt-5 w-full">Get started</Link>
                </div>
              </Reveal>
            ))}
            {planList.length === 0 && (
              <p className="col-span-full text-center text-sm text-slate-400">Loading plans…</p>
            )}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="relative overflow-hidden bg-gradient-to-br from-brand to-brand-800 text-white">
        <div className="relative mx-auto max-w-4xl px-6 py-16 text-center">
          <h2 className="text-4xl font-bold">Ready to deliver your next project on time and on budget?</h2>
          <p className="mt-3 text-brand-100/90">Join teams managing construction the modern way.</p>
          <Link to={user ? "/dashboard" : "/register"}
            className="mt-6 inline-flex rounded-lg bg-gold px-6 py-3 text-sm font-semibold text-brand-800 transition hover:-translate-y-0.5 hover:bg-gold-600">
            {user ? "Open dashboard" : "Create your free account"}
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 dark:border-slate-800">
        <div className="mx-auto grid max-w-6xl grid-cols-2 gap-8 px-6 py-12 sm:grid-cols-4">
          <div className="col-span-2 sm:col-span-1">
            <Logo />
            <p className="mt-3 max-w-xs text-sm text-slate-400">Build smarter. Deliver faster.</p>
          </div>
          <div>
            <div className="text-sm font-semibold">Product</div>
            <ul className="mt-3 space-y-2 text-sm text-slate-500 dark:text-slate-400">
              <li><a href="#features" className="hover:text-brand">Features</a></li>
              <li><a href="#workflow" className="hover:text-brand">Workflow</a></li>
              <li><a href="#pricing" className="hover:text-brand">Pricing</a></li>
            </ul>
          </div>
          <div>
            <div className="text-sm font-semibold">Account</div>
            <ul className="mt-3 space-y-2 text-sm text-slate-500 dark:text-slate-400">
              <li><Link to="/login" className="hover:text-brand">Sign in</Link></li>
              <li><Link to="/register" className="hover:text-brand">Get started</Link></li>
            </ul>
          </div>
          <div>
            <div className="text-sm font-semibold">Roles</div>
            <ul className="mt-3 space-y-2 text-sm text-slate-500 dark:text-slate-400">
              <li>Client / Owner</li>
              <li>Contractor</li>
              <li>Consultant</li>
            </ul>
          </div>
        </div>
        <div className="border-t border-slate-100 dark:border-slate-800">
          <div className="mx-auto max-w-6xl px-6 py-6 text-center text-sm text-slate-400">
            © {new Date().getFullYear()} WCPMS — Build smarter. Deliver faster.
          </div>
        </div>
      </footer>
    </div>
  );
}
