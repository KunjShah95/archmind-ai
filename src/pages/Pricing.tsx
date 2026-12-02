import { Link } from "react-router-dom";
import { SeoMeta } from "@/components/SeoMeta";
import { Logo } from "@/components/Logo";
import { Check, ArrowRight } from "lucide-react";
import { motion } from "framer-motion";

const TIERS = [
  {
    name: "Hobby",
    price: "$0",
    period: "forever",
    description: "For solo developers exploring the platform.",
    features: [
      "10 analyses / month",
      "All 7 agents",
      "PDF & Markdown export",
      "Community support",
    ],
    cta: "Start free",
    featured: false,
  },
  {
    name: "Team",
    price: "$49",
    period: "/ user / mo",
    description: "For engineering teams that ship every week.",
    features: [
      "Unlimited analyses",
      "Workspaces & RBAC",
      "Compare mode",
      "Slack & GitHub integrations",
      "Priority support",
    ],
    cta: "Start 14-day trial",
    featured: true,
  },
  {
    name: "Enterprise",
    price: "Custom",
    period: "",
    description: "For orgs with strict compliance requirements.",
    features: [
      "SSO / SAML",
      "On-prem / VPC deploy",
      "SOC 2 & ISO 27001",
      "Custom agents",
      "Dedicated CSM",
    ],
    cta: "Contact sales",
    featured: false,
  },
];

const FAQS = [
  { q: "Can I cancel anytime?", a: "Yes — no contracts, no lock-in. Cancel from your billing settings in one click." },
  { q: "What counts as an analysis?", a: "One upload or diagram review = one analysis. Viewing or sharing results is free." },
  { q: "Is self-hosting available on Hobby?", a: "Yes. The full stack is open-source. Hobby limits apply per deployment." },
  { q: "Do you offer non-profit or OSS discounts?", a: "Yes. Email us at sales@archmind.ai with your project details." },
];

