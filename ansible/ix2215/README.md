# Ansible: NEC IX2215 DHCP 静的リース管理

NEC IX2215 ルーターの DHCP profile / VLAN / SNMP 設定を管理する。
DHCP 静的リース (`fixed-assignment`) は `group_vars/all.yml` の `ix_dhcp_profiles` で
profile ごとに定義する。

## なぜ Ansible network_cli / cisco.ios を使わないのか

NEC IX シリーズには Ansible 公式の `network_os` プラグインが存在しない。  
`cisco.ios` も IX のプロンプト (`Router(config)#`) に対応しておらず、  
privilege escalation でエラーとなる (ansible.netcommon#315, cisco.ios#372)。

**Netmiko 4.6.0+ では `nec_ix` デバイスタイプが正式サポートされた**ため、  
本 Playbook は Netmiko Python ライブラリを経由して IX2215 に SSH 接続する。

## 構成

| 項目 | 値 |
|---|---|
| ルーター管理 IP | `192.168.0.254` (GigaEthernet2.0) |
| 接続方式 | Netmiko SSH (`nec_ix` デバイスタイプ) |
| DHCPプロファイル | `ix_dhcp_profiles` で管理 (`main`, `vlan10`, `vlan20`, `vlan30`, `vlan40`) |
| シークレット管理 | Bitwarden Secrets Manager (BSM) |

## セットアップ (初回)

### 1. BSM にシークレットを登録する

Bitwarden Secrets Manager (BSM) のプロジェクト `my-infra` に以下を登録:

| BSM シークレット名 | 値 |
|---|---|
| `IX2215_SSH_PASSWORD` | IX2215 の SSH パスワード (`miutaku` ユーザー) |

### 2. group_vars/all.yml を更新する

`bsm_ix2215_ssh_password_id` を実際の BSM シークレット ID に更新する:

```bash
# BSM シークレット一覧でIDを確認
BWS_ACCESS_TOKEN=<token> bws secret list | jq '.[] | {id, key}'
```

`group_vars/all.yml` を編集:
```yaml
bsm_ix2215_ssh_password_id: "取得したUUID"
```

### 3. MAC アドレスを Terraform output から取得して更新する

```bash
terraform -chdir=terraform/pve output -json home_k8s_nodes
terraform -chdir=terraform/pve output -json unifi_os_server_mac_addresses
```

出力された MAC アドレスを `group_vars/all.yml` の
`ix_dhcp_profiles[].fixed_assignments` に追加する。

### 4. 依存ライブラリをインストールする

```bash
cd ansible/ix2215
pipenv install
pipenv run ansible-galaxy collection install -r requirements.yml
```

## 実行方法

```bash
cd ansible/ix2215

# BWS_ACCESS_TOKEN を環境変数に設定してから実行
export BWS_ACCESS_TOKEN="<bwsのアクセストークン>"

# ドライラン (実際には変更しない — 現状確認のみ)
pipenv run ansible-playbook site.yml --check

# 適用
pipenv run ansible-playbook site.yml
```

## 静的リースを追加・変更したいとき

`group_vars/all.yml` の `ix_dhcp_profiles[].fixed_assignments` を編集する:

```yaml
ix_dhcp_profiles:
  - name: main
    fixed_assignments:
      - { ip: "192.168.0.140", mac: "aa:bb:cc:dd:ee:ff" }
```

- MAC は `aa:bb:cc:dd:ee:ff` 形式で記載する
- 既存エントリは変更しない (IP が一致する場合は MAC が変わっていれば上書き)
- 変更後は `ansible-playbook site.yml` を実行すれば IX2215 に反映される

## 設定を確認したいとき

```bash
# IX2215 に SSH して running-config を確認
ssh miutaku@192.168.0.254
Router# show running-config
```

`ip dhcp profile main` セクションに `fixed-assignment` 行が追加されていることを確認する。

## トラブルシューティング

```bash
# 接続確認 (ssh-keyscan は不要、パスワード認証)
ssh miutaku@192.168.0.254 show version

# スクリプト単体実行でデバッグ
export IX2215_HOST=192.168.0.254
export IX2215_USER=miutaku
export IX2215_PASSWORD=<password>
export DRY_RUN=true
export IX_DHCP_PROFILES_JSON='[{"name":"main","fixed_assignments":[{"ip":"192.168.0.126","mac":"aa:bb:cc:dd:ee:ff"}]}]'
export IX_DHCPV6_CLIENT_PROFILES_JSON='[]'
export IX_DHCPV6_SERVER_PROFILES_JSON='[]'
python3 scripts/configure_dhcp_profiles.py
```

## VLAN と機器名

| 名前 | VLAN / IX内部番号 | IPv4 |
|---|---:|---|
| MGMT | 10 | `192.168.10.0/24` |
| SERVER | 11 | `192.168.20.0/24` |
| IOT | 15 | `192.168.40.0/24` |
| CLIENT | 20 | `192.168.30.0/24` |
| WORK | 25 | `192.168.32.0/24` |
| GUEST | 31 | `192.168.31.0/24` |

VLAN番号は `GigaEthernet2.N`、dot1qタグ、bridge-group、`BVIN` で揃える。
既存のIPアドレスとDHCPプロファイル名は維持する。

### 切り替え

- IX・UniFi・PVEへコンソールからアクセスできることを確認し、設定を退避する。Terraform planでゲストのNICタグだけが変わることを確認する。
- IXからスイッチ、AP、PVEまで新しいタグを通す。SERVERの旧VLAN 20からすべての機器を移してから、20をCLIENTに割り当てる。UniFiのネットワーク名、SSIDの割り当て、アクセスポート、PVEの手動管理ゲストも合わせて確認する。
- IXの旧SERVERの `GigaEthernet2.20` と `BVI20`、旧CLIENTの `GigaEthernet2.30` と `BVI30`、旧IOTの `GigaEthernet2.4` と `BVI4` を現地コンソールで撤去する。旧WORKの `GigaEthernet2.32` と `BVI5` が残っていれば撤去する。旧IF名を参照する実機設定もあわせて移す。
- `site.yml --check` で差分を確認して適用する。旧IFの設定や新IFとの競合が残っている場合、通常実行は設定変更前に停止する。切り替え後にDHCP、SERVERへの疎通、Guestの分離を確認する。

### 仕事用 Wi-Fi

UniFi Networkで **WORK** を **Third-party Gateway / VLAN 25** として登録し、SSID `MIUTAKU-WORK` に割り当てる。IXのWORKは初期状態で停止。
会社宛の経路とDNSを設定し、MAP-E（`Tunnel3.0`）停止時に固定IP回線やSDCCに転送されないことを確認してから配信する。
