# Development application server

`dev-app-server` (`192.168.11.101`) の追加パッケージとホスト設定を管理する
Ansible playbook。

管理対象は次のとおり。

- Docker、Kubernetes、Azure、HashiCorp、ChromeのAPTリポジトリ
- 開発・ブラウザ・動画・Kubernetes関連のAPTパッケージ
- Helm snap
- Packer、D2、uv/uvx、BWS、kubectx/kubens、talosctl（バージョンとSHA-256を固定）
- Codex CLI（完全な公式パッケージをバージョンとSHA-256で固定）
- Pipenv、virtualenv、OCI CLI、Mermaid CLI、Bitwarden CLI
- Docker/node exporterサービス、unattended-upgrades、bash環境、OCI CLI設定
- `scripts/setup-kubeconfig`の配布

秘密値はBitwarden Secrets Manager (BSM)から実行時に取得し、リポジトリには
保存しない。実行端末には`bws`と`BWS_ACCESS_TOKEN`が必要。

```bash
cd ansible/dev-application-server
export BWS_ACCESS_TOKEN='...'
ansible-playbook site.yml --check --diff
ansible-playbook site.yml
```

## Codex CLI

ホスト共通のCLIとして、公式の完全なパッケージ（実行時リソースを含む）を
root所有の`/opt/codex/<version>`へ配置し、`/usr/local/bin/codex`から参照する。
`group_vars/all.yml`の`codex_version`、`codex_archive_sha256`、
`codex_binary_sha256`を更新してバージョンを管理する。
ユーザー領域へ公式インストーラーを手動実行する運用にはしない。

Codexだけの反映にはBSMの認証は不要。

```bash
cd ansible/dev-application-server
ansible-playbook codex.yml --check --diff
ansible-playbook codex.yml
```

既存の`~/.local/bin/codex`が公式standalone installerのコマンドリンクなら削除し、
管理済みのコマンドへ移行する。変更後、既存のシェルでは`hash -r`を実行する。
古いSnap版が残っている場合も`/usr/local/bin`を`/snap/bin`より優先する。
`type -a codex`と`codex --version`で解決先を確認する。

`~/.codex`内の認証情報、設定、会話履歴、ペアリング情報は保持する。
`codex-remote-control.service`を有効化し、OS起動時に`miutaku`ユーザーで
`codex remote-control start`を実行する。ログインは不要。起動失敗時は30秒後に再試行する。
認証とペアリングは事前に対象ユーザーで完了しておく。

サービスは`Type=oneshot`と`RemainAfterExit=yes`を使い、daemonの実行・更新は
Codex標準機能に任せる。`active (exited)`は起動コマンドの成功を示し、
daemonの稼働状態は`codex app-server daemon version`で確認する。
サービス停止ではdaemonを停止しない。手動停止には対象ユーザーで
`codex remote-control stop`、再開には`sudo systemctl restart codex-remote-control`を使う。

```bash
systemctl status codex-remote-control.service
journalctl -u codex-remote-control.service
codex app-server daemon version
```

VS Code拡張同梱版や公式インストーラーの旧パッケージキャッシュは保持する。
ユーザー領域のapp-server daemon用パッケージはCodexが管理し、
このCLI本体のバージョン固定とは別になる。

## 自動更新と再起動

Discordからの延期・日時指定・保留、およびPVEの自動更新・承認付き再起動は
[host-maintenance](../host-maintenance/README.md)で管理する。
`dev_reboot_controller_enabled: true`の場合は、以下の旧ローカル通知・再起動timerを無効にする。
パッケージの18時台の自動更新はこのplaybookで継続する。

APTパッケージは毎日18:00〜18:15（サーバーのAsia/Tokyo時刻）に自動更新を開始する。
Ubuntuの標準セキュリティ更新に加え、通常の`-updates`と、設定済みのDocker、
Kubernetes、Azure CLI、HashiCorp、Googleのリポジトリも対象とする。
`-proposed`や`-backports`は自動更新の対象へ追加しない。

19:00に`/run/reboot-required`を確認し、必要な場合だけDiscordへ翌朝05:00の
再起動予定を通知する。送信成功後に予定を保存し、翌朝05:00に同じ起動セッションで
再起動が引き続き必要な場合だけ再起動する。
ログイン中のユーザーがいても再起動するため、実行中の開発作業は中断される。

更新が19:00を過ぎた場合は次の19:00の通知へ持ち越す。
通知に失敗した場合（最大3回試行）も自動再起動を許可せず、次の19:00に再試行する。
手動再起動した場合は古い通知を無効化する。停止中に逃した通知・再起動は後追い実行しない。
`unattended-upgrades`自体の自動再起動は無効にし、通知と連動したsystemd timerで実行する。
時刻と対象リポジトリは`group_vars/all.yml`で管理する。
OSのリリースアップグレード、およびAnsibleでバージョン固定した手動導入CLIは対象外。

