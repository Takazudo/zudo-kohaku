// ADR-016 seam: registers the package's MDX components (EvidenceAnchor,
// EvidenceDetails, EvidenceFact, EvidenceTable, ComponentReferences,
// PackageModelViewer) with zudo-doc's chrome, so generated component pages
// can use them with no import. Referenced by `zfb.config.ts`'s
// `chromeBindingsModule`.
import { defineChromeBindings } from "@takazudo/zudo-doc/chrome-bindings";
import type { SidebarDefinition, SidebarsConfig } from "@takazudo/zudo-doc/sidebar-utils";
import { circuitDocMdxExtras } from "@takazudo/zudo-circuit-doc/mdx-extras";
import { R02LampStage, R02LightPathStage, R02RingStage } from "./r02-stages";

// Keep each native section's generated tree and stop broadening at its root.
const section = (): SidebarDefinition => ({ items: [], scopeRoot: "configured" });

export const chromeBindings = defineChromeBindings({
  sidebarsConfig: {
    project: section(),
    architecture: section(),
    research: section(),
    decisions: section(),
    verification: section(),
    components: section(),
  } satisfies SidebarsConfig,
  mdxExtras: { ...circuitDocMdxExtras, R02LampStage, R02LightPathStage, R02RingStage },
});
