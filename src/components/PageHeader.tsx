import type { ComponentType } from "react";
import { cn } from "@/lib/utils";

export function PageHeader({ title, description, actions, className }: {
  title: string; description?: string; actions?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex flex-col sm:flex-row sm:items-start justify-between gap-4 mb-6", className)}>
      <div className="min-w-0">
        <h1 className="font-display text-2xl md:text-3xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-muted-foreground max-w-2xl">{description}</p>}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0 flex-wrap">{actions}</div>}
    </div>
  );
}

/** Consistent empty state: icon + one line + optional CTA. */
export function EmptyState({ icon: Icon, children, action, className }: {
  icon: ComponentType<{ className?: string }>; children: React.ReactNode; action?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-3 p-10 text-center text-sm text-muted-foreground", className)}>
      <div className="grid h-11 w-11 place-items-center rounded-xl border border-border bg-muted/40">
        <Icon className="h-5 w-5" />
      </div>
      <p>{children}</p>
      {action}
    </div>
  );
}
