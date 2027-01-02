import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { usePlans } from "../api/billing.js";
import { useAuth } from "../context/AuthContext.jsx";
import ThemeToggle from "../components/ui/ThemeToggle.jsx";
import Icon from "../components/ui/Icon.jsx";
import { ROLES, isTenantAdmin } from "../utils/roles.js";
import "./Landing.css";

const LINKS = [
  { href: "#features", label: "The platform" },
  { href: "#teams", label: "For your team" },
  { href: "#workflow", label: "How it works" },
  { href: "#pricing", label: "Pricing" },
];
const FEATURES = [
  { icon: "document", title: "From proposal to project", description: "Publish bids, compare proposals and bring the right partners on board. Keep the details together from day one." },
  { icon: "wallet", title: "A clearer view of your budget", description: "Connect planned budgets with actual expenses. See where money goes and spot pressure before it becomes a problem." },
  { icon: "users", title: "Your people, in the right place", description: "Organise your workforce, assign crews and record attendance. Keep the office connected to the people on site." },
  { icon: "cube", title: "Materials that keep you moving", description: "Follow stock movements and low-stock alerts, so your team can plan ahead and keep the next stage moving." },
  { icon: "badgeCheck", title: "Payments with a clear path", description: "Move payment certificates through engineering, consultant and finance approvals with a record of every decision." },
  { icon: "sparkles", title: "Insights you can act on", description: "Find useful recommendations on spending, materials and workforce, with your project information in one place." },
];
const TEAMS = [
  { id: "client", title: "Clients", icon: "building", caption: "Set the direction", heading: "See the bigger picture. Stay in control.", points: ["Manage bids and appoint the right project partners.", "Follow project progress, budgets and spending.", "Keep your portfolio and approvals in one workspace."] },
  { id: "contractor", title: "Contractors", icon: "wrench", caption: "Bring the plan to life", heading: "Give your team more room to build.", points: ["Prepare proposals and manage awarded projects.", "Coordinate tasks, crews and materials on site.", "Track delivery and submit work for certification."] },
  { id: "consultant", title: "Consultants", icon: "badgeCheck", caption: "Keep the work on track", heading: "Review the work. Move it forward.", points: ["Stay connected to the projects you supervise.", "Review measured work and payment certificates.", "Make informed approvals with a shared project record."] },
];
const WORKFLOW = [
  { title: "Bid", description: "Define the scope and invite the right proposals." },
  { title: "Award", description: "Choose your contractor and bring your consultant on board." },
  { title: "Build", description: "Coordinate tasks, people and materials as work progresses." },
  { title: "Certify", description: "Review completed work through a clear approval process." },
  { title: "Pay", description: "Approve certificates and keep a record of each payment." },
];
const FAQS = [
  { question: "Can I start with a free plan?", answer: "Yes. Create an organisation to start on the Free plan. You can see the available limits above and choose a paid plan from Billing when your team needs more room." },
  { question: "Who is WCPMS designed for?", answer: "WCPMS supports construction clients and owners, contractors, and consultants. Each organisation has a workspace, with roles that give team members access to the tools they need." },
  { question: "Can different organisations work on one project?", answer: "Yes. The bidding and awarded-project workflow connects clients, contractors and consultants, so the right partners can collaborate while each organisation manages its own workspace." },
  { question: "How do I manage my subscription?", answer: "Open Billing in your workspace to view your current plan, monitor usage and choose a different plan. Paid plan changes are activated after the payment is verified." },
];

function Logo() {
  return <Link to="/" className="home-logo" aria-label="WCPMS home"><span className="home-logo-mark">w.</span><span>WCPMS</span></Link>;
}
function Eyebrow({ children }) {
  return <span className="home-eyebrow"><span className="home-eyebrow-dot" aria-hidden="true" />{children}</span>;
}
function storageLabel(megabytes) {
  if (megabytes == null) return "Unlimited storage";
  return megabytes >= 1024 ? `${Number((megabytes / 1024).toFixed(1))} GB storage` : `${megabytes} MB storage`;
}
function planPrice(plan) {
  const amount = Number(plan.price_monthly);
  if (amount === 0) return "Free";
  return new Intl.NumberFormat("en-ET", { style: "currency", currency: plan.currency || "ETB", maximumFractionDigits: Number.isInteger(amount) ? 0 : 2 }).format(amount);
}

