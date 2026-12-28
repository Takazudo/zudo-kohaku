/** @jsxRuntime automatic */
/** @jsxImportSource @takazudo/zfb/zudo-react */
import { circuitDocMdxExtras } from "@takazudo/zudo-circuit-doc/mdx-extras";

const { ModelStage } = circuitDocMdxExtras;
type StageDefinition = NonNullable<Parameters<typeof ModelStage>[0]["definition"]>;

const even = [2, 4, 6, 8, 10, 12];
const odd = [1, 3, 5, 7, 9, 11];
const pieces = (letter: string, numbers: number[]) => numbers.map((n) => `${letter}${n}~*`);
const numbered = <T,>(make: (n: number) => [string, T]) =>
  Object.fromEntries(Array.from({ length: 12 }, (_, i) => make(i + 1)));

const ring: StageDefinition = {
  version: 1,
  title: "R02 照明リング",
  sources: [
    {
      id: "ring",
      url: "/r02/ring.glb",
    },
  ],
  partPattern: "^([^~]+)~",
  layers: [
    { id: "odd", label: "奇数番の枝（L12・L6）", match: [...pieces("D", odd), ...pieces("R", odd)], explode: [0, -12, 0] },
    { id: "even", label: "偶数番の枝（L12だけ）", match: [...pieces("D", even), ...pieces("R", even)], explode: [0, -12, 0] },
    { id: "input", label: "入力（J1・D13）", match: ["J1~*", "D13~*"], explode: [0, -12, 0] },
    {
      id: "board",
      label: "基板",
      layers: [
        { id: "silk", label: "シルク", match: "board~silk" },
        { id: "mask", label: "レジスト", match: "board~mask" },
        { id: "copper", label: "銅箔とパッド", match: ["board~copper", "board~pads"] },
        { id: "fr4", label: "基材", match: "board~fr4" },
      ],
    },
  ],
  parts: {
    board: { label: "基板", facts: [["外径 / 内径", "142 / 116.2 mm"], ["層", "2層、1.6 mm"]] },
    J1: { facts: [["型番", "B2B-PH-SM4-TB(LF)(SN)"], ["1番 / 2番", "BAT+ / GND"], ["モデル", "外形だけの仮モデル"]], href: "/docs/components/records/r01-b2b-ph-sm4-tb-lf-sn/", linkLabel: "部品の記録" },
    D13: { facts: [["型番", "1N4148WS"], ["カソード / アノード", "VLED / BAT+"]], href: "/docs/components/records/r01-1n4148ws-c2128/", linkLabel: "部品の記録" },
    ...numbered((n) => [`D${n}`, { facts: [["型番", "XL-4008WWC"], ["カソード / アノード", `GND / LED${n}_A`], ["モデル", "外形だけの仮モデル"]] as [string, string][], href: "/docs/components/records/r01-xl-4008wwc/", linkLabel: "部品の記録" }]),
    ...numbered((n) => [`R${n}`, { facts: [["型番", "0603WAF3302T5E、33 kΩ"], ["接続", `VLED — LED${n}_A`]] as [string, string][], href: "/docs/components/records/r01-0603waf3302t5e/", linkLabel: "部品の記録" }]),
  },
  views: [
    { id: "under", label: "下から斜め", direction: [0.35, -0.9, 0.75] },
    { id: "connector", label: "J1側", direction: [1, -0.75, -0.2] },
  ],
  scenes: [
    { id: "under", label: "実装面", view: "under" },
    { id: "l6", label: "6灯版", view: "under", layers: { even: "hide" } },
    { id: "posed", label: "組立時の向き", view: "iso" },
    { id: "parts", label: "部品と基板", view: "under", explode: 1 },
    { id: "copper", label: "銅箔", view: "bottom", layers: { mask: "hide", odd: "ghost", even: "ghost", input: "ghost" } },
  ],
};

export function R02RingStage() {
  return <ModelStage id="r02-ring" definition={ring} lang="ja" height="34rem" />;
}

