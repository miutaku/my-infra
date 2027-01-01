# Ansible: NEC IX2215

IX2215はIX3315のIPv4 VRRPバックアップとして動作する。GE0をモバイル回線のホームルーターにRJ45で接続する。GE0はDHCPでWANのアドレスとデフォルトルートを取得し、NAPTで宅内LANからのIPv4通信を転送する。

GE2のLAN trunkはnative LANとVLAN 10、11、15、20、25を通す。各セグメントの実機IPは `192.168.<サブネット>.249`、VRRPのVIPは `192.168.<サブネット>.254`。WORKのDHCPは `192.168.25.100–149` をIX2215、`192.168.25.10–99` をIX3315が払い出す。両機が `192.168.25.254` をデフォルトゲートウェイとして通知する。

## 移行

1. IX2215のGE2を本番LANから外し、コンソールと一時的な管理ポートで作業する。ホームルーターがGE0へ配布するサブネットが宅内LANのサブネットと重ならないことを確認する。両機の実機IPに予定している各サブネットの `.248` と `.249` が未使用であることも確認する。
2. 既存設定がある場合はrunning-configを退避し、旧WANの静的デフォルトルート、OCI向け経路とIKEv2設定、`Tunnel0.0` から `Tunnel3.0`、v6プラス用DDNS、GE0の旧IPoE設定、LAN側のIPv6とDHCPv6、旧PBRのインターフェースへの紐付けを削除する。旧LAN側のDHCP bindingとprofileは `work` を残して取り除く。`BVI31` と `GigaEthernet2.31` も削除する。VLANのpreflightが報告する旧VLAN設定は、利用元を確認して取り除く。
3. `ansible/ix2215` で `pipenv install` と `pipenv run ansible-galaxy collection install -r requirements.yml` を実行する。BWSの資格情報を環境に設定してから、一時管理IPを `-e ix2215_host=<管理IP>` で渡し、`pipenv run ansible-playbook site.yml --check` の差分を確認して適用する。
4. Network Monitorは設定適用時にDHCPで学習したGE0の次ホップを使用する。ホームルーターのLANアドレスを変更した場合は `site.yml` を再適用する。本番LANへ接続する前に、GE0のDHCPアドレスとデフォルトルート、`show watch-group`、WORKのDHCP払い出しとインターネット疎通を確認する。IX3315の移行後、両機で同じ対象VLANを通すポートにGE2を接続し、`show vrrp` で平常時のmasterとbackupを確認する。
5. `192.168.0.249` のSSHと `192.168.10.249` の管理画面に接続できることを確認する。一時管理設定を使う端末や処理がなくなったら削除し、running-configとstartup-configを確認する。

WORKのDHCPだけを更新する場合は `dhcp-only.yml` を使う。IPアドレスとルーティングの変更は `site.yml` で管理する。
