# Kohaku

Kohaku R01 prototype documentation project. Design verification and manufacturing are not yet complete.

ドキュメントの公開予定先は https://kohaku.zudolab.dev/ です。現在はまだ公開していません。

## 開発環境

作業手順と公開範囲は [circuit/WORKFLOW.md](circuit/WORKFLOW.md) にまとめています。
Node.js 26.15.0、pnpm 11.5.2、Python 3.10 以上を使用してください。
リポジトリのルートで次の順に実行します。

```sh
pnpm install --frozen-lockfile
pnpm circuit:doctor
pnpm circuit:check
pnpm circuit:generate
pnpm check
pnpm build
pnpm check:site
```

生成物の差分は `git diff --exit-code -- circuit/generated doc/src/content/docs/components`
で確認します。新規ファイルは `git status --short` で確認してください。
ローカルでの閲覧には `pnpm dev` を使用します。ビルド先は `doc/dist/` です。

## 初期化の記録

初期化時のみ Node.js 24.22.3 で空の一時ディレクトリから実行しました。
既存プロジェクトで再実行する必要はありません。

```sh
npx --yes create-zudo-circuit-doc@0.2.4 . --name zudo-kohaku --title Kohaku --library Kohaku --agent both --no-install --no-git --yes --runtime-spec 0.6.0
```

既存の README を保持して雛形を取り込み、両パッケージの Node.js 要件と依存関係を
[検証済みの構成](ZUDO_DEPS_PINS.md) に合わせてからロックファイルを生成しました。