自動更新設定だけを反映する場合も、Discord WebhookをBSMから取得するため
`bws`と`BWS_ACCESS_TOKEN`が必要。通知先はBSMの`REBOOT_NOTIFY_WEBHOOK`を使い、
シークレット名は`dev_reboot_webhook_secret`で指定する。
Webhookはroot専用ファイルに保存し、systemdの`LoadCredential`で通知処理へ渡す。
再起動予定は`/var/lib/dev-app-maintenance/reboot-plan.json`で管理する。

```bash
ansible-playbook maintenance.yml --check --diff
ansible-playbook maintenance.yml
```

確認には`systemctl list-timers 'apt-daily*' 'dev-app-reboot*'`、`apt-config dump`、
`sudo unattended-upgrade --dry-run --debug`を使う。
更新履歴は`/var/log/unattended-upgrades/unattended-upgrades.log`へ記録される。
通知結果は`journalctl -u dev-app-reboot-notify.service`、再起動判定は
`journalctl -u dev-app-reboot.service`で確認できる。

ガード処理のテストはリポジトリルートから実行する。

```bash
python3 -B -m unittest discover -s ansible/dev-application-server/tests -v
```

OCIの2プロファイルは既存の`OCI_*`、`PRD_OCI_*` BSM secretsを使う。
個人・セッション単位の認証キャッシュ（Azure、GitHub、Docker registry、
Cloudflare、Terraform）、kubeconfig、各プロジェクトの`.env`は再生成できないため
管理対象外。`talosconfig`もこのplaybookでは配布しない。

バージョン更新時は`group_vars/all.yml`のバージョンと公式release assetの
SHA-256を同時に更新する。

## ステージングの GitHub Actions ランナートークン

`oke-runner-token-sync.timer` は Bitwarden Secrets Manager の `my-infra`
プロジェクトから `GITHUB_MY_INFRA_RUNNER_PAT` を毎日取得し、`oke-cloud` の
`arc-runners/github-my-infra-runner` に同期する。管理ホストの既存の
`~/.config/bws/environment` と `~/.kube/config` を使う。通常の同期は
対象 Secret の取得・更新だけを許可された Kubernetes ServiceAccount として実行する。

初回のセットアップや Secret の再作成時は、管理ホストで以下を実行する。
ServiceAccount と権限は Argo CD Application `oci-arc-runners-config` で管理する。
`runner-token-ids.json` には Bitwarden の項目 ID とプロジェクト ID をそれぞれ
`runner_token_item_id` と `runner_token_project_id` に設定する。

```bash
cd ansible/dev-application-server
ansible-playbook -c local oke-runner-token-sync.yml -e @runner-token-ids.json
/usr/local/sbin/sync-oke-runner-token --bootstrap
sudo systemctl start oke-runner-token-sync.service
```

トークンのローテーション時は Bitwarden の既存項目の値を更新し、同期サービスを
起動する。ステージングの実行確認には、`my-infra` の GitHub Actions から
`Staging Kubernetes runner check` を手動で実行する。

Actions Runner Controller 0.14.2 で設定変更後に `oke-home-k8s-admin` が
`Outdated` のまま停止した場合は、ランナーの Pod、EphemeralRunnerSet、リスナーが
削除され、`runner-scale-set-id` アノテーションも消えていることを確認する。
その状態で対象 AutoscalingRunnerSet の status を `Pending` に戻すと、
コントローラーが再登録する。
[既知の不具合](https://github.com/actions/actions-runner-controller/issues/4596)

## ステージングの Cloudflare Tunnel トークン

`oke-tunnel-token-sync.timer` は Bitwarden Secrets Manager の `my-infra`
プロジェクトから `CLOUDFLARE_OKE_TUNNEL_TOKEN` を毎日取得し、`oke-cloud` の
`cloudflared/cloudflared-oke-tunnel` に同期する。更新前にトークンの Tunnel ID
を照合する。通常の同期は、この Secret の取得・更新だけを許可された
Kubernetes ServiceAccount で実行する。

初回のセットアップや Secret の再作成時は、管理ホストで以下を実行する。
`tunnel-token-ids.json` に `tunnel_token_item_id`、`tunnel_token_project_id`、
`cloudflare_tunnel_id` を設定する。ServiceAccount と権限の管理元は
Argo CD Application `oci-cloudflared`。

```bash
cd ansible/dev-application-server
ansible-playbook -c local oke-tunnel-token-sync.yml -e @tunnel-token-ids.json
/usr/local/sbin/sync-oke-tunnel-token --cloudflared --bootstrap
sudo systemctl start oke-tunnel-token-sync.service
```

ローテーション時は Bitwarden の既存項目を更新して同期サービスを起動する。
Secret の環境変数を再読み込みするには `cloudflared` のローリング更新を行い、
新しい Pod が `/ready` に成功することを確認する。
