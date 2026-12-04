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

## 仕事用 VLAN 32 の準備

IX 側の候補は VLAN 32、`192.168.32.0/24`、ゲートウェイ `192.168.32.254`。
`Tunnel3.0` は JPIX MAP-E 用。IPv4 デフォルトルートは既存の `Tunnel0.0` を使う。
`BVI32` と `GigaEthernet2.32` は停止状態で、IPv4 は両方向拒否、IPv6 と DHCP binding は未設定。
既存の VLAN 31、Guest の DHCP/ACL、実機の Guest PBR はこの変更の対象外。

1. ローカルの端末から、既存手順で BSM を設定し、`pipenv run ansible-playbook site.yml --syntax-check` と
   `pipenv run ansible-playbook site.yml --check` を実行する。後者は IX に SSH 接続する。
   実機の VLAN 32、ブリッジグループ 32、サブネットの重複がないことを事前に確認する。
2. 設定を保護された場所へ退避し、ローカルコンソールを確保する。
   `pipenv run ansible-playbook site.yml` で準備設定を反映する場合は、既存ロールの差分も事前に確認する。
   `show map-e status` と `show interfaces Tunnel3.0` で稼働を確認する。
   実機設定や秘密を含むコマンド出力は共有しない。
3. 有効化用の変更では会社の VPN・業務サービスの正確な IPv4 宛先と許可ポート、
   および VPN 確立前に必要な DNS の宛先を定義する。DHCP では専用の許可済み DNS を配布する。
   IX の DNS プロキシ、管理アドレス、私設 LAN、会社の許可リスト外への通信を遮断する。
   許可した IPv4 の転送を `Tunnel3.0` に限定し、同トンネル経由以外は破棄する設定を検証してから
   DHCP binding と VLAN を有効化する。IPv6 の転送、RA と DHCPv6 は無効のままとする。
4. UniFi Network の Settings → Networks で Third-party Gateway の VLAN 32 を作成する。
   IX から AP までのポートで VLAN 32 をタグ付きで許可し、既存の Native VLAN と VLAN 31 の許可を維持する。
   Settings → WiFi で `MIUTAKU-WORK` を作成し、その Network に VLAN 32 を割り当てる。
   仕事端末専用の認証情報をコントローラー側で設定し、IX 側の有効化と合わせて配信する。
5. テスト端末で DHCP、会社 VPN、許可した DNS、会社宛の MAP-E 経路を確認する。
   社外宛、別の LAN、IX 管理、別の DNS、IPv6 は到達できないことを確認する。
   管理経路を確保した試験で、MAP-E 停止中に会社宛と DNS が固定 IP や SDCC へ流れないこと、
   Guest と通常 LAN の疎通が維持されることを確認する。
   切り戻す場合は SSID の配信を停止し、VLAN 32 の両インターフェースを停止する。
   VLAN 32 の定義を変数から削除しただけでは実機に残った設定は消えない。

[NEC の MAP-E 設定ガイド](https://jpn.nec.com/univerge/ix/Support/ipv6/v6plus-mape/) ·
[UniFi の VLAN 設定](https://help.ui.com/hc/en-us/articles/9761080275607-Creating-Virtual-Networks-VLANs) ·
[UniFi の SSID 設定](https://help.ui.com/hc/en-us/articles/26136823938583-Creating-UniFi-WiFi-SSIDs)
