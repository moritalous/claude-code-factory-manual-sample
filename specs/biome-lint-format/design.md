# 設計: app に Biome（Lint / Formatter）を導入する

要件: [requirements.md](./requirements.md)
元 Issue: https://github.com/moritalous/claude-code-factory-manual-sample/issues/4

## 方針

Biome 2.6.10 を `app/` の devDependency に固定バージョンで追加し、フォーマッターと Lint（推奨プリセット）を有効にする。ESLint は残す。`lint` スクリプトを `eslint && biome check` に変え、CI のワークフローを変えずに Biome の検査を CI で強制する。

## 判断: ESLint を残す（R5、R7）

採用: ESLint を残し、Biome を併用する。

理由:
1. `eslint-config-next` 16.5.0 は `@next/eslint-plugin-next`、`eslint-plugin-react-hooks` ^7.1.0、`eslint-plugin-jsx-a11y`、`eslint-plugin-import`、`typescript-eslint` を依存に持つ（`npm view eslint-config-next@16.5.0 dependencies` で確認）。`app/eslint.config.mjs:L2-L3` はその core-web-vitals と typescript の設定を読み込む。
2. Biome 2.6.10 には `next` と `react` のドメイン（`noImgElement`、`noHeadElement`、`useGoogleFontDisplay`、`useExhaustiveDependencies`、`useHookAtTopLevel` など）がある。`package.json` の依存に `react` / `next` があると、Biome はこれらのドメインの推奨規則を自動で有効にする（「検証済みの事実」）。ただし、上記プラグインの規則をすべて置き換えるかはルール単位で照合していない（未検証）。置き換えると Next.js 固有の規則を失う可能性がある。
3. ESLint を残す変更は、後で `lint` スクリプトと devDependencies を変えるだけで置き換えに移れる（元に戻せる変更）。置き換えを先に行うと、失った規則を後から特定する作業が必要になる。

却下した案:
- **ESLint を Biome に置き換える**: devDependencies から `eslint`、`eslint-config-next` を外せるため依存が減る。理由 2 の未検証の欠落があるため採らない。
- **Biome をフォーマッター専用にし、Biome の Lint を無効にする**: ESLint と Lint 結果が重複しない。Issue は Biome を「Lint / Formatter」として導入することを求めているため採らない。汎用規則の重複（例: 未使用変数は ESLint の `@typescript-eslint/no-unused-vars` と Biome の `noUnusedVariables` の両方が報告する）が問題になった場合はこの案に移れる（`biome.json` の `linter.enabled` を `false` にする）。
- **Biome の `react` / `next` ドメインを自動有効のまま併用する**: Hooks と Next.js の規則が ESLint と Biome の両方で走る。`// eslint-disable-next-line react-hooks/exhaustive-deps` は Biome の `useExhaustiveDependencies` を抑制しないため、抑制のたびに `// biome-ignore` も必要になる（検証で確認）。Hooks の依存配列の抑制は日常的に書かれるため採らない。

採用した重複の扱い: Biome 側で `linter.domains` の `react` と `next` を `"none"` にし、React Hooks と Next.js 固有の規則は ESLint だけが検査する（AC2.7）。Biome の Lint は推奨プリセットのうちドメイン外の規則（`correctness`、`suspicious`、`a11y` ほか）を実行する。

## 変更するファイル

### `app/package.json`（R1、R4、R5、R6）

現状のスクリプト（`app/package.json:L5-L10`）を次のようにする。`dev`、`build`、`start` は変えない。

```json
"scripts": {
  "dev": "next dev",
  "build": "next build",
  "start": "next start",
  "lint": "eslint && biome check",
  "format": "biome check --write",
  "check": "biome check"
}
```

`devDependencies`（`app/package.json:L16-L25`）に `"@biomejs/biome": "2.6.10"` を追加する（`^` なしの固定）。

- `format` に `biome format --write` ではなく `biome check --write` を使う理由: `check` は書式に加えて Lint と import 整列（assist）も検査する。`format` が書式だけを直すと、import 順の違反が残り `format` 直後の `check` が失敗する（AC4.4 を満たさない）。`check --write` は安全な修正だけを適用し、unsafe な修正は適用しない。そのため、安全な修正を持たない Lint 違反は `format` の後も残り、`check` は非 0 で終わる（AC4.4）。
- `lint` は `check` と同じ `biome check` を呼ぶ。`npm run check` を経由しないのは、npm の出力が二重になるのを避けるため。

### `app/package-lock.json`（R1）

`npm install --save-dev --save-exact @biomejs/biome@2.6.10` で更新する。lock には `@biomejs/biome` と、optionalDependencies のプラットフォーム別バイナリ `@biomejs/cli-*` が入る。CI（ubuntu-latest、Node 22。`.github/workflows/app-ci.yml:L16`、`L26`）では `@biomejs/cli-linux-x64` が入る。

