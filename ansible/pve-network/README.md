# Proxmoxホストネットワーク

`site.yml` は `pve-x570` の `vmbr0` を管理する。管理LANはタグなし、VLAN 11はタグ付きで、SKS8300-4X4Tの `e0/0/2` に接続する。ブリッジの固定MACは既存の管理ネットワーク上での識別を維持する。

```sh
ansible-playbook -i ansible/pve-network/hosts.ini ansible/pve-network/site.yml --check --diff
```

playbookは永続設定だけを書き換える。uplink変更を反映する場合は、管理コンソールと自動ロールバックを用意し、稼働中の `vmbr0` とゲスト用VLAN bridgeを切り替える。管理IP、PVE API、cluster quorum、VLAN 11のゲスト疎通を確認してからロールバックを解除する。
