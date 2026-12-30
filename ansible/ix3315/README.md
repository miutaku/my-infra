# Ansible: NEC IX3315

宅内 VLAN、DHCP、DNS、ACL、PBR、DDNS、VPN は [IX2215 の既存定義](../ix2215/group_vars/all.yml) を共用する。

| IX3315 | 接続先 | コネクタ | 用途 |
| --- | --- | --- | --- |
| GE0 | UniFi PoE | RJ45 | 1GbE trunk |
| GE2 | ONU | RJ45 | 10GbE WAN |
| GE3 | SKS8300-4X4T | SFP+ | 10GbE trunk |

GE0 と GE3 の trunk は、native LAN と tagged VLAN 10、11、15、20、25、31 を通す。UniFi と SKS8300 では、接続する端末に応じて各ポートに VLAN を割り当てる。

native LAN の gateway IP `192.168.0.254`、DHCP profile `main`、IPv6 は `BVI1` に設定する。WAN 側の ND proxy の対象と DDNS の送信元インターフェースには `BVI1` を指定する。DHCPv6-PD で取得したプレフィックスから、native LAN 用の /64 を `BVI1` に割り当てる。`Tunnel0.0` と `Tunnel1.0` の `tunnel source`、および `Tunnel1.0` の `ip unnumbered` にも `BVI1` を指定する。

## 実行

1. 初回は IX3315 を稼働中の宅内 LAN から切り離した状態で設定する。コンソールで SSH を有効にし、GE1 に一時的な管理 IP アドレスを設定する。Ansible を実行する端末から、その IP アドレスに SSH で接続できることを確認する。コンソールで `device GigaEthernet2` に `connector-type rj45`、`device GigaEthernet3` に `connector-type sfp` を設定し、保存する。
2. IX3315 の SSH パスワードを Bitwarden Secrets Manager に登録する。回線、DDNS、VPN の既存シークレットを取得できる `BWS_ACCESS_TOKEN` を環境変数に設定する。
3. `ansible/ix2215` の Pipenv 環境で Playbook を実行する。初回は `ix3315_host` に GE1 の一時的な管理 IP アドレスを指定する。

```bash
cd ansible/ix2215
pipenv install
pipenv run ansible-galaxy collection install -r requirements.yml
pipenv run ansible-playbook -i ../ix3315/hosts/prd ../ix3315/site.yml \
  -e 'ix3315_host=<管理IP>' -e 'bsm_ix3315_ssh_password_id=<UUID>' --check
```

`--check` の結果を確認し、適用する場合は `--check` を外して実行する。各 role は変更した設定を IX3315 に保存する。

切り替え後は、GE2 と GE3 が 10GbE でリンクしていることを確認する。両 trunk で native LAN と使用する VLAN の疎通、DHCP によるアドレス取得、IPv4・IPv6 の疎通、トンネル経由の疎通を確認する。

`BVI1` の管理 IP アドレスに SSH で接続でき、GE1 の一時的な管理 IP アドレスを使う端末や処理がなくなったら、GE1 の一時設定を削除する。設定を保存し、running-config と startup-config の両方から一時設定が削除されたことを確認する。
