import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { motion, useInView } from "framer-motion";
import {
  ArrowRight, ShieldCheck, Gauge, TrendingUp,
  HeartPulse, DollarSign, Wrench, Activity,
  FileImage, FileCode2, Workflow, Check, Github,
  Slack, Brain, Server, Star, Menu, Plus, Minus,
  Zap, Users, BarChart3, MessageSquare,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import { SeoMeta } from "@/components/SeoMeta";
import { Logo } from "@/components/Logo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { AGENTS } from "@/lib/mock-data";

const ICONS: Record<string, React.ComponentType<{ className?: string; style?: React.CSSProperties }>> = {
  TrendingUp, ShieldCheck, HeartPulse, Gauge, DollarSign, Wrench, Activity,
};

const AGENT_SCORES = [82, 74, 91, 67, 88, 79, 85];

const TESTIMONIALS = [
  {
    name: "Staff Engineer",
    role: "Series-B developer-tools startup",
    avatar: "SE",
    quote: "ArchMind caught a caching misconfiguration that would've cost us thousands a month. The scalability agent spotted it in 30 seconds.",
  },
  {
    name: "Principal Architect",
    role: "Cloud infrastructure team",
    avatar: "PA",
    quote: "We run ArchMind on every RFC now. It's like having 7 senior engineers review your diagram before anyone sees a PR.",
  },
  {
    name: "Platform CTO",
    role: "Regulated fintech",
    avatar: "CT",
    quote: "It runs on local models via Ollama, so we use it without sending any data to third parties. Compliance sign-off was trivial.",
  },
];

const FAQS = [
  { q: "How do the agents work?", a: "Each agent is a specialized LLM prompt tuned to a specific architectural concern — scalability, security, reliability, performance, cost, maintainability, and observability. They analyze your diagram in parallel, debate findings, and synthesize into actionable recommendations." },
  { q: "Do I need to pay for LLM API costs?", a: "No. ArchMind supports free and open-source LLM providers. Run locally with Ollama, use Groq's free tier, or bring your own OpenAI-compatible endpoint. No credit card required." },
  { q: "What diagram formats are supported?", a: "Mermaid, PlantUML, Draw.io, Excalidraw, Lucidchart, Figma exports, PNG/JPG screenshots, and PDFs. We parse the structure and rebuild an interactive graph you can explore." },
  { q: "Can I self-host ArchMind?", a: "Yes. The entire stack is open-source friendly. Run the FastAPI backend + React frontend anywhere. Set OLLAMA_BASE_URL for fully offline operation." },
  { q: "How accurate are the agent findings?", a: "Accuracy depends on the LLM provider. Local models provide solid general analysis. Cloud models offer deeper reasoning. All findings include specific, actionable recommendations — not generic advice." },
  { q: "What about team collaboration?", a: "Workspaces, role-based access, compare mode, and shared report links are included. Export findings as PDF, Markdown, or JSON for your RFCs." },
];

const GITHUB_URL = "https://github.com/KunjShah95/archmind-ai";

// ── Animated counter hook ───────────────────────────────────────────────
function useCountUp(target: number, duration = 1200, start = false) {
  const [val, setVal] = useState(0);
  useEffect(() => {
    if (!start) return;
    let startTime: number | null = null;
    const tick = (ts: number) => {
      if (!startTime) startTime = ts;
      const prog = Math.min((ts - startTime) / duration, 1);
      const ease = 1 - Math.pow(1 - prog, 3);
      setVal(Math.round(ease * target));
      if (prog < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }, [target, duration, start]);
  return val;
}

// ── Blueprint grid background ───────────────────────────────────────────
function BlueprintGrid({ className = "" }: { className?: string }) {
  return (
    <div
      className={`absolute inset-0 pointer-events-none ${className}`}
      style={{
        backgroundImage: `
          linear-gradient(hsl(var(--foreground) / 0.05) 1px, transparent 1px),
          linear-gradient(90deg, hsl(var(--foreground) / 0.05) 1px, transparent 1px),
          radial-gradient(hsl(var(--foreground) / 0.1) 1px, transparent 1px)
        `,
        backgroundSize: "80px 80px, 80px 80px, 20px 20px",
      }}
    />
  );
}

// ── Main page ───────────────────────────────────────────────────────────
export default function Landing() {
  return (
    <div className="min-h-screen bg-background text-foreground overflow-x-hidden" style={{ fontFamily: "'Inter', sans-serif" }}>
      <SeoMeta />
      <SiteHeader />
      <Hero />
      <LogoCloud />
      <AgentsSection />
      <HowItWorks />
      <FeaturesSection />
      <Testimonials />
      <FAQ />
      <FinalCTA />
      <SiteFooter />
    </div>
  );
}

// ── Header ──────────────────────────────────────────────────────────────
function SiteHeader() {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const fn = () => setScrolled(window.scrollY > 24);
    window.addEventListener("scroll", fn, { passive: true });
    return () => window.removeEventListener("scroll", fn);
  }, []);

  return (
    <header
      className="sticky top-0 z-40 transition-all duration-300"
      style={{
        background: scrolled ? "hsl(var(--background) / 0.72)" : "hsl(var(--background) / 0.4)",
        backdropFilter: "blur(16px)",
        WebkitBackdropFilter: "blur(16px)",
        borderBottom: "1px solid hsl(var(--border) / 0.7)",
      }}
    >
      <div className="max-w-7xl mx-auto flex h-14 items-center px-4 md:px-8">
        <Logo />

        <nav className="hidden md:flex items-center gap-8 ml-10 text-sm">
          {[
            { label: "Agents", href: "#agents" },
            { label: "How it works", href: "#workflow" },
            { label: "Features", href: "#features" },
            { label: "Pricing", to: "/pricing" },
          ].map((item) =>
            item.to ? (
              <Link key={item.label} to={item.to}
                className="font-medium text-muted-foreground hover:text-foreground transition-colors"
              >{item.label}</Link>
            ) : (
              <a key={item.label} href={item.href}
                className="font-medium text-muted-foreground hover:text-foreground transition-colors"
              >{item.label}</a>
            )
          )}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          <ThemeToggle />
          <Link to="/login" className="hidden sm:block text-sm font-medium text-muted-foreground hover:text-foreground transition-colors">Sign in</Link>
          <Link to="/signup">
            <button
              className="btn-glow inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold text-white transition-all hover:brightness-110 hover:-translate-y-px"
            >
              Get started <ArrowRight className="h-3.5 w-3.5" />
            </button>
          </Link>
          <Sheet>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" className="md:hidden h-9 w-9" aria-label="Open menu">
                <Menu className="h-5 w-5" />
              </Button>
            </SheetTrigger>
            <SheetContent side="right" className="w-72 bg-background border-border">
              <nav className="mt-8 flex flex-col gap-1 text-sm">
                {["#agents:Agents", "#workflow:How it works", "#features:Features"].map((s) => {
                  const [href, label] = s.split(":");
                  return <a key={href} href={href} className="rounded-md px-3 py-2.5 font-medium text-muted-foreground hover:text-foreground hover:bg-muted">{label}</a>;
                })}
                <Link to="/pricing" className="rounded-md px-3 py-2.5 font-medium text-muted-foreground hover:text-foreground hover:bg-muted">Pricing</Link>
              </nav>
              <div className="mt-6 flex flex-col gap-2 border-t border-border pt-6">
                <Link to="/login"><Button variant="outline" className="w-full">Sign in</Button></Link>
                <Link to="/signup">
                  <button className="w-full rounded-md py-2 text-sm font-semibold" style={{ background: "hsl(var(--foreground))", color: "hsl(var(--background))" }}>Get started</button>
                </Link>
              </div>
            </SheetContent>
          </Sheet>
        </div>
      </div>
    </header>
  );
}

// ── Hero ────────────────────────────────────────────────────────────────
function Hero() {
  const [started, setStarted] = useState(false);
  const [agentsDone, setAgentsDone] = useState(0);
  const overallScore = useCountUp(81, 1400, started);

  useEffect(() => {
    const t = setTimeout(() => setStarted(true), 600);
    return () => clearTimeout(t);
  }, []);

  useEffect(() => {
    if (!started) return;
    const intervals = AGENTS.map((_, i) =>
      setTimeout(() => setAgentsDone((d) => Math.max(d, i + 1)), 300 + i * 220)
    );
    return () => intervals.forEach(clearTimeout);
  }, [started]);

  return (
    <section
      className="relative overflow-hidden"
      style={{ background: "hsl(var(--background))", color: "hsl(var(--foreground))", minHeight: "92vh" }}
    >
      <BlueprintGrid />

      {/* Radial coral glow — subtle */}
      <div className="absolute pointer-events-none glow-spot left-1/2 -translate-x-1/2 -top-48 w-[900px] max-w-full h-[520px]" />

      <div className="relative max-w-7xl mx-auto px-4 md:px-8 pt-20 pb-24 md:pt-28 md:pb-32">
        <div className="flex flex-col items-center gap-20 text-center">

          {/* Left */}
          <motion.div
            initial={{ opacity: 0, y: 28 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
          >
            {/* Badge */}
            <div
              className="inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-medium mb-8 select-none text-muted-foreground"
              style={{ background: "hsl(var(--foreground) / 0.04)", border: "1px solid hsl(var(--border))" }}
            >
              <span className="h-1.5 w-1.5 rounded-full" style={{ background: "hsl(var(--primary))", display: "inline-block", animation: "pulse 2s ease-in-out infinite" }} />
              Seven specialized AI agents · Live
            </div>

            {/* Headline — very large, character-tight */}
            <h1
              className="font-display leading-[1.02] mx-auto max-w-4xl"
              style={{ fontSize: "clamp(2.6rem, 6.6vw, 5.4rem)", fontWeight: 700, letterSpacing: "-0.045em" }}
            >
              The AI staff architect
              <br />
              <span className="gradient-text">your team never had.</span>
            </h1>

            <p className="mt-7 text-lg leading-relaxed mx-auto text-muted-foreground" style={{ maxWidth: "54ch" }}>
              Upload any architecture diagram. Get expert analysis across scalability, security,
              reliability, cost, and more — in under 3 minutes.
            </p>

            {/* CTAs */}
            <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
              <Link to="/signup">
                <button
                  className="btn-glow inline-flex items-center gap-2 rounded-xl px-7 py-3.5 text-sm font-semibold text-white transition-all hover:brightness-110 hover:-translate-y-0.5"
                >
                  Start building free <ArrowRight className="h-4 w-4" />
                </button>
              </Link>
              <Link to="/generate">
                <button
                  className="inline-flex items-center gap-2 rounded-xl px-7 py-3.5 text-sm font-semibold transition-all border border-border bg-foreground/[0.03] text-foreground/85 hover:bg-foreground/[0.07] hover:border-primary/40"
                >
                  Generate architecture
                </button>
              </Link>
            </div>

            {/* Trust signals */}
            <div className="mt-9 flex flex-wrap items-center justify-center gap-6 text-xs" style={{ color: "hsl(var(--muted-foreground))" }}>
              {["No credit card", "SOC 2 ready", "Self-host available"].map((t) => (
                <span key={t} className="flex items-center gap-1.5">
                  <Check className="h-3.5 w-3.5" style={{ color: "hsl(155 60% 44%)" }} />
                  {t}
                </span>
              ))}
            </div>
          </motion.div>

          {/* Right — live analysis panel */}
          <motion.div
            initial={{ opacity: 0, y: 36, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={{ duration: 0.7, delay: 0.2, ease: [0.16, 1, 0.3, 1] }}
            className="w-full max-w-3xl text-left"
          >
            <div className="moving-border" style={{ boxShadow: "0 40px 120px hsl(var(--primary) / 0.12), 0 30px 80px hsl(0 0% 0% / 0.5)" }}>
            <div
              className="moving-border-inner overflow-hidden"
              style={{ background: "hsl(var(--card))" }}
            >
              {/* Window chrome */}
              <div
                className="flex items-center gap-2 px-4 py-3 select-none"
                style={{ background: "hsl(var(--card))", borderBottom: "1px solid hsl(var(--border))" }}
              >
                <div className="h-2.5 w-2.5 rounded-full" style={{ background: "hsl(0 72% 52%)" }} />
                <div className="h-2.5 w-2.5 rounded-full" style={{ background: "hsl(36 90% 52%)" }} />
                <div className="h-2.5 w-2.5 rounded-full" style={{ background: "hsl(155 60% 38%)" }} />
                <div className="ml-3 text-[11px] font-mono" style={{ color: "hsl(var(--muted-foreground))" }}>
                  archmind.ai/analyses/checkout-v3
                </div>
              </div>

              {/* Score header */}
              <div
                className="flex items-center justify-between px-5 py-4"
                style={{ borderBottom: "1px solid hsl(var(--border))" }}
              >
                <div>
                  <div className="text-[10px] font-mono uppercase tracking-widest mb-0.5" style={{ color: "hsl(var(--muted-foreground))" }}>
                    Overall Score
                  </div>
                  <div
                    className="font-display font-semibold tabular-nums"
                    style={{ fontSize: "2.8rem", lineHeight: 1, color: overallScore >= 80 ? "hsl(155 60% 50%)" : "hsl(36 90% 52%)" }}
                  >
                    {String(overallScore).padStart(2, "0")}
                    <span style={{ fontSize: "1rem", color: "hsl(var(--muted-foreground))", fontWeight: 400 }}>/100</span>
                  </div>
                </div>
                <div
                  className="rounded-lg px-3 py-2 text-center"
                  style={{ background: "hsl(var(--primary) / 0.1)", border: "1px solid hsl(var(--primary) / 0.2)" }}
                >
                  <div className="text-[10px] font-mono uppercase tracking-wider mb-0.5" style={{ color: "hsl(var(--primary))" }}>Agents</div>
                  <div className="font-display font-semibold text-xl" style={{ color: "hsl(var(--primary))" }}>
                    {agentsDone}<span style={{ fontSize: "0.7em", color: "hsl(var(--muted-foreground))" }}>/7</span>
                  </div>
                </div>
              </div>

              {/* Agent list */}
              <div className="p-4 space-y-2">
                {AGENTS.map((a, i) => {
                  const Icon = ICONS[a.icon];
                  const done = i < agentsDone;
                  const score = AGENT_SCORES[i];
                  return (
                    <motion.div
                      key={a.key}
                      initial={{ opacity: 0, x: 8 }}
                      animate={{ opacity: done || i === agentsDone ? 1 : 0.35, x: 0 }}
                      transition={{ duration: 0.3, delay: i * 0.05 }}
                      className="flex items-center gap-3 rounded-lg px-3 py-2.5"
                      style={{
                        background: i === agentsDone && !done ? "hsl(var(--primary) / 0.08)" : "hsl(var(--card))",
                        border: `1px solid ${i === agentsDone && !done ? "hsl(var(--primary) / 0.2)" : "hsl(var(--border))"}`,
                        transition: "all 0.25s ease",
                      }}
                    >
                      <div
                        className="h-6 w-6 rounded flex-shrink-0 grid place-items-center"
                        style={{ background: "hsl(var(--primary) / 0.15)" }}
                      >
                        {Icon && <Icon className="h-3 w-3" style={{ color: "hsl(var(--primary))" }} />}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="text-[11px] font-semibold truncate" style={{ color: "hsl(var(--foreground) / 0.85)" }}>
                          {a.name.replace(" Agent", "")}
                        </div>
                      </div>
                      <div className="flex-shrink-0 w-14 text-right">
                        {done ? (
                          <span
                            className="font-mono font-semibold text-sm tabular-nums"
                            style={{ color: score >= 80 ? "hsl(155 60% 50%)" : score >= 65 ? "hsl(36 90% 52%)" : "hsl(0 72% 56%)" }}
                          >
                            {score}
                          </span>
                        ) : i === agentsDone ? (
                          <span className="text-[10px] font-mono" style={{ color: "hsl(var(--primary))", animation: "pulse 1.5s ease-in-out infinite" }}>
                            running…
                          </span>
                        ) : (
                          <span className="text-[10px] font-mono" style={{ color: "hsl(var(--muted-foreground))" }}>queued</span>
                        )}
                      </div>
                    </motion.div>
                  );
                })}
              </div>

              {/* Mini diagram */}
              <div className="px-4 pb-4">
                <div
                  className="rounded-lg overflow-hidden"
                  style={{ background: "hsl(var(--card))", border: "1px solid hsl(var(--border))" }}
                >
                  <div className="px-3 py-2 text-[10px] font-mono uppercase tracking-wider" style={{ color: "hsl(var(--muted-foreground))", borderBottom: "1px solid hsl(var(--border))" }}>
                    Architecture Diagram
                  </div>
                  <HeroDiagram />
                </div>
              </div>
            </div>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}

function HeroDiagram() {
  const nodes = [
    { x: 8, y: 10, w: 72, label: "Client" },
    { x: 110, y: 10, w: 72, label: "CDN" },
    { x: 212, y: 10, w: 88, label: "API GW" },
    { x: 110, y: 90, w: 72, label: "Auth" },
    { x: 212, y: 90, w: 88, label: "Orders" },
    { x: 320, y: 90, w: 72, label: "Workers" },
    { x: 212, y: 170, w: 88, label: "Postgres" },
    { x: 320, y: 170, w: 72, label: "Redis" },
  ];
  const edges: [number, number][] = [[0,1],[1,2],[2,3],[2,4],[4,5],[4,6],[5,7],[4,7]];
  return (
    <svg viewBox="0 0 420 210" className="w-full h-auto" style={{ display: "block" }}>
      {edges.map(([a, b], i) => {
        const A = nodes[a], B = nodes[b];
        const ax = A.x + A.w / 2, ay = A.y + 18;
        const bx = B.x + B.w / 2, by = B.y + 18;
        return (
          <path key={i} d={`M ${ax} ${ay} C ${ax} ${(ay+by)/2}, ${bx} ${(ay+by)/2}, ${bx} ${by}`}
            stroke="hsl(var(--border))" strokeWidth="1.2" fill="none" strokeDasharray="3 3" />
        );
      })}
      {nodes.map((n, i) => (
        <g key={i}>
          <rect x={n.x} y={n.y} width={n.w} height={36} rx={4}
            fill="hsl(var(--card))"
            stroke={i === 4 ? "hsl(0 72% 52%)" : "hsl(var(--border))"}
            strokeWidth={i === 4 ? 1.5 : 1}
          />
          <text x={n.x + n.w/2} y={n.y + 22} textAnchor="middle"
            fill="hsl(var(--muted-foreground))" fontSize="9.5" fontFamily="Inter, sans-serif" fontWeight="600">
            {n.label}
          </text>
        </g>
      ))}
      <circle cx={300} cy={90} r={4} fill="hsl(0 72% 52%)">
        <animate attributeName="r" values="4;7;4" dur="2.2s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="1;0.5;1" dur="2.2s" repeatCount="indefinite"/>
      </circle>
    </svg>
  );
}

// ── Shared helpers ──────────────────────────────────────────────────────
function useSpotlight() {
  return (e: React.MouseEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
  };
}

function SectionHead({ eyebrow, children, aside, className = "mb-14" }: { eyebrow: string; children: React.ReactNode; aside?: React.ReactNode; className?: string }) {
  return (
    <div className={className}>
      <div className="text-[11px] font-semibold uppercase tracking-[0.18em] mb-4 text-primary">{eyebrow}</div>
      <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-6">
        <h2 className="font-display font-bold tracking-tight text-balance" style={{ fontSize: "clamp(2rem, 4.8vw, 3.5rem)", lineHeight: 1.05 }}>
          {children}
        </h2>
        {aside && <p className="text-base max-w-sm leading-relaxed text-muted-foreground">{aside}</p>}
      </div>
    </div>
  );
}

// ── Logo cloud ──────────────────────────────────────────────────────────
function LogoCloud() {
  return (
    <section className="border-y border-border bg-background">
      <div className="max-w-7xl mx-auto py-10 px-4 md:px-8 flex flex-wrap items-center justify-center gap-x-12 gap-y-4">
        <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
          Trusted at engineering teams inside
        </span>
        {["Linear", "Vercel", "Stripe", "Notion", "Datadog", "Snowflake", "Figma"].map((n) => (
          <span key={n} className="text-sm font-bold select-none text-muted-foreground/70 tracking-wide">{n}</span>
        ))}
      </div>
    </section>
  );
}

// ── Agents Section ──────────────────────────────────────────────────────
function AgentsSection() {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-100px" });
  const onMove = useSpotlight();

  return (
    <section id="agents" ref={ref} className="relative overflow-hidden bg-background">
      <div className="pointer-events-none absolute -top-40 left-1/2 -translate-x-1/2 h-72 w-[700px] max-w-full glow-spot opacity-30" />
      <div className="relative max-w-7xl mx-auto px-4 md:px-8 py-28">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.55 }}>
          <SectionHead
            eyebrow="The intelligence layer"
            className="mb-14"
            aside="Each agent is a domain expert. They run in parallel, debate findings, and synthesize a single actionable report."
          >
            Seven agents.{" "}
            <span className="gradient-text">One verdict.</span>
          </SectionHead>
        </motion.div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {AGENTS.map((a, idx) => {
            const Icon = ICONS[a.icon];
            const score = AGENT_SCORES[idx];
            const tone = score >= 80 ? "bg-success text-success" : score >= 65 ? "bg-warning text-warning" : "bg-danger text-danger";
            return (
              <motion.div
                key={a.key}
                initial={{ opacity: 0, y: 20 }}
                animate={inView ? { opacity: 1, y: 0 } : {}}
                transition={{ duration: 0.4, delay: idx * 0.07 }}
                onMouseMove={onMove}
                className="spotlight hover-lift relative rounded-2xl border border-border bg-card p-5"
              >
                <div className="absolute top-4 right-5 font-display font-bold select-none pointer-events-none text-foreground/[0.06] text-5xl leading-none">
                  {String(idx + 1).padStart(2, "0")}
                </div>
                <div className="h-9 w-9 rounded-lg grid place-items-center mb-4 border border-primary/20 bg-primary/10">
                  {Icon && <Icon className="h-4 w-4 text-primary" />}
                </div>
                <div className="font-semibold text-sm mb-1.5">{a.name.replace(" Agent", "")}</div>
                <p className="text-xs leading-relaxed text-muted-foreground">{a.description}</p>
                <div className="mt-4 flex items-center gap-2">
                  <div className="h-1 flex-1 rounded-full overflow-hidden bg-secondary">
                    <div className={`h-full rounded-full ${tone.split(" ")[0]}`} style={{ width: `${score}%` }} />
                  </div>
                  <span className={`text-[10px] font-mono font-semibold tabular-nums ${tone.split(" ")[1]}`}>{score}</span>
                </div>
              </motion.div>
            );
          })}

          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={inView ? { opacity: 1, y: 0 } : {}}
            transition={{ duration: 0.4, delay: 0.56 }}
            className="moving-border"
            style={{ borderRadius: "1rem" }}
          >
            <div className="moving-border-inner p-5 flex flex-col justify-between h-full" style={{ borderRadius: "calc(1rem - 1px)" }}>
              <div>
                <div className="font-display text-3xl font-bold mb-2 leading-tight">Ready to review?</div>
                <p className="text-sm leading-relaxed text-muted-foreground">Upload your first diagram. No credit card needed.</p>
              </div>
              <Link to="/signup" className="mt-6 inline-block">
                <button className="btn-glow inline-flex items-center gap-1.5 rounded-lg px-5 py-2.5 text-sm font-semibold text-white">
                  Start free <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </Link>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}

// ── How It Works ────────────────────────────────────────────────────────
function HowItWorks() {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });

  const steps = [
    { n: "01", title: "Upload", desc: "Drop a diagram, paste a Mermaid snippet, or generate one from a text prompt.", icon: FileCode2 },
    { n: "02", title: "Analyze", desc: "Seven AI agents review your architecture in parallel against industry benchmarks.", icon: Activity },
    { n: "03", title: "Act", desc: "Download a report, chat with findings, or compare against a previous version.", icon: BarChart3 },
  ];

  return (
    <section id="workflow" ref={ref} className="border-t border-border bg-muted/40">
      <div className="max-w-7xl mx-auto px-4 md:px-8 py-28">
        <motion.div initial={{ opacity: 0, y: 16 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.5 }}>
          <SectionHead eyebrow="How it works" className="mb-14">
            From diagram to insight.<br />Three steps.
          </SectionHead>
        </motion.div>

        <div className="relative grid md:grid-cols-3 gap-4">
          {steps.map((s, i) => (
            <motion.div
              key={s.n}
              initial={{ opacity: 0, y: 20 }}
              animate={inView ? { opacity: 1, y: 0 } : {}}
              transition={{ duration: 0.45, delay: i * 0.12 }}
              className="relative rounded-2xl border border-border bg-card p-7"
            >
              <div className="flex items-center justify-between mb-6">
                <div className="h-10 w-10 rounded-xl grid place-items-center border border-primary/25 bg-primary/10 relative z-10">
                  <s.icon className="h-5 w-5 text-primary" />
                </div>
                <div className="font-display font-bold select-none text-5xl leading-none text-foreground/[0.07]">{s.n}</div>
              </div>
              <div className="font-display text-xl font-bold mb-2">{s.title}</div>
              <p className="text-sm text-muted-foreground leading-relaxed">{s.desc}</p>
            </motion.div>
          ))}
        </div>

        <div className="mt-16">
          <div className="text-[11px] font-semibold text-muted-foreground mb-5 uppercase tracking-[0.18em]">Supported formats</div>
          <div className="flex flex-wrap gap-2">
            {["PNG / JPG", "PDF", "Mermaid", "PlantUML", "Draw.io", "Excalidraw", "Lucidchart", "Figma export", "Terraform", "Kubernetes YAML", "OpenAPI", "SQL Schema"].map((f) => (
              <span key={f} className="text-xs font-medium rounded-full px-3 py-1.5 border border-border bg-card text-muted-foreground">
                {f}
              </span>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

// ── Features — Bento Grid ───────────────────────────────────────────────
function FeaturesSection() {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const onMove = useSpotlight();

  const features = [
    { icon: TrendingUp, label: "Score history & trends", desc: "Track architecture quality over time. Compare across PRs and deployments." },
    { icon: Users, label: "Team workspaces", desc: "Role-based access for engineers, leads, and execs. Shared analysis links." },
    { icon: Brain, label: "Chat with findings", desc: "Ask follow-ups. Agents have full diagram context to answer precisely.", span: "lg:col-span-2" },
    { icon: Server, label: "API & CI/CD webhooks", desc: "Slack, GitHub, and webhooks for pipeline integration." },
    { icon: MessageSquare, label: "Multi-agent debate", desc: "Watch agents argue trade-offs in real-time before reaching a verdict." },
    { icon: Zap, label: "Export anywhere", desc: "PDF, Markdown, HTML, CSV, or JSON — ready for your RFC or board deck." },
  ];

  return (
    <section id="features" ref={ref} className="border-t border-border bg-background">
      <div className="max-w-7xl mx-auto px-4 md:px-8 py-28">
        <motion.div initial={{ opacity: 0, y: 16 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.5 }}>
          <SectionHead eyebrow="Built for production">
            Everything you need to ship better systems.
          </SectionHead>
        </motion.div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={inView ? { opacity: 1, y: 0 } : {}}
            transition={{ duration: 0.45 }}
            onMouseMove={onMove}
            className="spotlight hover-lift lg:col-span-2 md:col-span-2 rounded-2xl border border-border bg-card p-7 flex flex-col justify-between min-h-[260px] overflow-hidden"
          >
            <div className="pointer-events-none absolute inset-0 grid-bg opacity-60" />
            <div className="relative">
              <div className="h-10 w-10 rounded-xl grid place-items-center mb-4 border border-primary/25 bg-primary/10">
                <Workflow className="h-5 w-5 text-primary" />
              </div>
              <div className="font-display text-2xl font-bold mb-2">Interactive diagram viewer</div>
              <p className="text-sm leading-relaxed max-w-md text-muted-foreground">
                Pan, zoom, and click any node to surface findings. Severity heat-map highlights where attention is needed most. Filter by agent, severity, or node.
              </p>
            </div>
            <div className="relative mt-5 flex flex-wrap items-center gap-2">
              {["Mermaid", "ReactFlow", "Interactive"].map((tag) => (
                <span key={tag} className="text-[11px] font-medium rounded-full px-2.5 py-1 border border-border bg-background/60 text-muted-foreground">
                  {tag}
                </span>
              ))}
            </div>
          </motion.div>

          {features.map((f, i) => (
            <motion.div
              key={f.label}
              initial={{ opacity: 0, y: 16 }}
              animate={inView ? { opacity: 1, y: 0 } : {}}
              transition={{ duration: 0.4, delay: 0.08 + i * 0.06 }}
              onMouseMove={onMove}
              className={`spotlight hover-lift rounded-2xl border border-border bg-card p-6 ${f.span ?? ""}`}
            >
              <div className="h-9 w-9 rounded-lg grid place-items-center mb-4 border border-border bg-secondary">
                <f.icon className="h-4 w-4 text-primary" />
              </div>
              <div className="font-semibold mb-1.5">{f.label}</div>
              <p className="text-sm text-muted-foreground leading-relaxed">{f.desc}</p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── Testimonials (marquee) ──────────────────────────────────────────────
function Testimonials() {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });
  const loop = [...TESTIMONIALS, ...TESTIMONIALS, ...TESTIMONIALS, ...TESTIMONIALS];

  return (
    <section ref={ref} className="border-t border-border bg-muted/40 overflow-hidden">
      <div className="max-w-7xl mx-auto px-4 md:px-8 pt-28">
        <motion.div initial={{ opacity: 0, y: 16 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.5 }}>
          <SectionHead eyebrow="Social proof" className="mb-14">Loved by teams that ship.</SectionHead>
        </motion.div>
      </div>
      <div
        className="pb-28 overflow-hidden"
        style={{
          WebkitMaskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)",
          maskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)",
        }}
      >
        <div className="flex w-max gap-4 animate-marquee" style={{ animationDuration: "60s" }}>
          {loop.map((t, i) => (
            <figure
              key={i}
              aria-hidden={i >= TESTIMONIALS.length ? true : undefined}
              className="w-[320px] sm:w-[380px] shrink-0 rounded-2xl border border-border bg-card p-7 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center gap-1 mb-5">
                  {Array.from({ length: 5 }).map((_, s) => (
                    <Star key={s} className="h-3.5 w-3.5 text-warning" fill="currentColor" />
                  ))}
                </div>
                <blockquote className="text-sm leading-relaxed text-foreground/80">{t.quote}</blockquote>
              </div>
              <figcaption className="flex items-center gap-3 mt-7 pt-5 border-t border-border">
                <div className="h-9 w-9 rounded-full grid place-items-center text-xs font-bold text-white flex-shrink-0" style={{ background: "var(--gradient-primary)" }}>
                  {t.avatar}
                </div>
                <div>
                  <div className="text-sm font-semibold">{t.name}</div>
                  <div className="text-xs text-muted-foreground">{t.role}</div>
                </div>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── FAQ ─────────────────────────────────────────────────────────────────
function FAQ() {
  const [openIdx, setOpenIdx] = useState<number | null>(null);
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });

  return (
    <section id="faq" ref={ref} className="border-t border-border bg-background">
      <div className="max-w-3xl mx-auto px-4 md:px-8 py-28">
        <motion.div initial={{ opacity: 0, y: 16 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.5 }}>
          <SectionHead eyebrow="FAQ">Questions? Answered.</SectionHead>
        </motion.div>

        <div className="rounded-2xl overflow-hidden border border-border bg-card divide-y divide-border">
          {FAQS.map((faq, i) => (
            <div key={i}>
              <button
                onClick={() => setOpenIdx(openIdx === i ? null : i)}
                aria-expanded={openIdx === i}
                className={`w-full flex items-center justify-between px-6 py-5 text-left transition-colors hover:bg-muted/60 ${openIdx === i ? "bg-muted/60" : ""}`}
              >
                <span className="font-semibold text-sm pr-8">{faq.q}</span>
                <div className="flex-shrink-0 h-6 w-6 rounded-full grid place-items-center bg-primary/10 text-primary">
                  {openIdx === i ? <Minus className="h-3.5 w-3.5" /> : <Plus className="h-3.5 w-3.5" />}
                </div>
              </button>
              <motion.div
                initial={false}
                animate={{ height: openIdx === i ? "auto" : 0, opacity: openIdx === i ? 1 : 0 }}
                transition={{ duration: 0.22, ease: "easeInOut" }}
                style={{ overflow: "hidden" }}
              >
                <p className="px-6 pb-5 text-sm text-muted-foreground leading-relaxed">{faq.a}</p>
              </motion.div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ── Final CTA ───────────────────────────────────────────────────────────
function FinalCTA() {
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const [started, setStarted] = useState(false);
  const score = useCountUp(81, 1000, started);

  useEffect(() => {
    if (inView) setStarted(true);
  }, [inView]);

  return (
    <section ref={ref} className="relative overflow-hidden border-t border-border bg-background">
      <div className="pointer-events-none absolute inset-0 grid-bg opacity-70" />
      <div className="pointer-events-none absolute bottom-0 left-1/2 -translate-x-1/2 h-72 w-[800px] max-w-full glow-spot opacity-40" />
      <div className="relative max-w-7xl mx-auto px-4 md:px-8 py-32">
        <div className="grid lg:grid-cols-2 gap-16 items-center">
          <motion.div initial={{ opacity: 0, y: 20 }} animate={inView ? { opacity: 1, y: 0 } : {}} transition={{ duration: 0.55 }}>
            <h2 className="font-display font-bold tracking-tight text-balance" style={{ fontSize: "clamp(2.2rem, 5vw, 3.75rem)", lineHeight: 1.05 }}>
              Your next architecture review takes{" "}
              <span className="gradient-text">3 minutes.</span>
            </h2>
            <p className="mt-6 text-base leading-relaxed max-w-md text-muted-foreground">
              Stop scheduling design reviews. Get an honest, exhaustive opinion the moment you save the diagram.
            </p>
            <Link to="/signup" className="inline-block mt-9">
              <button className="btn-glow inline-flex items-center gap-2 rounded-xl px-8 py-4 text-sm font-semibold text-white transition-transform hover:-translate-y-0.5">
                Get started for free <ArrowRight className="h-4 w-4" />
              </button>
            </Link>
          </motion.div>

          <motion.div initial={{ opacity: 0, x: 20 }} animate={inView ? { opacity: 1, x: 0 } : {}} transition={{ duration: 0.6, delay: 0.15 }}>
            <div className="moving-border">
              <div className="moving-border-inner overflow-hidden font-mono text-sm">
                <div className="flex items-center gap-2 px-4 py-3 border-b border-border bg-muted/60">
                  <div className="h-2.5 w-2.5 rounded-full bg-danger" />
                  <div className="h-2.5 w-2.5 rounded-full bg-warning" />
                  <div className="h-2.5 w-2.5 rounded-full bg-success" />
                  <span className="ml-2 text-[11px] text-muted-foreground">archmind analysis complete</span>
                </div>
                <div className="p-5 space-y-1.5 text-xs overflow-x-auto">
                  <div className="text-muted-foreground">$ archmind analyze checkout-v3.mmd</div>
                  <div className="text-muted-foreground">→ Parsing diagram… done</div>
                  <div className="text-muted-foreground">→ Running 7 agents in parallel…</div>
                  {AGENTS.map((a, i) => (
                    <div key={a.key} className={`whitespace-pre ${i < 4 ? "text-success" : "text-muted-foreground"}`}>
                      {i < 4 ? "✓" : "○"} {a.name.padEnd(28)} {i < 4 ? `${AGENT_SCORES[i]}/100` : ""}
                    </div>
                  ))}
                  <div className="pt-2 border-t border-border text-muted-foreground overflow-hidden">──────────────────────────────</div>
                  <div className="flex items-center gap-3">
                    <span className="text-muted-foreground">Overall score:</span>
                    <span className="font-semibold text-base tabular-nums text-success">{score}/100</span>
                  </div>
                  <div className="text-warning">→ 3 critical findings need attention</div>
                  <div className="text-muted-foreground">→ Report ready at /analyses/xyz</div>
                </div>
              </div>
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
}

// ── Footer ──────────────────────────────────────────────────────────────
function SiteFooter() {
  return (
    <footer className="border-t border-border bg-background text-muted-foreground">
      <div className="max-w-7xl mx-auto px-4 md:px-8 py-14 grid grid-cols-2 md:grid-cols-5 gap-8">
        <div className="col-span-2">
          <div className="mb-3"><Logo /></div>
          <p className="text-sm leading-relaxed max-w-xs">
            AI-powered architecture intelligence for engineering teams who care about quality.
          </p>
          <div className="mt-5 flex gap-1">
            {[
              { href: GITHUB_URL, icon: Github, label: "GitHub" },
              { href: "https://slack.com", icon: Slack, label: "Slack" },
            ].map((s) => (
              <a
                key={s.label}
                href={s.href}
                target="_blank"
                rel="noreferrer"
                aria-label={s.label}
                className="h-8 w-8 rounded-md grid place-items-center transition-colors hover:text-foreground hover:bg-muted"
              >
                <s.icon className="h-4 w-4" />
              </a>
            ))}
          </div>
        </div>

        <FooterCol title="Product" links={[
          { label: "Features", href: "#features" },
          { label: "Agents", href: "#agents" },
          { label: "Pricing", to: "/pricing" },
          { label: "Changelog", href: `${GITHUB_URL}/releases`, external: true },
        ]} />
        <FooterCol title="Company" links={[
          { label: "About", to: "/about" },
          { label: "Careers", to: "/careers" },
          { label: "Contact", to: "/contact" },
          { label: "Blog", href: GITHUB_URL, external: true },
        ]} />
        <FooterCol title="Legal" links={[
          { label: "Privacy", to: "/privacy" },
          { label: "Terms", to: "/terms" },
          { label: "Security", to: "/security" },
          { label: "DPA", to: "/privacy" },
        ]} />
      </div>

      <div className="border-t border-border">
        <div className="max-w-7xl mx-auto px-4 md:px-8 py-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between text-xs">
          <span>© 2026 ArchMind AI, Inc.</span>
          <span>Made for engineers who hate bad diagrams.</span>
        </div>
      </div>
    </footer>
  );
}

type FooterLink = { label: string; href?: string; to?: string; external?: boolean };
function FooterCol({ title, links }: { title: string; links: FooterLink[] }) {
  const cls = "transition-colors hover:text-foreground";
  return (
    <div>
      <div className="text-sm font-semibold mb-4 text-foreground">{title}</div>
      <ul className="space-y-2.5 text-sm">
        {links.map((l) => (
          <li key={l.label}>
            {l.to ? (
              <Link to={l.to} className={cls}>{l.label}</Link>
            ) : (
              <a href={l.href} className={cls} target={l.external ? "_blank" : undefined} rel={l.external ? "noreferrer" : undefined}>{l.label}</a>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
