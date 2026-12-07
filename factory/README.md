# Factory (Kiro Factory Manual × Claude Code × GitHub Actions)

このディレクトリは、[Kiro Factory Manual](https://github.com/kirodotdev-labs/sample-kiro-factory-manual) を
Claude Code で動かすためのインスタンス一式です。Manual 本体は変更せず、インスタンス側の拡張だけで
カスタマイズしています。

| パス | 内容 |
|---|---|
| `manual/` | Manual 本体（git submodule、コミット `593e65e` に固定） |
| `instance/factory-config.json` | インスタンス設定（ボード＝この repo の Issues、ハーネス＝`claude-code`） |
| `instance/rules.md` | すべての実行に入るルール（PR ゲート、触ってはいけない場所、認証情報の扱い） |
| `instance/integrations/harness/claude-code/` | Claude Code ハーネス（kiro-cli の置き換え） |
| `instance/hosts/github-actions.json` | GitHub ホストランナー用のホストプロファイル |
| `instance/scripts/app_check.sh` | 検証シグナル：`app/` の lint と build |
| `dry-run.sh` | バンドルをレンダリングし、各ワーカーが実行するコマンドを表示（何も実行しない） |

## ドライラン

```
git submodule update --init
factory/dry-run.sh               # 全ワーカー
factory/dry-run.sh implement     # 1 ワーカーだけ
```

## 認証の方針

- モデル：Anthropic API の Workload Identity Federation（GitHub OIDC → 短命トークン）。`ANTHROPIC_API_KEY` は置かない。
- GitHub：専用の GitHub App のインストールトークンを、ワーカーごとの権限で発行する。

## 未決定事項

- **実行記録・リース・ワーカー状態の置き場所**：Manual が提供する保存先は `local`（ファイル）と
  `aws-cdk`（S3）だけです。現在は `local` にしており、ワークフローがジョブの前後で `stateDir`
  を復元・保存する前提です（保存先の候補：専用ブランチ、S3）。
- **ページの公開先**：現在は `disk`（ランナー上のファイル）で、人は見られません。
- **`botLogins`**：GitHub App 作成後に `<app slug>[bot]` に置き換えます。
