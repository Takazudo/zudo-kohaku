# R02 CADツールチェーン

照明リング・装飾PCB・機構の設計と製造データ生成に使うツールの固定版です。版の正本は [toolchain.json](./toolchain.json) と [requirements-cad.txt](./requirements-cad.txt)。

| 用途 | ツール | 固定方法 |
| --- | --- | --- |
| 回路図・PCB・ERC/DRC・製造出力 | 公式KiCad 10.0.9（`kicad/kicad` の `10.0.9-full`） | Dockerイメージのdigest |
| 機構・アクリル・STEP/STL/DXF/SVG | CadQuery 2.8.0、ezdxf 1.4.5（Python 3.12） | 依存を含むハッシュ付きrequirements |

## 使い方

DockerとuvがあるLinux（amd64）で使います。Dockerデーモンが起動していなければ先に起動します。クラウドのコンテナでは `dockerd` を手動で起動する必要がありました。

```sh
pnpm cad:smoke                                   # ツールの動作確認
circuit/toolchain/kicad.sh kicad-cli version     # 固定版KiCadでコマンドを実行
circuit/toolchain/cad-python.sh path/to/model.py # 固定版CadQueryでスクリプトを実行
```

`kicad.sh` はネットワークなしでリポジトリだけをマウントし、KiCad付属の標準ライブラリ表を用意します。リポジトリの外では実行できません。出力先もリポジトリ内にします。外に書いたファイルはコンテナと一緒に消えます。標準入力も渡すので、`while read` のループ内では `</dev/null` を付けます。付けないと残りの行が読み捨てられます。

## KiCad 10を選んだ理由

- 6灯/12灯をKiCadのバリアントとして1つの設計に持てる。`--variant` でBOM・CPL・STEPを出し分けられる。9.0.9のCLIには `--variant` がない。
- `-full` イメージには標準の3Dモデルが入っていて、部品つきのSTEPを出力できる。9.0.9の固定イメージには3Dモデルがない。

10で保存した基板とフットプリントは9.0.9では開けません。`zudo-circuit-doc` の既定のプレビューは9.0.9なので、`circuit.config.ts` でCADを有効にするときは `previewRenderer` の `image` と `version` をこの固定版に合わせます。`layers` の `F.Fabrication` はKiCadでは無効な名前なので、`F.Fab` に変えます。

## `cad:smoke` が確かめること

- 小さな試験用基板でERC・DRC・回路図との照合が0件になること。ラベルを消した回路図と、部品をずらした基板では失敗すること
- Gerber、ドリル穴数、CPLとBOMの部品集合の一致（全実装と一部DNPの両方）
- 部品つきSTEPをCadQueryで読み戻せること。干渉体積の計算と、STEP/STL/DXF/SVGの出力

試験用基板はKohakuの設計データではありません。この確認は、設計・製造・実機の合格を意味しません。

## 製造データを作るときの注意

- KiCadの出力には日時が入るため、再生成したファイルのSHA-256は一致しません。Gerber・ドリル・CPL・BOMは日時を除いて比べます。
- STEPは色情報の並び順も変わるため、形状（体積・重心・ソリッド数）で比べます。
- STEP出力は同じフォルダーで並列に実行すると失敗します。1つずつ実行します。
- STEPの基板厚は、既定の設定では1.6 mmではなく1.51 mmになりました。積み上げ寸法には基板の公称厚を使います。
- CadQueryの `section()` をそのままDXFに出すと、エラーなしで空のファイルになります。面（`faces(...)`）を出力し、読み戻して図形数を確かめます。
- バリアントのBOM・CPLには `--variant` と `--exclude-dnp`、STEPには `--variant` と `--no-dnp` を必ず組で指定します。`--variant` だけでは未実装の部品も出力されます。