### 新規 `app/biome.json`（R2）

```json
{
  "$schema": "https://biomejs.dev/schemas/2.6.10/schema.json",
  "vcs": {
    "enabled": true,
    "clientKind": "git",
    "useIgnoreFile": true
  },
  "files": {
    "ignoreUnknown": true,
    "includes": [
      "**",
      "!.next",
      "!out",
      "!build",
      "!next-env.d.ts",
      "!public/**/*.svg"
    ]
  },
  "formatter": {
    "enabled": true,
    "indentStyle": "space",
    "indentWidth": 2
  },
  "linter": {
    "enabled": true,
    "rules": {
      "preset": "recommended"
    },
    "domains": {
      "react": "none",
      "next": "none"
    }
  },
  "assist": {
    "actions": {
      "source": {
        "organizeImports": "on"
      }
    }
  },
  "css": {
    "parser": {
      "tailwindDirectives": true
    }
  }
}
```

各設定の根拠:
- `vcs.useIgnoreFile: true`: `app/.gitignore`（`/node_modules`、`/.next/`、`/out/`、`/build`、`next-env.d.ts` ほか）を Biome の無視対象にする（AC2.4）。Biome は設定ファイルのあるディレクトリで ignore ファイルを探す。`app/.gitignore` があるため、リポジトリのルートが `app/` の親でも動く。検証時、ignore ファイルがないディレクトリでは `Biome couldn't find an ignore file` で終了した。
- `files.includes` の `!.next` ほか: `app/eslint.config.mjs:L9-L15` の無視対象と揃える。`.gitignore` と重複するが、ignore ファイルの内容が変わっても ESLint と揃うように明示する。
- `!public/**/*.svg`（AC2.5）: Biome 2.6.10 は SVG を検査し、`app/public/` の 5 ファイル（`file.svg`、`globe.svg`、`next.svg`、`vercel.svg`、`window.svg`）すべてで `lint/a11y/noSvgWithoutTitle` のエラーを出した。これらは create-next-app の静的アセットで、`<img>` / `next/image` から読み込まれる（`app/app/page.tsx:L7-L14`）。インライン SVG ではないため、この規則の対象として扱わない。
- `formatter.indentStyle: "space"`, `indentWidth: 2`: Biome の既定はタブ。既存コードはスペース 2 つ（`app/app/layout.tsx`、`app/tsconfig.json`）。既定のままでは全ファイルが書式違反になった。
- 引用符は Biome の既定（二重引用符）のままで既存コードと一致する。
- `css.parser.tailwindDirectives: true`（AC2.3）: 無効のままでは `app/app/globals.css:L8-L13` の `@theme inline` が `Tailwind-specific syntax is disabled.` のパースエラーになった。
- `package-lock.json` は Biome が「別ツールが扱う保護ファイル」として処理しない（`--verbose` で `is protected because is handled by another tool` を確認）。設定は不要（AC2.6）。
- `linter.domains` の `react` / `next` を `"none"`（AC2.7）: 自動有効を止め、Hooks と Next.js の規則を ESLint だけに任せる（「判断: ESLint を残す」の採用した重複の扱い）。
- `ignoreUnknown: true`: Markdown（`app/AGENTS.md`、`app/README.md`）や `favicon.ico` など Biome が扱えないファイルでエラーにしない。

## 検証済みの事実

2026-12-07 に、`app/` の main（`7ac0cb9`）のファイル（`app/`、`public/`、`*.ts`、`*.mjs`、`*.json`、`.gitignore`、`AGENTS.md`、`README.md`）を一時ディレクトリに複製し、git 管理下で Biome 2.6.10 を実行した。

- 上記の `biome.json` で `biome check .` は `Checked 10 files ... No fixes applied.` で終了コード 0。`biome.json` 以外のファイルに書式差分は出なかった（R3）。
- `tailwindDirectives` なし: `globals.css` でパースエラー。
- `!public/**/*.svg` なし: SVG 5 ファイルで `noSvgWithoutTitle` のエラー 5 件。

同日、実際のリポジトリ構成（git のルートが `app/` の親、`app/` に `npm ci` 済み、`@biomejs/biome@2.6.10` を `--no-save` で追加）で次を確認した。
- `domains` なしの上記設定で、引数なしの `biome check` は `Checked 10 files ... No fixes applied.` で終了コード 0。`next build` で `.next/` を作った後も同じ 10 ファイルで終了コード 0。`vcs.useIgnoreFile` はこの構成でも `app/.gitignore` を使う。
- `domains` なしでは、条件付きの `useState`、空の依存配列の `useEffect`（直前に `// eslint-disable-next-line react-hooks/exhaustive-deps`）、`<img>` を含むファイルに対し、`biome lint` が `lint/correctness/useHookAtTopLevel`、`lint/correctness/useExhaustiveDependencies`、`lint/performance/noImgElement` を報告した。ESLint の抑制コメントは Biome の報告を止めなかった。
- `domains` を `{"react": "none", "next": "none"}` にすると、同じファイルで上記 3 規則は報告されず、`noUnusedVariables` だけが残った。既存コードの `biome check` は終了コード 0 のまま。
- `return a == Number(b);` を含むファイルに `biome check --write` を実行すると、`noDoubleEquals`（unsafe な修正のみ）は直らず、続く `biome check` は終了コード 1（AC4.4）。

