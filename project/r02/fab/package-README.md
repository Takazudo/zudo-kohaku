# Kohaku R02 試作データ一式

卓上灯Kohaku R02の試作用データです。**試作の製造候補で、製造承認ではありません。** 発注前の確認が残っていて、実機の試験は全てNOT RUNです。

名前に `CANDIDATE` が付くフォルダーとファイルは、鯉、水紋、文字の絵柄が候補の段階です。採用が決まるまで発注しません。

## 中身

| フォルダー | 内容 |
| --- | --- |
| [1-ring-pcba](./1-ring-pcba/) | 照明リング。基板のGerber（ZIPのまま渡す）、12灯（L12）と6灯（L6）のBOM、CPL、部品配置図 |
| [2-decorative-boards-CANDIDATE](./2-decorative-boards-CANDIDATE/) | 底絵基板と上枠基板のGerber（ZIPのまま渡す）とSTEP |
| [3-acrylic-CANDIDATE](./3-acrylic-CANDIDATE/) | アクリル円板。加工には [acrylic-engraving-side.dxf](./3-acrylic-CANDIDATE/acrylic-engraving-side.dxf) を使う。`top-view` は完成時の見え方 |
| [4-printed-parts](./4-printed-parts/) | 筐体、底ぶた、スペーサーのSTLとSTEP |
| [5-assembly](./5-assembly/) | [分解図](./5-assembly/exploded.svg)、[断面図](./5-assembly/section.svg)、組立のSTEP、[部品と別手配品](./5-assembly/parts-list.csv)、[費用](./5-assembly/cost.csv)、ERCとDRCの件数（`rules.json`）、機構の計算結果（`report.json`） |
| [source](./source/) | 編集できる原本と生成スクリプト。リポジトリと同じフォルダー構成 |

全ファイルの名前、サイズ、SHA-256は [FILES.csv](./FILES.csv) にあります。`sha256sum -c SHA256SUMS` で、展開したファイルを確かめられます。

## 先に読むもの

1. [発注時の指定、部品の向き、発注前の確認](./source/project/r02/fab/README.md)
2. [組立と電池交換の手順、材料と仕上げの条件](./source/project/r02/mechanics/README.md)
3. [照明リングの設計](./source/project/r02/ring/README.md)

KiCadの原本は `source/project/r02/ring/kicad/` と `source/project/r02/boards/` にあり、KiCad 10.0.9で開きます。

## このZIPだけでできること

`source/` で実行します。

```sh
python3 -B project/r02/fab/check_fab.py --unpacked   # 製造データを読み戻して照合する。Python 3.12以降
python3 -B project/r02/ring/check_ring.py            # 照明リングの基板を契約と照合する
bash project/r02/fab/verify.sh --unpacked            # 製造データを作り直して比べる。Dockerとuvが必要
```

次の作業には、[リポジトリ](https://github.com/Takazudo/zudo-kohaku)が必要です。

- `pnpm` で始まるコマンドと、設計を変えた後のZIPの作り直し
- `check_r02.py`。部品の根拠資料とサイトの文書も照合するが、このZIPには入っていない

このZIPを作った版は、リポジトリで次のように調べます。表示された一番古いコミットが、このZIPを記録した版です。

```sh
git log --oneline -S"$(sha256sum kohaku-r02-prototype-data.zip | cut -d' ' -f1)" -- project/r02/fab/manifest.json
```
