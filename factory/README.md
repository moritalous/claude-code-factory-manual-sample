# Factory (Kiro Factory Manual × Claude Code × GitHub Actions)

このディレクトリは、[Kiro Factory Manual](https://github.com/kirodotdev-labs/sample-kiro-factory-manual) を
Claude Code で、GitHub Actions 上で動かすためのインスタンス一式です。Manual 本体は変更せず、インスタンス側の
拡張だけでカスタマイズしています。

| パス | 内容 |
|---|---|
| `manual/` | Manual 本体（git submodule、コミット `593e65e` に固定） |
| `instance/factory-config.json` | インスタンス設定（ボード＝この repo の Issues、ハーネス＝`claude-code`、全ワーカー共通のモデル＝`integrations.harness.model`、タイムゾーン UTC） |
| `instance/rules.md` | すべての実行に入るルール（PR ゲート、触ってはいけない場所、認証情報の扱い） |
| `instance/integrations/harness/claude-code/` | Claude Code ハーネス（kiro-cli の置き換え） |
| `instance/hosts/github-actions.json` | GitHub ホストランナー用のホストプロファイル |
| `instance/scripts/app_check.sh` | 検証シグナル：`app/` の lint と build |
| `github-permissions.json` | ワーカーごとの GitHub App トークン権限 |
| `tools/plan.py` | ワークフローのスケジュール同期と、実行マトリクスの生成 |
| `tools/smoke.py`, `tools/summary.py` | セットアップ確認、ジョブサマリー出力 |
| `tools/guard.py` | Factory 自身の PR が、許可された設定以外の Factory を変更していないかの検査 |
| `tests/` | ハーネスと `plan.py` のテスト |
| `dry-run.sh` | バンドルをレンダリングし、各ワーカーが実行するコマンドを表示（何も実行しない） |

ワークフローは `.github/workflows/` にあります。

| ワークフロー | 役割 |
|---|---|
| `factory.yml` | ワーカーの実行（スケジュール、または手動実行） |
| `factory-guard.yml` | すべての PR で `tools/guard.py` を実行（main の必須チェックにする） |
| `factory-check.yml` | `factory/` 変更時のテスト、レンダリング、ドライラン、スケジュール整合チェック |
| `app-ci.yml` | `app/` の lint と build |

## 方針

- **認証はキーレス中心**：モデルは Anthropic API の Workload Identity Federation（GitHub OIDC → 短命トークン）。
  `ANTHROPIC_API_KEY` は置きません。GitHub は専用 GitHub App のインストールトークンを、ワーカーごとの
  権限（`github-permissions.json`）で毎回発行します。長期の秘密情報は App の秘密鍵 1 つだけです。
- **状態は保存しない**：Factory の作業状態は Issue のラベル・コメントと PR にあり、ランナーは使い捨てです。
  ワーカーの二重実行は `concurrency` で防ぎます。実行記録はジョブ内で捨て、ジョブサマリーには状態・時間・
  費用・要約 1 行だけを出します（trace は出しません）。
- **OIDC トークンの更新**：GitHub の OIDC トークンは約 5 分で失効し、1 回の交換にしか使えないため、
  実行中はバックグラウンドで 60 秒ごとにトークンファイルを書き換えます（Claude Code は更新のたびにファイルを読み直す）。
- **実行時間は 1 時間未満**：App トークンと Anthropic の短命トークンが 1 時間で切れるため、
  learn のタイムアウトは 50 分にしています（`plan.py` のテストが全ワーカーを検査します）。

- **Factory 自身の変更は 1 キーだけ**：Factory が Issue 経由で変更してよいのは
  `instance/factory-config.json` の `integrations.harness.model`（全エージェントワーカーのモデル）だけです。
  `rules.md` で指示したうえで、`factory-guard` が bot の作成した PR、または bot のコミットを含む PR を検査し、
  ほかの `factory/`、`.github/`、`.gitmodules` の変更や、設定ファイルのほかのキーの変更があれば失敗させます。
  ガードはベースブランチ側の `guard.py` を使うため、PR がガード自体を書き換えて通ることはできません。
  許可するキーを増やすときは、人が `tools/guard.py` の `EDITABLE` を変更します。

## セットアップ（人が行う作業）

1. **ブランチ保護**（main）：人のレビュー必須、"Dismiss stale pull request approvals when new commits are pushed"、
   "Require approval of the most recent reviewable push" を有効にし、App をバイパス対象に入れない。
   必須ステータスチェックに `guard`（`factory-guard` ワークフロー）を加える。
   design の仕様 PR マージのため "Allow auto-merge" を有効にする。
2. **GitHub App** を作成し、この repo にインストールする。権限は `github-permissions.json` の和集合
   （Contents / Issues / Pull requests / Actions: read & write、Checks / Commit statuses: read、Metadata: read）。
   Workflows 権限は付けない（Factory がワークフローを書き換えられないように）。
   `instance/factory-config.json` の `botLogins` を `<app slug>[bot]` に置き換える。
3. **Environment `factory`** を作成し、デプロイ可能ブランチを `main` に限定。シークレット
   `FACTORY_APP_PRIVATE_KEY`（App の秘密鍵）を登録する。
4. **Anthropic Console の Workload identity**（`platform.claude.com/keys/workload-identity` → Connect workload →
   GitHub Actions）でフェデレーションを作成する。issuer は `https://token.actions.githubusercontent.com`、
   audience は `https://api.anthropic.com`、subject は `repo:moritalous/claude-code-factory-manual-sample:environment:factory`
   （ジョブが Environment `factory` を使うため）。
5. **変数**（Environment `factory` に。`FACTORY_SCHEDULE_ENABLED` だけはリポジトリ変数）：`FACTORY_APP_CLIENT_ID`（App の Client ID）、
   `ANTHROPIC_FEDERATION_RULE_ID`（`fdrl_...`）、`ANTHROPIC_ORGANIZATION_ID`（UUID）、ルールが複数ワークスペースを
   対象にする場合は `ANTHROPIC_WORKSPACE_ID`（`wrkspc_...`）、任意で `ANTHROPIC_SERVICE_ACCOUNT_ID`（`svac_...`）、
   `ANTHROPIC_OIDC_AUDIENCE`（既定 `https://api.anthropic.com`）、`CLAUDE_CODE_VERSION`。
6. **ラベル**：スコープラベル `factory`、列ラベル `intake` / `review` / `release`、
   `manual/workers/common/vocabulary.md` のラベル。スコープラベルを自動で付けるテンプレートやワークフローは作らない。
7. **確認**：Actions から `factory` を手動実行（worker=`smoke`）→ Issue を 1 件作って `factory` ラベルを付け、
   worker=`triage`、item=<番号> で手動実行 → 結果を確認。
8. **スケジュール有効化**：リポジトリ変数 `FACTORY_SCHEDULE_ENABLED=true`。

## 開発

```
git submodule update --init
python3 -m unittest discover -s factory/tests      # テスト
factory/dry-run.sh [worker ...]                      # ドライラン
python3 factory/tools/plan.py schedule --bundle <bundle> --workflow .github/workflows/factory.yml
                                                     # スケジュール変更後にワークフローへ反映
```

## 既知の制約

- **ページ**：publishing は `disk`（ランナー上のファイル）のため、仕様レビューページや実装の説明ページは
  ジョブ終了とともに消えます。PR と Issue のコメントは残ります。
- **スケジュール**：GitHub Actions の cron は UTC で、遅延することがあります。
- **report / learn の実行統計**：実行記録を保存しないため、report は無効のまま、learn は実行統計なしで動きます。