const lamp: StageDefinition = {
  version: 1,
  title: "R02 完成組立",
  sources: [
    { id: "lamp", url: "/r02/lamp.glb" },
    { id: "ring", url: "/r02/ring.glb", layer: "ring" },
  ],
  partPattern: "^([^~]+)~",
  layers: [
    { id: "main-screws", label: "上のねじ", match: "main-screws~*", explode: [0, 100, 0] },
    { id: "top-frame", label: "上枠", match: "top-frame~*", explode: [0, 78, 0] },
    { id: "ring", label: "照明リング", explode: [0, 58, 0] },
    { id: "acrylic", label: "アクリル円板", match: "acrylic~*", explode: [0, 40, 0] },
    { id: "spacer", label: "スペーサー", match: "spacer~*", explode: [0, 22, 0] },
    { id: "art", label: "底絵基板", match: "bottom-art~*", explode: [0, 8, 0] },
    { id: "case", label: "筐体とナット", match: ["case~*", "main-nuts~*", "lid-nuts~*"], explode: [0, -10, 0] },
    { id: "battery", label: "電池ケースと配線", match: ["holder~*", "wires~*", "j1-plug~*"], explode: [0, -52, 0] },
    { id: "lid", label: "底ぶたと足", match: ["lid~*", "feet~*"], explode: [0, -82, 0] },
    { id: "lid-screws", label: "底ぶたのねじ", match: "lid-screws~*", explode: [0, -100, 0] },
  ],
  parts: {
    "main-screws": { label: "上のねじ", facts: [["種類", "M3×20 なべ小ねじ"], ["数", "6"]] },
    "main-nuts": { label: "上のねじのナット", facts: [["種類", "M3 六角ナット"], ["数", "6"]] },
    "top-frame": { label: "上枠基板", facts: [["開口", "104.4 mm"], ["絵柄", "未承認の候補"]] },
    acrylic: { label: "アクリル円板", facts: [["寸法", "直径115.2、厚さ3 mm"], ["鯉の彫刻", "未承認の候補"]] },
    spacer: { label: "スペーサー", facts: [["製法", "3Dプリント"], ["役割", "円板の受けと位置決め、遮光"]] },
    "bottom-art": { label: "底絵基板", facts: [["厚さ", "1.6 mm"], ["絵柄", "未承認の候補"]] },
    case: { label: "筐体", facts: [["製法", "3Dプリント"]] },
    holder: { label: "電池ケース", facts: [["型番", "CH01-2032-ASTH150MM"], ["モデル", "外形だけの仮モデル"]] },
    wires: { label: "電線", facts: [["モデル", "経路だけの仮モデル"]] },
    "j1-plug": { label: "電池ケースのプラグ", facts: [["型番", "PHR-2"], ["モデル", "外形だけの仮モデル"]] },
    lid: { label: "底ぶた", facts: [["製法", "3Dプリント"]] },
    feet: { label: "ゴム足", facts: [["寸法", "直径8、高さ2 mm"], ["数", "4"]] },
    "lid-screws": { label: "底ぶたのねじ", facts: [["種類", "M3×10 なべ小ねじ"], ["数", "4"]] },
    "lid-nuts": { label: "底ぶたのナット", facts: [["種類", "M3 六角ナット"], ["数", "4"]] },
    board: { label: "照明リング基板" },
  },
  views: [
    { id: "above", label: "上から斜め", direction: [0.4, 1.1, 1] },
    { id: "side", label: "横から斜め", direction: [0.55, 0.35, 1] },
    { id: "below", label: "下から斜め", direction: [0.35, -1, -0.7] },
  ],
  scenes: [
    { id: "done", label: "完成", view: "above" },
    { id: "apart", label: "分解", view: "side", explode: 1 },
    { id: "light", label: "円板とLED", view: "above", layers: { "top-frame": "hide", "main-screws": "hide" } },
    { id: "battery", label: "電池交換", view: "below", shading: "edges", layers: { lid: "hide", "lid-screws": "hide" } },
    { id: "cut", label: "断面", view: "right", section: { axis: "x", at: 0.5 } },
  ],
};

export function R02LampStage() {
  return <ModelStage id="r02-lamp" definition={lamp} lang="ja" height="36rem" />;
}

const lightPath: StageDefinition = {
  version: 1,
  title: "LED D1の位置で切った断面",
  sources: [{ id: "cut", url: "/r02/light-path.glb" }],
  partPattern: "^([^~]+)~",
  layers: [
    { id: "top-frame", label: "上枠", match: "top-frame~*" },
    { id: "ring", label: "照明リング", match: "ring~*" },
    { id: "led", label: "LED", match: ["led~*", "window~*"] },
    { id: "acrylic", label: "アクリル円板", match: "acrylic~*" },
    { id: "spacer", label: "スペーサー", match: "spacer~*" },
    { id: "bottom-art", label: "底絵基板", match: "bottom-art~*" },
    { id: "case", label: "筐体", match: "case~*" },
  ],
  parts: {
    window: { label: "LEDの発光窓", facts: [["光の向き", "左（円板の中心）"]] },
    led: { label: "LED", facts: [["モデル", "外形だけの仮モデル"]] },
    acrylic: { label: "アクリル円板" }, ring: { label: "照明リング" }, spacer: { label: "スペーサー" },
    "top-frame": { label: "上枠" }, "bottom-art": { label: "底絵基板" }, case: { label: "筐体" },
  },
  scenes: [
    { id: "section", label: "断面", view: "front", projection: "orthographic" },
    { id: "angled", label: "斜め", view: "iso" },
  ],
};

export function R02LightPathStage() {
  return <ModelStage id="r02-light-path" definition={lightPath} lang="ja" height="24rem" />;
}
