# R02 製造データ（工程D）

確定した回路図、基板、機構から作った、JLCPCB向けの試作データです。**試作の製造候補で、製造承認ではありません。** JLCPCBへのアップロード、見積もり、発注はしていません。DFM、部品配置図での確認、実機の試験は全てNOT RUNです。

## 渡すファイル

`python3 -B project/r02/fab/pack.py` で、次のZIPを `.circuit-cache/r02-fab/` に作ります。ZIPと、まとめたZIPの中の全ファイルのサイズとSHA-256は、リポジトリの `manifest.json` にあります。

| 用途 | ファイル |
| --- | --- |
| 照明リングの基板 | `kohaku-r02-ring-gerber.zip` |
| 照明リングの実装 | [L12-bom.csv](./out/ring/L12-bom.csv) と [L12-cpl.csv](./out/ring/L12-cpl.csv)（12灯）、または [L6-bom.csv](./out/ring/L6-bom.csv) と [L6-cpl.csv](./out/ring/L6-cpl.csv)（6灯） |
| 装飾基板2枚（候補） | `kohaku-r02-bottom-art-gerber-CANDIDATE.zip`、`kohaku-r02-top-frame-gerber-CANDIDATE.zip` |
| アクリル、3Dプリント、組立図、編集原本を含む全部 | `kohaku-r02-prototype-data.zip` |

- 組立図: [L12の部品配置](./out/ring/L12-assembly.svg)、[L6の部品配置](./out/ring/L6-assembly.svg)、[分解図](./out/assembly/exploded.svg)、[断面図](./out/assembly/section.svg)。手順は[機構のREADME](../mechanics/README.md)
- 部品と別手配品: [parts-list.csv](./out/parts-list.csv)
- 費用: [cost.csv](./out/cost.csv)

鯉、水紋、文字の絵柄は候補で、採用は未決定です。名前に `CANDIDATE` か `candidate` が付くデータは、採用が決まるまで発注しません。照明リングには絵柄がないため、先に試作できます。

## 発注時の指定

| 項目 | 照明リング | 装飾基板2枚（候補） |
| --- | --- | --- |
| 層、厚さ、銅 | 2層、1.6 mm、1 oz | 2層、1.6 mm、1 oz |
| 外形 | 160×160 mm（捨て板込み） | 142×142 mm |
| 面付け | 自分で面付け済み。1面に1台、設計は1種類 | なし |
| レジスト、文字 | 緑、白（R01と同じ） | 黒、白 |
| 表面処理 | 鉛フリーHASL（R01と同じ） | ENIG 1 µin |
| 注文番号の印字 | 位置を指定（`JLCJLCJLCJLC` を捨て板に配置） | 位置を指定（裏面） |
| 実装 | **Standard PCBA**、片面、Top面 | なし |
| BOMとCPLの扱い | 捨て板込みの完成データとしてそのまま使う | — |
| Confirm Parts Placement | **Yes。自動確定なし** | — |

- Economicは、LEDの推奨温度を超えるので選びません。理由は契約の `assembly` にあります。
- 12灯と6灯は基板が同じで、BOMとCPLだけが違います。両方作る場合は、実装の注文が2件になります。
- 6灯版では、付けない部品のパッドにもはんだペーストが載ります。ステンシルを共用するためで、動作には影響しません。
- リングの側面は外から見えます。黒いレジストにもできますが、費用の差は未確認です。

## 部品の向き（O8）

CPLの角度は、JLCPCBの部品ライブラリの向きに合わせました。EasyEDAの公開ライブラリから端子の位置と極性を取り出し（[jlc-library.json](./jlc-library.json)）、CPLの座標と角度で置いた端子が、出力したGerberのどのネットに載るかを全部品で確かめています。

| 部品 | KiCadからの補正 | 結果 |
| --- | ---: | --- |
| D1–D12 | 0° | カソードがGND、発光面が中心を向く。パッド番号はメーカー図と逆だが、極性は合う |
| D13 | 0° | カソードがVLED |
| J1 | **180°** | 1番がBAT+。補正しないと逆向きになる |
| R1–R12 | 0° | 極性なし |

端子とランドの中心のずれは最大0.12 mmです。残る不確かさが二つあります。

- J1の座標は、パッド全体の中心です。JLCPCBがライブラリの原点を使う場合は、径方向に約0.65 mmずれて表示されます。
- これは公開ライブラリとの照合です。工場の配置データではないため、**O8は部品配置図を見るまで未確認のまま**です。

## 発注前の確認

止まっている項目が残る間は発注しません。

### 照明リング

- [ ] **O1** 電池ケース（112666）の現物1個で、赤線がJ1の1番につながり、正極であることをテスターで確かめる
- [ ] **O4** 中央が空いたリングを支えられるか、治具が必要かをJLCPCBに確認する
- [ ] **O5** 吸着キャップのないJ1（C160352）を自動実装できるか、DFMで確認する。手はんだ扱いになる場合は費用と品質を見直す
- [ ] **O7** 4部品の在庫、区分、単価、LEDの納入仕様を発注の直前に取り直す
- [ ] **O8** 部品配置図を配置図のSVGと並べ、D1–D13のカソードとJ1の1番を照合してから確定する
- [ ] Gerberの表示画面で、外形、中央の穴、8本の溝、58個の非めっき穴（3.4 mmが6、2.0 mmが4、0.6 mmが48）を確かめる
- [ ] 12灯と6灯のどちらを何台作るか、捨て板を付けたまま受け取るかを決める

