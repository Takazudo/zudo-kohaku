import { defineConfig } from "zfb/config";
import { zudoDoc } from "@takazudo/zudo-doc/config";

// The one config file for this project's doc site (@takazudo/zudo-doc). It
// must stay free of `node:*` imports and must not import `circuit.config.ts`
// (epic #1 Config contract, item 4): `zfb.config.ts` is evaluated through
// esbuild with `--platform=neutral`, a graph the circuit config never joins.
const site = zudoDoc({
  siteName: "Kohaku",
  siteUrl: "https://kohaku.zudolab.dev",
  githubUrl: "https://github.com/Takazudo/zudo-kohaku",
  siteDescription: "二匹の鯉を彫ったアクリル円板を縁から照らす卓上灯。現在の試作案は R02 です。",
  home: {
    introMarkdown: [
      "[3Dプレビューを開く](/docs/architecture/r02-preview/#preview)",
      "未発注・実機試験は全て未実施です。 [R02 の全体](/docs/architecture/r02/) · [発注前の確認と試験](/docs/verification/r02/)",
    ].join("\n\n"),
  },
  trailingSlash: true,
  // Required by the v1 asset URLs (FOOTPRINT_ASSET_BASE / MODEL_ASSET_BASE
  // in the package are root-absolute) — this already is the default, kept
  // explicit so it is never accidentally changed.
  base: "/",
  // ADR-020: templates set the locale explicitly.
  defaultLocale: "ja",
  // Graphite is zudo-doc's default look; the allowlist keeps the other packs out of the build.
  themePack: "graphite",
  themePacks: ["graphite"],
  llmsTxt: true,
  cjkFriendly: true,
  dynamicPageTransition: true,
  docHistory: false,
  assetViewer: false,
  strictContentBridge: true,
  docSources: [],
  defaultLocaleOnlyPrefixes: ["/docs/components/"],
  chromeBindingsModule: "./src/chrome-bindings.tsx",
  headerNav: [
    { label: "概要", path: "/docs/project", categoryMatch: "project" },
    {
      label: "設計",
      path: "/docs/architecture",
      categoryMatch: "architecture",
      children: [
        { label: "3Dプレビュー", path: "/docs/architecture/r02-preview" },
        { label: "R02 の全体", path: "/docs/architecture/r02" },
        { label: "設計一覧・旧版 R01", path: "/docs/architecture" },
      ],
    },
    { label: "調査", path: "/docs/research", categoryMatch: "research" },
    { label: "判断記録", path: "/docs/decisions", categoryMatch: "decisions" },
    { label: "検証", path: "/docs/verification", categoryMatch: "verification" },
    {
      label: "部品",
      path: "/docs/components",
      categoryMatch: "components",
    },
  ],
  headerRightItems: [
    { type: "component", component: "theme-toggle" },
    { type: "component", component: "search" },
    { type: "component", component: "github-link" },
  ],
  footer: {
    links: [],
    copyright: "Built with zudo-circuit-doc on zudo-doc.",
  },
});

// zfb's source-level `linkValidation` (which zudoDoc() switches on) only sees
// anchor ids written as a literal `id` on an intrinsic element, never the id a
// component such as the generated pages' `<EvidenceAnchor>` renders — so it
// warned "broken link: #fact-…" / "#src-…" for every in-page evidence link
// (#52, #68). The built-HTML scan in `pnpm check:site` (`check:links
// --strict-anchors --strict-broken`) sees rendered ids and checks every page,
// and `resolveMarkdownLinks` still warns on unresolvable `.md` links, so the
// source-level check adds nothing but noise here.
delete site.markdown?.features?.linkValidation;

export default defineConfig(site);
