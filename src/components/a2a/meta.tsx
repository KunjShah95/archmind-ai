import { actor } from "./meta-data";

/** Avatar for an agent/mediator/user key. Kept in a component-only module so fast refresh works. */
export function AgentAvatar({ k, size = 32 }: { k: string; size?: number }) {
  const a = actor(k);
  const Icon = a.icon;
  return (
    <span
      className="grid shrink-0 place-items-center rounded-full"
      style={{
        width: size,
        height: size,
        background: `${a.color}22`,
        border: `1px solid ${a.color}66`,
        color: a.color,
      }}
      title={a.label}
    >
      <Icon style={{ width: size * 0.5, height: size * 0.5 }} />
    </span>
  );
}