export default function Pricing() {
  return (
    <div className="min-h-screen bg-background" style={{ fontFamily: "'Inter', sans-serif" }}>
      <SeoMeta
        title="ArchMind AI – Simple, Predictable Pricing"
        description="Start free. Upgrade when your team is ready. Hobby tier: $0. Team tier: $49/user/mo. No hidden fees."
        canonicalPath="/pricing"
      />
      {/* Header */}
      <header
        className="sticky top-0 z-40 bg-background"
        style={{ borderBottom: "1px solid hsl(var(--border))" }}
      >
        <div className="container h-14 flex items-center">
          <Logo />
          <div className="ml-auto flex items-center gap-3">
            <Link
              to="/login"
              className="text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
            >
              Sign in
            </Link>
            <Link to="/signup">
              <button
                className="rounded-md px-4 py-2 text-sm font-semibold text-white transition-all"
                style={{ background: "hsl(var(--primary))" }}
                onMouseEnter={(e) => {
                  const el = e.currentTarget;
                  el.style.transform = "translateY(-1px)";
                  el.style.boxShadow = "0 4px 14px hsl(var(--primary) / 0.4)";
                }}
                onMouseLeave={(e) => {
                  const el = e.currentTarget;
                  el.style.transform = "";
                  el.style.boxShadow = "";
                }}
              >
                Get started
              </button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="container py-20 text-center">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
        >
          <div className="section-label mb-4">Pricing</div>
          <h1
            className="font-display font-bold tracking-tight"
            style={{ fontSize: "clamp(2.2rem, 4vw, 3.5rem)", lineHeight: 1.1 }}
          >
            Simple, predictable pricing.
          </h1>
          <p className="mt-4 text-muted-foreground max-w-md mx-auto">
            Start free. Upgrade when your team is ready. No hidden fees.
          </p>
        </motion.div>

        {/* Tier cards */}
        <div className="mt-14 grid md:grid-cols-3 gap-5 text-left max-w-5xl mx-auto">
          {TIERS.map((t, i) => (
            <motion.div
              key={t.name}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: i * 0.1 }}
              className="relative flex flex-col rounded-2xl hover-lift"
              style={
                t.featured
                  ? {
                      background: "linear-gradient(180deg, hsl(var(--primary) / 0.10), hsl(var(--card)) 45%)",
                      border: "1px solid hsl(var(--primary) / 0.55)",
                      boxShadow: "0 0 0 4px hsl(var(--primary) / 0.06), 0 24px 80px hsl(var(--primary) / 0.22)",
                    }
                  : {
                      background: "hsl(var(--card))",
                      border: "1px solid hsl(var(--border))",
                      boxShadow: "var(--shadow-card)",
                    }
              }
            >
              {t.featured && (
                <div
                  className="absolute -top-3 left-6 text-[10px] font-bold uppercase tracking-widest px-2.5 py-0.5 rounded-full"
                  style={{ background: "var(--gradient-primary)", color: "white" }}
                >
                  Most popular
                </div>
              )}

              <div className="p-7 flex flex-col flex-1">
                {/* Plan name */}
                <div
                  className="text-sm font-bold uppercase tracking-widest mb-5"
                  style={{ color: t.featured ? "hsl(var(--primary))" : "hsl(var(--muted-foreground))" }}
                >
                  {t.name}
                </div>

                {/* Price */}
                <div className="flex items-baseline gap-1.5 mb-2">
                  <span
                    className="font-display font-semibold"
                    style={{
                      fontSize: "2.8rem",
                      lineHeight: 1,
                      color: t.featured ? "hsl(var(--foreground))" : "hsl(var(--foreground))",
                    }}
                  >
                    {t.price}
                  </span>
                  {t.period && (
                    <span
                      className="text-sm"
                      style={{ color: t.featured ? "hsl(var(--muted-foreground))" : "hsl(var(--muted-foreground))" }}
                    >
                      {t.period}
                    </span>
                  )}
                </div>

                <p
                  className="text-sm mb-7"
                  style={{ color: "hsl(var(--muted-foreground))" }}
                >
                  {t.description}
                </p>

                {/* Features */}
                <ul className="space-y-3 text-sm flex-1 mb-8">
                  {t.features.map((f) => (
                    <li key={f} className="flex items-start gap-2.5">
                      <Check
                        className="h-4 w-4 mt-0.5 shrink-0"
                        style={{ color: "hsl(var(--success))" }}
                      />
                      <span style={{ color: "hsl(var(--foreground))" }}>
                        {f}
                      </span>
                    </li>
                  ))}
                </ul>

                {/* CTA */}
                <Link to="/signup">
                  <button
                    className="w-full rounded-md py-2.5 text-sm font-semibold flex items-center justify-center gap-2 transition-all"
                    style={
                      t.featured
                        ? {
                            background: "hsl(var(--primary))",
                            color: "white",
                          }
                        : {
                            background: "transparent",
                            border: "1px solid hsl(var(--border))",
                            color: "hsl(var(--foreground))",
                          }
                    }
                    onMouseEnter={(e) => {
                      const el = e.currentTarget;
                      el.style.transform = "translateY(-1px)";
                      el.style.boxShadow = t.featured
                        ? "0 4px 14px hsl(var(--primary) / 0.4)"
                        : "var(--shadow-sm)";
                    }}
                    onMouseLeave={(e) => {
                      const el = e.currentTarget;
                      el.style.transform = "";
                      el.style.boxShadow = "";
                    }}
                  >
                    {t.cta} <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </Link>
              </div>
            </motion.div>
          ))}
        </div>
      </section>

      {/* FAQ strip */}
      <section style={{ borderTop: "1px solid hsl(var(--border))", background: "hsl(var(--muted) / 0.4)" }}>
        <div className="container py-16 max-w-3xl">
          <h2
            className="font-display font-semibold mb-10 text-center"
            style={{ fontSize: "1.75rem" }}
          >
            Common questions
          </h2>
          <div className="grid md:grid-cols-2 gap-8">
            {FAQS.map((faq) => (
              <div key={faq.q}>
                <div className="font-semibold text-sm mb-1.5">{faq.q}</div>
                <p className="text-sm text-muted-foreground leading-relaxed">{faq.a}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer strip */}
      <footer style={{ borderTop: "1px solid hsl(var(--border))" }}>
        <div className="container py-8 flex flex-col sm:flex-row items-center justify-between gap-4">
          <Logo />
          <p className="text-xs text-muted-foreground text-center sm:text-right">
            Need something custom?{" "}
            <a
              href="mailto:sales@archmind.ai"
              className="font-medium transition-colors"
              style={{ color: "hsl(var(--primary))" }}
            >
              Talk to sales →
            </a>
          </p>
        </div>
      </footer>
    </div>
  );
}
