# 要件: app に Biome（Lint / Formatter）を導入する

元 Issue: https://github.com/moritalous/claude-code-factory-manual-sample/issues/4

## 課題

`app/` の Next.js アプリは Lint に ESLint（`eslint-config-next`）だけを使い、フォーマッターを持たない（`app/package.json:L5-L10`、`app/package.json:L16-L25`）。コードの書式を検査・統一する手段がない。

## 望む結果

`app/` で Biome によるフォーマットと Lint を実行でき、書式の検査が `npm run lint` 経由で CI（`.github/workflows/app-ci.yml:L30`）でも強制される（design.md 未決事項 2 で eng が「含めない」を選ぶと、この文と R5 が変わる）。ESLint を残すか置き換えるかの判断と理由が実装 PR に書かれている。

## 範囲

- 対象: `app/package.json`、`app/package-lock.json`、新規 `app/biome.json`。
- 対象外: `.github/workflows/`、`factory/`、`.gitmodules`（ファクトリーは変更しない）。`app/eslint.config.mjs` は変更しない（ESLint を残す。design.md「判断: ESLint を残す」）。
- 既存ソース（`app/app/page.tsx`、`app/app/layout.tsx`、`app/app/globals.css` ほか）は Biome 2.6.10 の推奨設定 + 下記設定で書式差分がないことを確認済み。書式変更は発生しない見込み。

## 要件

### R1. Biome を devDependency として導入する

- AC1.1: `app/package.json` の `devDependencies` に `@biomejs/biome` が範囲指定なしの固定バージョン（`2.6.10`）で入っている。
- AC1.2: `app/package-lock.json` が更新され、`app/` で `npm ci` が成功する。
- AC1.3: `app/node_modules/.bin/biome --version` が `2.6.10` を表示する。

### R2. Biome の設定ファイル `app/biome.json` を置く

- AC2.1: `app/biome.json` が存在し、`$schema` が導入バージョンのスキーマ（`https://biomejs.dev/schemas/2.6.10/schema.json`）を指す。
- AC2.2: インデントはスペース 2 つ、文字列は二重引用符（既存コードの書式）。
- AC2.3: `app/app/globals.css` の Tailwind v4 構文（`@import "tailwindcss";`、`@theme inline { ... }`）がパースエラーにならない。
- AC2.4: ESLint の無視対象（`app/eslint.config.mjs:L9-L15` の `.next/**`、`out/**`、`build/**`、`next-env.d.ts`）と `app/.gitignore` の対象を Biome も検査しない。`node_modules/` 配下を検査しない。
- AC2.5: `public/` 配下の SVG（`app/public/*.svg`、5 ファイル）を検査しない。
- AC2.6: `package-lock.json` を書き換えない（`npm run format` 実行後も `git diff app/package-lock.json` が空）。
- AC2.7: Biome の `react` / `next` ドメインの規則（`useHookAtTopLevel`、`useExhaustiveDependencies`、`noImgElement` ほか）を実行しない。React Hooks と Next.js 固有の規則は ESLint だけが検査する。例: `app/app/page.tsx` に条件付きの Hook 呼び出しと `<img>` 要素を一時的に入れても、`npm run check` はこれらを報告しない。

### R3. 既存コードで `npx biome check` が通る

- AC3.1: `app/` で `npx biome check` が終了コード 0 で終わる。
- AC3.2: main の既存ソースに対して `npm run format` を実行しても、`app/biome.json` 以外のファイルに差分が出ない。差分が出る場合は、その差分を実装 PR に含め、PR 本文に対象ファイルを列挙する。

### R4. npm スクリプト `format` と `check`

- AC4.1: `npm run format` が書式の修正と Biome の安全な自動修正（import 整列を含む）をファイルに書き込む。
- AC4.2: `npm run check` は検査のみ行い、ファイルを書き換えない。違反がなければ終了コード 0、あれば非 0。
- AC4.3: `app/app/page.tsx` の 1 行のインデントを 4 スペースに変えると、`npm run check` は非 0 で終わり、ファイルは変わらない。続けて `npm run format` を実行すると元の書式に戻り、`npm run check` は 0 で終わる。
- AC4.4: `npm run format` の直後に `npm run check` を実行すると、書式違反と import 整列の違反は報告されない。安全な修正を持たない Lint 違反（unsafe な修正だけを持つ規則、例: `lint/suspicious/noDoubleEquals`、または修正を持たない規則）は `format` で直らず、`check` は非 0 で終わる。

### R5. `npm run lint` が ESLint と Biome の両方を実行する

- AC5.1: `npm run lint` は ESLint を従来どおり実行し（`app/eslint.config.mjs` は無変更）、続けて Biome の検査（R4 の `check` と同じ規則）を実行する。
- AC5.2: ESLint がエラーを出すと `npm run lint` は非 0 で終わる。例: `app/app/page.tsx` で条件分岐内で React Hook を呼ぶ（`react-hooks/rules-of-hooks`）。Biome はこの違反を報告しない（AC2.7）。
- AC5.3: Biome の検査が失敗すると `npm run lint` は非 0 で終わる。例: AC4.3 のインデント違反。
- AC5.4: main の既存コードに対して `npm run lint` は 0 で終わる。

### R6. ビルドが引き続き通る

- AC6.1: `app/` で `npm ci && npm run lint && npm run build` が成功する。
- AC6.2: `npm run dev` / `npm run build` / `npm run start` のスクリプトは変わらない。

### R7. 判断と理由を実装 PR に書く

- AC7.1: 実装 PR の本文に「ESLint を残す」判断と理由（design.md「判断: ESLint を残す」の内容）が書かれている。
- AC7.2: 実装 PR の本文に、追加した依存（`@biomejs/biome` とプラットフォーム別バイナリ `@biomejs/cli-*`）が列挙されている。

## 変わらないこと

- アプリの描画結果とビルド成果物。
- `.github/workflows/app-ci.yml` の内容（CI は引き続き `npm ci` / `npm run lint` / `npm run build` を実行する）。
- `app/eslint.config.mjs` と ESLint の規則セット。