export default function Landing() {
  const { user } = useAuth();
  const { data: plans, isLoading, isError, refetch } = usePlans();
  const [navOpen, setNavOpen] = useState(false);
  const [activeRole, setActiveRole] = useState("client");
  const menuButton = useRef(null);
  const roleButtons = useRef([]);
  const homePath = user?.role === ROLES.SUPER_ADMIN ? "/platform" : "/dashboard";
  const startPath = user ? homePath : "/register";
  const planPath = user
    ? (user.role === ROLES.SUPER_ADMIN ? "/platform" : isTenantAdmin(user) ? "/billing" : "/dashboard")
    : "/register";
  const planList = Array.isArray(plans) ? plans : [];

  useEffect(() => {
    const closeOnEscape = (event) => {
      if (event.key === "Escape" && navOpen) {
        setNavOpen(false);
        menuButton.current?.focus();
      }
    };
    const desktop = window.matchMedia("(min-width: 901px)");
    const closeOnDesktop = () => { if (desktop.matches) setNavOpen(false); };
    document.addEventListener("keydown", closeOnEscape);
    desktop.addEventListener("change", closeOnDesktop);
    return () => {
      document.removeEventListener("keydown", closeOnEscape);
      desktop.removeEventListener("change", closeOnDesktop);
    };
  }, [navOpen]);

  function moveRole(event, index) {
    let next;
    if (event.key === "ArrowRight") next = (index + 1) % TEAMS.length;
    else if (event.key === "ArrowLeft") next = (index - 1 + TEAMS.length) % TEAMS.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = TEAMS.length - 1;
    else return;
    event.preventDefault();
    setActiveRole(TEAMS[next].id);
    roleButtons.current[next]?.focus();
  }

  return (
    <div className="home-page">
      <header className="home-header">
        <div className="home-container home-nav">
          <Logo />
          <nav className="home-nav-links" aria-label="Main navigation">
            {LINKS.map((link) => <a key={link.href} href={link.href}>{link.label}</a>)}
          </nav>
          <div className="home-nav-actions">
            <ThemeToggle className="home-theme-toggle" />
            {!user && <Link to="/login" className="home-signin">Sign in</Link>}
            <Link to={startPath} className="home-btn home-btn-primary home-btn-small">{user ? "Open workspace" : "Get started"} <Icon name="arrowRight" className="h-3.5 w-3.5" /></Link>
            <button ref={menuButton} type="button" className="home-menu-toggle" aria-label={navOpen ? "Close menu" : "Open menu"} aria-expanded={navOpen} aria-controls="home-mobile-menu" onClick={() => setNavOpen((value) => !value)}>
              <Icon name={navOpen ? "close" : "menu"} />
            </button>
          </div>
        </div>
        {navOpen && <nav id="home-mobile-menu" className="home-mobile-menu" aria-label="Mobile navigation">
          {LINKS.map((link) => <a key={link.href} href={link.href} onClick={() => setNavOpen(false)}>{link.label}</a>)}
          {!user && <Link to="/login" onClick={() => setNavOpen(false)}>Sign in</Link>}
          <Link to={startPath} className="home-btn home-btn-primary" onClick={() => setNavOpen(false)}>{user ? "Open workspace" : "Get started"} <Icon name="arrowRight" className="h-4 w-4" /></Link>
        </nav>}
      </header>

      <main>
        <section className="home-hero home-container" aria-labelledby="home-title">
          <div className="home-hero-copy">
            <Eyebrow>Good projects start together</Eyebrow>
            <h1 id="home-title">Big plans.<br /> <em>Better built, together.</em></h1>
            <p className="home-hero-description">Bring your projects, people and budgets into one shared workspace. Less chasing updates. More moving things forward.</p>
            <div className="home-hero-actions">
              <Link to={startPath} className="home-btn home-btn-primary">{user ? "Open your workspace" : "Start your free workspace"} <Icon name="arrowRight" className="h-4 w-4" /></Link>
              <a href="#workflow" className="home-btn home-btn-secondary">See how it works <Icon name="arrowRight" className="h-4 w-4 rotate-90" /></a>
            </div>
            <p className="home-hero-note">Free plan available · No credit card required</p>
          </div>
          <div className="home-site-visual">
            <img src="/hero-active-site.jpg" alt="Construction teams working together at an active building site" fetchPriority="high" />
            <div className="home-photo-label"><span /> BUILT AROUND YOUR REAL WORLD</div>
            <div className="home-photo-caption">
              <span><Icon name="building" className="h-6 w-6" /></span>
              <div><strong>One shared view. From site to office.</strong><p>Your next milestone starts with a connected team.</p></div>
            </div>
          </div>
          <div className="home-audience">
            <p>For the people behind every great build.</p>
            <div className="home-audience-list">
              {TEAMS.map((team) => <span key={team.id}><Icon name={team.icon} className="h-[18px] w-[18px]" />{team.title}</span>)}
            </div>
          </div>
        </section>

        <section id="features" className="home-section home-container">
          <div className="home-section-heading">
            <div><Eyebrow>A little less complexity</Eyebrow><h2>Your whole project.<br />A lot less paperwork.</h2></div>
            <p>From the first proposal to the final payment, give every part of your project a place to come together.</p>
          </div>
          <div className="home-features">
            {FEATURES.map((feature, index) => <article className="home-feature" key={feature.title}>
              <div className="home-feature-top"><Icon name={feature.icon} className="h-6 w-6" /><span className="home-feature-number">0{index + 1}</span></div>
              <h3>{feature.title}</h3><p>{feature.description}</p>
            </article>)}
          </div>
        </section>

        <section id="teams" className="home-section home-teams">
          <div className="home-container home-team-layout">
            <div className="home-team-copy">
              <Eyebrow>Different roles. Shared direction.</Eyebrow>
              <h2>A workspace for<br />everyone on the project.</h2>
              <p>Give every partner the information they need, with a clear role in moving the project forward.</p>
              <div className="home-role-tabs" role="tablist" aria-label="Choose your construction role">
                {TEAMS.map((team, index) => <button ref={(element) => { roleButtons.current[index] = element; }} key={team.id} type="button" role="tab" id={`home-role-${team.id}`} aria-controls={`home-panel-${team.id}`} aria-selected={activeRole === team.id} tabIndex={activeRole === team.id ? 0 : -1} className="home-role-tab" onClick={() => setActiveRole(team.id)} onKeyDown={(event) => moveRole(event, index)}>{team.title}</button>)}
              </div>
              {TEAMS.map((team) => <div key={team.id} role="tabpanel" id={`home-panel-${team.id}`} aria-labelledby={`home-role-${team.id}`} hidden={activeRole !== team.id} tabIndex={0} className="home-role-panel">
                <h3>{team.heading}</h3>
                <ul>{team.points.map((point) => <li key={point}><Icon name="check" className="h-4 w-4" />{point}</li>)}</ul>
              </div>)}
            </div>
            <div className="home-team-board" aria-label="How the project partners work together">
              <div className="home-board-heading"><span><Icon name="folder" className="h-5 w-5" /></span><div><strong>One project. A connected team.</strong><p>Clear responsibilities at every stage.</p></div></div>
              <div className="home-board-people">
                {TEAMS.map((team, index) => <div key={team.id}>
                  {index > 0 && <div className="home-team-connector" aria-hidden="true" />}
                  <div className={`home-team-node ${activeRole === team.id ? "is-selected" : ""}`}>
                    <span><Icon name={team.icon} className="h-[18px] w-[18px]" /></span><div><strong>{team.title}</strong><small>{team.caption}</small></div>
                    {activeRole === team.id && <Icon name="arrowRight" className="h-4 w-4" />}
                  </div>
                </div>)}
              </div>
              <p className="home-board-footnote"><Icon name="badgeCheck" className="h-4 w-4" /> The right access. The same direction.</p>
            </div>
          </div>
        </section>

        <section id="workflow" className="home-section home-workflow">
          <div className="home-container">
            <div className="home-section-heading"><div><Eyebrow>One connected journey</Eyebrow><h2>From first bid<br />to final handover.</h2></div><p>A clear next step for every team. Keep the decisions, details and progress connected along the way.</p></div>
            <ol className="home-workflow-steps">
              {WORKFLOW.map((step, index) => <li key={step.title} className="home-workflow-step"><span>0{index + 1}</span><h3>{step.title}</h3><p>{step.description}</p></li>)}
            </ol>
          </div>
        </section>

        <section id="pricing" className="home-section home-container">
          <div className="home-pricing-head"><Eyebrow>Room for your next chapter</Eyebrow><h2>Start small.<br />Build something bigger.</h2><p>Choose the space your team needs today.<br />Your plan can grow alongside your projects.</p></div>
          {isLoading ? <div className="home-pricing-state" role="status">Loading available plans...</div> : isError ? <div className="home-pricing-state" role="alert"><p>We couldn't load the plans. Please try again.</p><button type="button" className="home-btn home-btn-secondary" onClick={() => refetch()}>Try again</button></div> : planList.length ? (
            <div className="home-plans">
              {planList.map((plan) => {
                const featured = plan.code === "professional";
                const free = Number(plan.price_monthly) === 0;
                return <article key={plan.id} className={`home-plan ${featured ? "is-featured" : ""}`}>
                  <div className="home-plan-tag">{featured ? "Room to grow" : free ? "A place to begin" : plan.code === "enterprise" ? "For bigger ambitions" : "Your next step"}</div>
                  <h3>{plan.name}</h3><div className="home-plan-price">{planPrice(plan)}</div><div className="home-plan-period">{free ? "Get your workspace started" : "per month"}</div>
                  <ul>
                    <li><Icon name="check" className="h-3.5 w-3.5" />{plan.max_projects == null ? "Unlimited" : plan.max_projects} projects</li>
                    <li><Icon name="check" className="h-3.5 w-3.5" />{plan.max_users == null ? "Unlimited" : plan.max_users} team members</li>
                    <li><Icon name="check" className="h-3.5 w-3.5" />{storageLabel(plan.max_storage_mb)}</li>
                  </ul>
                  <Link to={planPath} className={`home-btn ${featured ? "home-btn-primary" : "home-btn-secondary"}`}>{user ? "Manage your plan" : free ? "Start for free" : "Get started"} <Icon name="arrowRight" className="h-3.5 w-3.5" /></Link>
                </article>;
              })}
            </div>
          ) : <div className="home-pricing-state">Plans are not available right now. Please check back shortly.</div>}
        </section>

        <section className="home-section home-container home-faq" aria-labelledby="home-faq-title">
          <div><Eyebrow>A few helpful answers</Eyebrow><h2 id="home-faq-title">Before you<br />break ground.</h2></div>
          <div className="home-faq-list">{FAQS.map((faq) => <details key={faq.question}><summary>{faq.question}<Icon name="plus" className="h-[18px] w-[18px]" /></summary><p>{faq.answer}</p></details>)}</div>
        </section>

        <section className="home-container home-closing">
          <div><h2>Good things<br />are built together.</h2><p>Give your next project a better place to begin.</p></div>
          <Link to={startPath} className="home-btn home-btn-primary">{user ? "Open your workspace" : "Create your free workspace"} <Icon name="arrowRight" className="h-4 w-4" /></Link>
        </section>
      </main>

      <footer className="home-footer">
        <div className="home-container">
          <div className="home-footer-top"><div><Logo /><p>A little more connected. A lot more possible.</p></div><nav className="home-footer-links" aria-label="Footer navigation">{LINKS.map((link) => <a key={link.href} href={link.href}>{link.label}</a>)}<Link to={user ? homePath : "/login"}>{user ? "Your workspace" : "Sign in"}</Link></nav></div>
          <div className="home-footer-bottom"><span>© {new Date().getFullYear()} WCPMS. All rights reserved.</span><span>Built for clients, contractors and consultants.</span></div>
        </div>
      </footer>
    </div>
  );
}
