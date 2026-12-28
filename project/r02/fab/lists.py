"""Write out/parts-list.csv and out/cost.csv from the contract, purchase.json and the exported BOMs. Standard library only."""
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = json.loads((HERE.parent / "contract.json").read_text(encoding="utf-8"))
R01 = json.loads((HERE.parents[1] / "r01/r01.json").read_text(encoding="utf-8"))
BUY = json.loads((HERE / "purchase.json").read_text(encoding="utf-8"))
LOTS = (5, 20)
# JLCPCB PCB Assembly Cost page, updated 2026-10-22: if both processes could take the order, Standard costs at least this
# much more than Economic; a smaller gap is topped up by a handling fee.
HANDLING_FLOOR = 14.93


def table(path, header, rows):
    # The byte order mark makes spreadsheet programs read the Japanese text correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def parts_list(out):
    rows = []
    boms = {}
    for name in ("L12", "L6"):
        with open(out / f"ring/{name}-bom.csv", newline="", encoding="utf-8") as f:
            boms[name] = {r["JLCPCB Part #"]: r for r in csv.DictReader(f)}
    classes = D["catalog"]["parts"]
    for code, row in boms["L12"].items():
        six = boms["L6"][code]["Designator"].split(",")
        rows.append(["JLCPCB実装", row["Comment"], len(row["Designator"].split(",")), len(six), code, f"{classes[code]['class']}部品。{row['Designator'].replace(',', ' ')}", "在庫は発注時に再確認"])
    rows += [[i["group"], i["name"], i["perSet"], i["perSet"], i["file"], i["condition"], i["state"]] for i in BUY["items"]]
    table(out / "parts-list.csv", ["区分", "品名", "L12の数/台", "L6の数/台", "発注番号またはファイル", "条件", "状態"], rows)


def assembly(lot, variant):
    """Known Standard PCBA charges for one order of one variant, in USD."""
    fee, kinds = D["cost"]["feesUsd"]["standard"], len(D["catalog"]["parts"])
    base = fee["setup"] + fee["stencil"] + kinds * fee["feederPerPart"] + lot * fee["minPerBoard"] + fee["packing"] + fee["confirm"]
    drop = 6 if variant == "L6" else 0
    parts = sum(p["usdEach"] * (p["perSet"] - (drop if p["perSet"] == 12 else 0)) for p in D["catalog"]["parts"].values())
    return base, parts * lot


def handling(lot):
    gap = D["cost"]["assemblyUsd"][str(lot)]["standard"] - D["cost"]["assemblyUsd"][str(lot)]["economic"]
    return gap, max(0, HANDLING_FLOOR - gap)


def cost(out):
    rows, fixture = [], D["cost"]["feesUsd"]["standard"]["fixture"]
    asked = D["catalog"]["retrievedAt"]
    for lot in LOTS:
        for name in ("L12", "L6"):
            base, parts = assembly(lot, name)
            rows += [[f"照明リング {name}", lot, "実装費（Standard）", f"{base:.2f}", "計算", "料金表 2026-10-22更新"],
                     [f"照明リング {name}", lot, "部品代", f"{parts:.2f}", "計算", f"部品ページの単価 {asked}。最低数量とロスは含まない"],
                     [f"照明リング {name}", lot, "小計（基板代を除く）", f"{base + parts:.2f}", "計算", ""]]
        gap, fee = handling(lot)
        old = next(r for r in R01["cost"]["perUnitUsd"] if r["lot"] == lot)
        rows += [["照明リング", lot, "治具費（かかる場合）", f"{fixture:.2f}", "未確認", "中央の空いた基板で治具が必要かは工場の判断（O4）"],
                 ["照明リング", lot, "手数料", f"{fee:.2f}", "計算", f"StandardとEconomicの差が{HANDLING_FLOOR}未満のときの不足分。12灯の計算上の差は{gap:.2f}なので、かからない"],
                 ["照明リング", lot, "基板代 160×160の捨て板付き", "", "未見積", f"R01は捨て板なし142×142で {float(old['ringPcb']) * lot:.2f}。面積と溝加工で増える"],
                 ["照明リング", lot, "捨て板の除去", "", "未見積", "手で折れば不要"],
                 ["装飾基板 2枚（候補）", lot, "基板代", f"{float(old['twoDecorativePcbs']) * lot:.2f}", "R01の参考値", "リングとは別に発注できる。R02のデータでは未見積"],
                 ["電池ケース BT1", lot, "部品代（円）", f"{D['catalog']['holder']['priceJpy'] * lot}", "参考価格", "秋月電子 112666。単位は円"]]
        for item in ("アクリル円板と彫刻", "3Dプリント 3点", "ねじ、ナット、ワッシャー、スポンジ、足、電池", "送料、関税、税"):
            rows.append([item, lot, "", "", "未見積", ""])
    table(out / "cost.csv", ["対象", "台数", "項目", "金額USD", "確度", "根拠と条件"], rows)


def main(out):
    parts_list(out)
    cost(out)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "out")
