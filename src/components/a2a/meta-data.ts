import {
  TrendingUp, ShieldCheck, HeartPulse, Gauge, DollarSign, Wrench, Activity, Scale, User,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export type ActorMeta = { label: string; color: string; icon: LucideIcon };

/** Consistent per-agent colors used for avatars, quote bars and score chips. */
export const ACTORS: Record<string, ActorMeta> = {
  scalability: { label: "Scalability", color: "#38bdf8", icon: TrendingUp },
  security: { label: "Security", color: "#fb7185", icon: ShieldCheck },
  reliability: { label: "Reliability", color: "#34d399", icon: HeartPulse },
  performance: { label: "Performance", color: "#a78bfa", icon: Gauge },
  cost: { label: "Cost", color: "#fbbf24", icon: DollarSign },
  maintainability: { label: "Maintainability", color: "#e879f9", icon: Wrench },
  observability: { label: "Observability", color: "#60a5fa", icon: Activity },
  mediator: { label: "Mediator", color: "#f97316", icon: Scale },
  user: { label: "You", color: "#94a3b8", icon: User },
  all: { label: "Everyone", color: "#94a3b8", icon: Scale },
};

export function actor(key: string): ActorMeta {
  return ACTORS[key] ?? { label: key, color: "#94a3b8", icon: Activity };
}
