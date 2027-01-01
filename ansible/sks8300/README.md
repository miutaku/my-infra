# SKS8300-4X4T

管理IPは `192.168.10.12/24`。管理画面はnative VLAN 1からアクセスする。

| ポート | PVID | UntagVlan | TagVlan |
| --- | --- | --- | --- |
| `e0/0/1`〜`e0/0/4` | 1 | 1 | 11 |
| `e0/0/5`〜`e0/0/8` | 1 | 1 | |

全ポートは `Hybrid`、`acceptFrameTypes: All`、`ingressFilter: enable`。`e0/0/2` は `pve-x570` の10GbE uplink、`e0/0/4` は IX3315の `GE3` と接続する。

再構築時は **VLAN Status Management** で VLAN 11 を作成してから、**VLAN Port Configuration** で表のポートに `Tagged` の VLAN 11 を設定する。管理LANとVLAN 11を確認し、**Save** で永続化する。