### 装飾基板、アクリル、筐体

- [ ] 鯉、水紋、文字の採用を決める。変える場合は下の手順で作り直す
- [ ] 照明リングと黒い仮板で、光り方を先に見る
- [ ] **O2** 電池ケースのつまみ、カバー、外形を測り、`mechanics/params.json` に入れて作り直す
- [ ] **O3** 電池ケースの現物と実装済みのJ1で、プラグをつまんで抜けることと、抜く力を確かめる。底絵基板の外形が決まるので、済むまで底絵基板を発注しない
- [ ] 底ぶたのねじの脱落防止ワッシャーを選ぶ。合う品番が見つかっていない
- [ ] 電池の警告表示とON/OFF表示を決める。まだ設計に入っていない
- [ ] アクリルと3Dプリントの加工先に、[材料と仕上げ](../mechanics/README.md#材料と仕上げ)の条件を渡す

### 届いた後（NOT RUN）

- [ ] 捨て板を外した後の縁とそり、円板の板厚とすき間（O9）。J1の抜き差し（O3）は、装飾基板を発注する前に済ませる
- [ ] 底ぶたを閉めるとき、前側のスポンジがはがれたり、めくれたりしないか
- [ ] 電流、明るさ、むら、電池の持ち、6灯との比較（O6）
- [ ] 組立、強度、落下、電池の安全、外観

## 費用の見方

[cost.csv](./out/cost.csv) は契約の単価から計算した内訳です。見積もりではありません。

| 照明リングの実装費と部品代（USD、基板代を除く） | 5台 | 20台 |
| --- | ---: | ---: |
| 12灯 | 48.16 | 70.13 |
| 6灯 | 46.24 | 62.44 |

治具費16.42が加わる可能性があります。StandardとEconomicの差が14.93未満なら不足分の手数料がかかりますが、契約の単価では差が26.51（5台）と32.41（20台）なので、この計算では0です。捨て板付きの基板代、送料、税、アクリルと3Dプリントの加工費は未見積です。

## 作り直す

```sh
pnpm cad:fab           # 固定版ツールで作り直し、保存済みのファイルと比べる
pnpm cad:fab --write   # 設計や絵柄を変えた後、保存済みのファイル、export.json、manifest.json、ZIPを更新する
```

DockerとuvがあるLinuxで動きます。絵柄を変えるときは、先に機構のREADMEの手順で装飾基板とアクリルを作り直します。

`check_fab.py` はKiCadなしで動き、CIでも実行します。[export.json](./export.json) に、製造データと、その元になった設計ファイルのSHA-256を記録しています。更新するのは `pnpm cad:fab --write` だけです。設計、契約、生成スクリプトを変えて製造データを作り直していない場合は、`check_fab.py` も `pack.py` も失敗します。それ以外の `project/r02/` のファイル（文書など。`viewer/` を除く）を変えた場合は、`python3 -B project/r02/fab/pack.py` で `manifest.json` を更新します。

| ファイル | 役割 |
| --- | --- |
| `build_fab.py` | ERCとDRCの後、Gerber、ドリル、BOM、CPLを出力する |
| `drawing.py` | 組立図を作る |
| `lists.py`、`purchase.json` | 部品と費用の一覧を作る |
| `pack.py`、`package-README.md` | ZIPと `manifest.json` を作る。`package-README.md` はまとめたZIPの案内になる |
| `check_fab.py`、`test_check_fab.py` | 出力を読み戻して契約と照合する。壊したデータを拒否することも確かめる |

KiCadが出力した外形線は、端点が最大約90 nmずれることがあります。このままだと、一部のGerber表示ツール（tracespace、gerbonara）で溝や開口が崩れて見えます。`build_fab.py` で端点をそろえ、tracespaceの表示で3枚とも正しい形になることを確かめました。寸法への影響はありません。

出力した日時は、同じ内容なら同じSHA-256になるように固定値へ置き換えています。

## 根拠

- [BOMとCPLの準備](https://jlcpcb.com/help/article/advice-for-bom-and-cpl-files-preparation)、[KiCadからの出力](https://jlcpcb.com/help/article/how-to-generate-the-bom-and-centroid-file-from-kicad)、[Gerberの設定](https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9)
- [面付けデータのBOMとCPL](https://jlcpcb.com/help/article/common-bom-and-cpl-matching-issues-and-explanations)、[捨て板とフィデューシャル](https://jlcpcb.com/help/article/how-to-add-edge-rails-fiducials-for-pcb-assembly-order)
- [CPLの角度は反時計回りが正](https://jlcpcb.com/help/article/pick-place-file-for-pcb-assembly)、[Mid X / Mid Yはパッドの中心](https://prodocs.easyeda.com/en/pcb/export-pick-and-place-file/)、[配置の確認とシルクの優先](https://jlcpcb.com/help/article/how-to-check-and-confirm-parts-placement-before-assembly)
- [実装料金](https://jlcpcb.com/help/article/pcb-assembly-price)（2026-10-22更新）