未検証:
- 実際の `npm install` 後の `package-lock.json` の差分と、CI 上での `npm ci` / `npm run lint` / `npm run build`。実装時に PR ゲートで確認する。
- Next.js の `next build` が Biome や `biome.json` を参照しないこと（`next build` は Next.js 16 で Lint を実行しない前提。実装時に `npm run build` の成功で確認する）。

## エラー処理

- `npm run lint`: `&&` で連結するため、ESLint が失敗すると Biome は実行されず非 0 で終わる。ESLint が成功し Biome が失敗した場合も非 0 で終わる（AC5.2、AC5.3）。
- `biome check` は違反があると非 0 を返し、ファイルを書き換えない（AC4.2）。
- 未対応のファイル種別は `ignoreUnknown` で無視する。

## 再利用の確認

新しい仕組みは Biome の設定ファイル 1 つと npm スクリプト 2 つ。
- 既存の仕組みで書式を検査する案: ESLint に stylistic 規則を足す方法がある。Issue が Biome の導入を求めているため採らない。
- CI での強制: 既存の `npm run lint`（`.github/workflows/app-ci.yml:L30`）を再利用し、新しい CI ステップを追加しない。`.github/workflows/` はファクトリーが変更できない（インスタンスの規則）。CI に独立した `npm run check` ステップを足したい場合は人が行う。

## テスト戦略

このリポジトリには自動テストがない（`app/package.json` に `test` スクリプトがない）。受け入れ条件は実装時にコマンドで確認し、結果を PR に書く。

1. `app/` で `npm ci && npm run lint && npm run build` が成功する。続けて `.next/` がある状態でもう一度 `npm run lint` を実行し、成功することと、Biome の検査ファイル数が `.next/` なしのときと同じことを確認する（AC1.2、AC2.4、AC5.4、AC6.1）。
2. `npx biome --version` が `2.6.10`（AC1.3）。
3. `npm run format` 後に `git status --porcelain` で `app/biome.json` 以外の差分がない（AC3.2、AC2.6）。
4. 一時的に `app/app/page.tsx` の 1 行を 4 スペースにし、`npm run check` と `npm run lint` が非 0、ファイル無変更を確認。`npm run format` で戻り、`npm run check` が 0（AC4.3、AC5.3）。続けて `== ` 比較を 1 つ入れ、`npm run format` の後も `npm run check` が非 0 で `noDoubleEquals` を報告することを確認する（AC4.4）。変更はコミットしない。
5. 一時的に `app/app/page.tsx` に条件付きの Hook 呼び出しを入れ、`npm run lint` が ESLint の段階で非 0（AC5.2）。同じ状態に `<img>` 要素も加えて `npm run check` を実行し、`useHookAtTopLevel` と `noImgElement` が報告されないことを確認する（AC2.7）。変更はコミットしない。

## 未決事項

1. **ESLint を残す判断**（上記）を eng が承認するか。置き換えを選ぶ場合に変わる部分: `lint` スクリプトを `biome check` にし、`eslint`、`eslint-config-next` を devDependencies から外し、`app/eslint.config.mjs` を削除し、`biome.json` の `linter.domains` の `"none"` 指定を外す（依存からの自動有効に戻す）か `"recommended"` にする。R5 の AC、AC2.7、R2 の AC2.4 の根拠（ESLint の無視対象）が変わる。
2. **`npm run lint` に書式検査を含めるか**。含めると、書式違反だけで CI が失敗する。含めない場合、Biome は CI で強制されず、人が `.github/workflows/app-ci.yml` に `npm run check` を足す必要がある。本 spec は「含める」を前提に書いている。「含めない」を選ぶ場合に変わる部分: `lint` スクリプトを `eslint` のまま残す、requirements.md の「望む結果」の CI 強制の文、AC5.1（Biome を実行しない）、AC5.3（削除）、テスト戦略 4 の `npm run lint` の確認。
3. **セキュリティ（サプライチェーン）**: `@biomejs/biome` は postinstall スクリプトを持たず、optionalDependencies のプラットフォーム別バイナリ（`@biomejs/cli-*`）を npm から取得する。固定バージョンと `package-lock.json` の integrity で取得物を固定する。セキュリティレビュアーがこの依存追加を承認するか。
