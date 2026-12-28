# R02 3D表示用モデル

サイトの3D表示に使うモデルを、KiCadとCadQueryの原本から作ります。**表示専用で、製造や寸法確認には使えません。**

| 生成物（`doc/public/r02/`） | 原本 | 使うページ |
| --- | --- | --- |
| `ring.glb` | `../ring/kicad/kohaku-ring.kicad_pcb` | 照明リング、組立 |
| `lamp.glb` | `../mechanics/model.py`、`../mechanics/artwork.py` | 組立 |
| `light-path.glb` | 同上。LED D1の位置で切った断面 | 組立 |

```sh
project/r02/viewer/build.sh   # 作り直す
pnpm cad:views                # 作り直して、保存済みのファイルと一致するかだけを確かめる
```

DockerとuvがあるLinuxで動きます。CIでは実行しないので、リング、機構、契約を変えたら手動で作り直します。

ファイルが変わったら、`verification/hosting/models.sha256` も更新します。一致しないファイルは公開前の検査が拒否します。

```sh
(cd doc/public && sha256sum r02/*.glb) > verification/hosting/models.sha256
```

- 座標は契約の `frame.mechanical` を、上が+Yの向きに変えたものです。`ring.glb` と `lamp.glb` は同じ原点なので、そのまま重なります。
- 部品の名前は `D1~window` のように「部品~部位」です。画面のレイヤー、シーン、説明は `doc/src/r02-stages.tsx` にあります。
- `ring.glb` のレジストとシルクは、画面のちらつきを防ぐため、基板から0.1 mm前後浮かせています。
- 色は見分けるためのものです。LED、J1、電池ケース、プラグ、電線は外形や経路だけの仮モデルです。
- 電池、スポンジ、脱落防止ワッシャーは原本のモデルにないため、表示されません。
