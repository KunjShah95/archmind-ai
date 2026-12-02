import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/PageHeader";
import { Button } from "@/components/ui/button";
import { ArrowUpRight, Plus, FileText, Activity, ShieldAlert, TrendingUp } from "lucide-react";
import { overallScore, scoreColor } from "@/lib/types";
import { ScoreRing } from "@/components/ScoreRing";
import { Badge } from "@/components/ui/badge";
import { api } from "@/lib/api";
import { Skeleton } from "@/components/ui/skeleton";

export default function Dashboard() {
  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["dashboard-stats"],
    queryFn: () => api.dashboardStats(),
  });
  const { data: analyses = [], isLoading } = useQuery({
    queryKey: ["analyses"],
    queryFn: () => api.listAnalyses(),
  });

  return (
    <div className="relative p-6 md:p-8 max-w-7xl mx-auto"><div className="pointer-events-none absolute -top-24 right-10 h-64 w-[600px] max-w-full glow-spot opacity-60" />
      <PageHeader
        title="Dashboard"
        description="A snapshot of your team's architecture health."
        actions={
          <Link to="/upload">
            <button
              className="inline-flex items-center gap-1.5 rounded-xl px-4 py-2.5 text-sm font-semibold text-white transition-all"
              style={{ background: "linear-gradient(180deg, hsl(14 100% 64%), hsl(14 100% 54%))", boxShadow: "0 0 0 1px hsl(0 0% 100% / 0.18) inset, 0 10px 30px hsl(var(--primary) / 0.3)", transition: "transform 0.15s ease, box-shadow 0.15s ease" }}
              onMouseEnter={(e) => { const el = e.currentTarget; el.style.transform = "translateY(-1px)"; el.style.boxShadow = "0 0 0 1px hsl(0 0% 100% / 0.2) inset, 0 14px 40px hsl(var(--primary) / 0.45)"; }}
              onMouseLeave={(e) => { const el = e.currentTarget; el.style.transform = ""; el.style.boxShadow = "0 0 0 1px hsl(0 0% 100% / 0.18) inset, 0 10px 30px hsl(var(--primary) / 0.3)"; }}
            >
              <Plus className="h-4 w-4" /> New analysis
            </button>
          </Link>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {statsLoading ? (
          Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-28 rounded-xl" />)
        ) : (
          <>
            <StatCard icon={FileText} label="Analyses" value={String(stats?.total_analyses ?? 0)} change="Across your workspaces" />
            <StatCard icon={Activity} label="Avg. score" value={String(stats?.avg_score ?? 0)} change="Ready analyses" />
            <StatCard icon={ShieldAlert} label="Critical findings" value={String(stats?.critical_findings ?? 0)} tone="danger" change="Needs attention" />
            <StatCard icon={TrendingUp} label="Plan usage" value={`${stats?.analyses_used ?? 0}/${stats?.analyses_limit ?? 10}`} change={stats?.plan ?? "hobby"} tone="success" />
          </>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 mt-6">
        <div className="lg:col-span-2 rounded-2xl border border-border bg-card">
          <div className="flex items-center justify-between p-5 border-b border-border">
            <div>
              <h3 className="font-display font-semibold">Recent analyses</h3>
              <p className="text-xs text-muted-foreground">Latest activity across your workspaces</p>
            </div>
            <Link to="/analyses" className="text-xs text-primary hover:underline flex items-center gap-1">
              View all <ArrowUpRight className="h-3 w-3" />
            </Link>
          </div>
          <div className="divide-y divide-border">
            {isLoading && <div className="p-6 text-sm text-muted-foreground">Loading…</div>}
            {!isLoading && analyses.length === 0 && (
              <div className="p-8 text-center text-sm text-muted-foreground">
                No analyses yet. <Link to="/upload" className="text-primary hover:underline">Upload your first diagram</Link>
              </div>
            )}
            {analyses.map((a) => (
              <Link key={a.id} to={`/analyses/${a.id}`} className="flex items-center gap-4 p-4 hover:bg-muted/40 transition-colors">
                <ScoreRing value={overallScore(a.scores)} size={48} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <div className="font-medium truncate">{a.name}</div>
                    {a.diagram_type && <Badge variant="outline" className="text-[10px] font-normal">{a.diagram_type}</Badge>}
                  </div>
                  <div className="text-xs text-muted-foreground mt-0.5">
                    {a.workspace} · {a.author} · {new Date(a.uploaded_at).toLocaleDateString()}
                  </div>
                </div>
                <StatusPill status={a.status} />
              </Link>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card p-5">
          <h3 className="font-display font-semibold">Score breakdown</h3>
          <p className="text-xs text-muted-foreground mb-4">Across all ready analyses</p>
          <div className="space-y-3">
            {(["scalability","security","reliability","performance","cost","maintainability","observability"] as const).map((k) => {
              const ready = analyses.filter((a) => a.status === "ready");
              const avg = Math.round(
                ready.reduce((s, a) => s + (a.scores[k] || 0), 0) / Math.max(1, ready.length)
              );
              return (
                <div key={k}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="capitalize">{k}</span>
                    <span className={scoreColor(avg)}>{avg}</span>
                  </div>
                  <div className="h-1.5 rounded-full overflow-hidden" style={{ background: "hsl(var(--border))" }}>
                    <div className="h-full rounded-full" style={{ width: `${avg}%`, background: "var(--gradient-primary)" }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

function StatCard({ icon: Icon, label, value, change, tone }: {
  icon: React.ComponentType<{ className?: string }>; label: string; value: string; change?: string; tone?: "success" | "danger";
}) {
  return (
    <div
      className={`spotlight hover-lift rounded-2xl border bg-card p-5 ${tone === "danger" ? "border-danger/30" : "border-border"}`}
      onMouseMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
        e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
      }}
    >
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-muted-foreground">{label}</span>
        <span className={`grid h-7 w-7 place-items-center rounded-lg border border-border bg-foreground/[0.03] ${tone === "danger" ? "text-danger" : tone === "success" ? "text-success" : "text-primary"}`}>
          <Icon className="h-3.5 w-3.5" />
        </span>
      </div>
      <div className={`mt-3 text-4xl font-bold tracking-tight ${tone === "danger" ? "text-danger" : ""}`}>{value}</div>
      {change && <div className="mt-1 text-xs text-muted-foreground">{change}</div>}
    </div>
  );
}

function StatusPill({ status }: { status: string }) {
  const map: Record<string, string> = {
    ready: "bg-success/10 text-success border-success/20",
    analyzing: "bg-primary/10 text-primary border-primary/20",
    queued: "bg-muted text-muted-foreground border-border",
    failed: "bg-danger/10 text-danger border-danger/20",
  };
  return (
    <span className={`text-[10px] uppercase tracking-wider px-2 py-1 rounded border ${map[status] ?? map.queued}`}>
      {status}
    </span>
  );
}
