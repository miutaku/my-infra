# Ansible: NEC IX3315

宅内 VLAN、DHCP、DNS、ACL、PBR、DDNS、VPN は [IX2215 の既存定義](../ix2215/group_vars/all.yml) を共用する。

| IX3315 | 接続先 | 設定 |
| --- | --- | --- |
| GE0 | UniFi PoE | 1GbE trunk |
| GE2 | ONU | 10GbE WAN |
| GE3 | SKS8300-4X4T | 10GbE trunk |

両 trunk で native LAN と tagged VLAN 10、11、15、20、25、31 を共用する。UniFi と SKS8300 で端末ポートの VLAN を割り当てる。native LAN の gateway `192.168.0.254`、DHCP、IPv6 設定は BVI1 に置く。ND proxy、IPv6 プレフィックス参照、DDNS、Tunnel0.0 と Tunnel1.0 の source も BVI1 を参照する。

## 実行

1. コンソールから SSH を有効化する。初回は稼働中の宅内 LAN から隔離し、GE1 に一時管理 IP を設定して操作端末から接続する。ONU・SKS8300 に RJ45 で接続する場合は GE2・GE3 の connector type を確認する。
2. IX3315 の SSH パスワードを Bitwarden Secrets Manager に登録する。回線、DDNS、VPN の既存シークレットを取得できる `BWS_ACCESS_TOKEN` を実行環境に設定する。
3. 共通の Pipenv 環境から実行する。初回は `ix3315_host` に一時管理 IP を指定する。

```bash
cd ansible/ix2215
pipenv install
pipenv run ansible-galaxy collection install -r requirements.yml
pipenv run ansible-playbook -i ../ix3315/hosts/prd ../ix3315/site.yml \
  -e 'ix3315_host=<管理IP>' -e 'bsm_ix3315_ssh_password_id=<UUID>' --check
```

確認後に `--check` を外して実行する。各 role は変更を装置へ保存する。切り替え後に GE2 と GE3 の 10GbE リンク、両 trunk の native LAN と VLAN、DHCP、IPv4/IPv6、トンネルを確認する。BVI1 の管理 IP で接続できることを確認したら、利用元がないことを確認して GE1 の一時管理設定を削除し、running-config と保存済み config から消えたことを確認する。
