import { KeysManager } from "./KeysManager";
import { PreferencesCard } from "./PreferencesCard";
import { RoutePreview } from "./RoutePreview";
import { UsagePanel } from "./UsagePanel";

export function LlmSettings() {
  return (
    <div className="space-y-6">
      <KeysManager />
      <PreferencesCard />
      <RoutePreview />
      <UsagePanel />
    </div>
  );
}
