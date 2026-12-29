# Talos home-k8s production

home-k8sの本番クラスタ。API endpointはTalos内蔵L2 VIP
`https://192.168.11.228:6443`。VLAN 11にコントロールプレーン3台（`.137`–`.139`）、汎用worker 2台（`.140`、`.141`）、
ビルド用worker 1台（`.143`）を置く。VLAN 10にはRaspberry Pi 4 worker 2台（`.107`、`.109`）を置く。machine config、PKI、kubeconfigは
`.generated`だけへ生成し、GitやBSMへ平文保存しない。
installerはv1.15.0 amd64 manifestのdigestを`cluster.env`で固定し、version更新時は
Image Factory registryから新digestを再取得する。PT3を載せる`worker-01`とRaspberry Piはschematicが
異なるため、`patches/worker-01-pt3.yaml`と`patches/worker-rpi4.yaml`のdigestも同時に更新する。

1. ProxmoxのVM ID、IX2215の固定IP、MACアドレスの重複がないことを確認する。
2. IX2215の固定DHCP 5件を反映する。
3. `terraform/pve` の home_k8s モジュールで、新規VMを停止状態で作成する。
4. `cluster.env`のversionとdigestを確認し、同versionの`talosctl`で
   `scripts/generate-configs`を実行する。
5. 各nodeがmaintenance APIへ応答した後、control plane 3台へ`controlplane.yaml`、worker 2台へ
   `worker.yaml`を`apply-config --insecure`する。
   Proxmox VirtIO NICは`ens18`であり、VIP patchのlink名を変更してはならない。
6. `.137`だけで`bootstrap`を一度実行する。VIPはetcd bootstrap後にだけ有効になるため、Talos APIの
   `talosconfig` endpointには各control plane実IPを使い、VIPを復旧用endpointにしない。
7. VM 5 node Ready、etcd 3 member、VIP failoverを確認後にISOよりdiskを優先する。
8. `scripts/label-nodes`でIPからnodeを解決し、Proxmox failure domainとrole labelを付与する。

## Raspberry Pi 4 worker

| hostname | IP | RAM | architecture | install disk |
|---|---|---:|---|---|
| `worker-03-talos-home-rpi4-arm64` | `192.168.10.107` | 2 GB | arm64 | `/dev/sda` |
| `worker-04-talos-home-rpi4-arm64` | `192.168.10.109` | 4 GB | arm64 | `/dev/sda` |

Piは`rpi_generic` schematic `ee21ef4a5ef808a9b7484cc0dda0f25075021691c8c09a276591eedb638ea1f9`
のTalos v1.15.0 raw imageから起動する。machine configには`patches/worker-rpi4.yaml`と各hostname patchを
適用し、`qemu-guest-agent`を含めない。両nodeはVLAN 10のDHCP予約を
維持し、API VIP `192.168.11.228`へroutingする。

`scripts/label-nodes`はPiへ`hardware.miutaku/model=raspberry-pi-4b`、RAM容量、agent roleを付ける。
標準の`kubernetes.io/arch=arm64`と合わせ、arm64対応を確認したworkloadの配置制御に利用する。

PVE/RPiは標準で同じ配置候補とし、RPiの一律な`workload.miutaku/arm64` taintは撤去した。
`scripts/label-nodes`は既存のこのtaintも除去する。他のtaintやcontrol-planeの保護は維持する。
新しいworkloadは全container/initContainerのamd64/arm64対応を確認する。
CPUやストレージに実際の制約がある場合だけ、理由を記載して個別に指定する。
全nodeへ`node.miutaku/platform=pve|rpi`、`network.miutaku/l2=vlan11|vlan10`と
`topology.miutaku/failure-domain`を付ける。platformラベルによる固定は行わない。
VLAN 11のMetalLB speakerとWoLは既存のLAN区間を維持するためnetworkラベルで制御する。
HAのreplicaは物理failure domain単位に分散する。schedulerがresource requestを基に配置を選ぶ。
共有NFSはネットワークストレージなので、NASへの依存だけではPVE固定の理由にしない。
残る制約と検証方法は[配置方針](../../docs/home-workload-placement.md)を参照。

## PT3 worker

`worker-01-talos-home-pve-amd64`（`192.168.11.140`、VM `13004`、`pve-x570`）はEarthsoft PT3を使う。
`schematic-pt3.yaml`は公式の`siderolabs/dvb-pt3`拡張を加えたamd64専用のschematicで、他のnodeには使わない。
`patches/worker-01-hostname.yaml`に加えて`patches/worker-01-pt3.yaml`を適用し、installer image、
`earth-pt3` module、`hardware.miutaku/dvb=true`と`hardware.miutaku/pt3=true`のnode labelを設定する。
汎用workerを兼ねるためtaintは付けない。

PT3はProxmoxのPCI mapping `earthsoft_pt3`でVMへ渡す。割り当ての変更はVMを停止・起動すると有効になる。

## Talosのversion更新

`cluster.env`と同versionの`talosctl`を使い、etcd snapshotを取得してから1台ずつ更新する。
control planeを先に更新し、各nodeのReadyとetcd 3 memberを確認してから次へ進む。
image参照はnodeの種類ごとに異なる。

| node | image |
|---|---|
| control plane 3台、`worker-02`、`worker-05` | `cluster.env`の`SCHEMATIC_ID`と`INSTALLER_DIGEST` |
| `worker-01` | `patches/worker-01-pt3.yaml` |
| `worker-03`、`worker-04` | `patches/worker-rpi4.yaml` |

```bash
talosctl -e 192.168.11.137 -n "$NODE_IP" patch machineconfig --patch "@$PATCH" --dry-run
talosctl -e 192.168.11.137 -n "$NODE_IP" patch machineconfig --patch "@$PATCH" --mode=no-reboot
talosctl -e 192.168.11.137 -n "$NODE_IP" upgrade --image "$INSTALLER_IMAGE"
```

`machine.install.image`もupgradeと同じ参照へ更新する。起動しない場合は`talosctl rollback`で
直前のversionへ戻す。Proxmoxに置く初期起動用ISOは`terraform/pve`で別に管理する。

管理端末では資格情報そのものをshell設定へ埋め込まず、次のパスだけを環境変数に設定する。

```bash
export TALOSCONFIG="$HOME/my-infra/talos/home-k8s/.generated/talosconfig"
export KUBECONFIG="$HOME/my-infra/talos/home-k8s/.generated/kubeconfig"
```

`.generated`は既存clusterのPKIと管理者資格情報を含むため、GitやSecrets Managerの通常Secretへ
保存しない。端末故障に備え、ディレクトリ一式を暗号化したオフホストバックアップとして保管する。
External Secrets Operatorのbootstrap credentialはBSMの`HOME_K8S_BWS_ACCESS_TOKEN`を原本とする。

2台のProxmox上へ3 control planeを配置するため、control plane VM 1台停止には耐えるが、2台の
control planeを持つ`pve-b550m`全損時はetcd quorumを失う。第三failure domain追加までは物理host障害を
HA合格条件に含めない。

## QEMU Guest Agent / hostname

本番VMは`schematic.yaml`の公式`qemu-guest-agent` extensionを含むImage Factory installerを使い、
Proxmox側もagent channelを有効にする。schematic IDとamd64 installer digestは
`cluster.env`およびTerraformで固定する。extension追加後にVirtIO portを生成するには、Talosの
kexecだけでなく一度QEMU VMを完全停止・起動する必要がある。

各node固有hostnameは`patches/*-hostname.yaml`で管理する。worker-01のKubernetes Node名も正規名とし、
状態データは共有NFSへ置き、Nodeの`kubernetes.io/hostname`はTalosの正式hostnameと一致させる。

## Re:Venter のビルド用 worker

`worker-05-talos-home-pve-amd64` は `pve-home` workspace の VM `13006` で、VLAN 11 の
DHCP 予約 `192.168.11.143` を使用する。VMは停止状態で作成し、DHCP予約を反映してから
ISOで起動する。すでに稼働しているcluster用の `.generated/worker.yaml` へ
`patches/worker-05-build.yaml` を適用し、
`machine.install.image` を `cluster.env` に従って
`factory.talos.dev/metal-installer/${SCHEMATIC_ID}@${INSTALLER_DIGEST}` に設定する。
生成先を権限0600の一時ファイルにして、対象VMのmaintenance APIでworkerとして設定する。
インストール後は起動順をディスク優先へ戻す。

worker-01・02 の node 固有設定には `patches/reventer-build-agent.yaml` も適用する。
3台とも `user.max_user_namespaces=1024` と `workload.miutaku/reventer-build=true` を持つ。
worker-01・02 は `node.miutaku/role=agent` の通常 CI の配置先を兼ねる。
worker-05 の `NoSchedule` taint は build runner の toleration で許容する。

Re:Venter の build runner の Helm 設定は
[build-placement.values.yaml](../../k8s/pve/reventer-arc-validation/build-placement.values.yaml)
を最後の values ファイルとして適用する。既存 release の values を使う場合は、
`template.spec.nodeSelector` から `node.miutaku/role` を削除した上で
`helm upgrade --reset-values` に values を渡す。この設定の対象は `arc-reventer-validation` の
`arc-reventer-admin-candidate`、`arc-reventer-backend-candidate`、
`arc-reventer-backend-oidc`、`arc-reventer-frontend-candidate`、
`arc-reventer-infrastructure-admission`、`arc-reventer-infrastructure-docker`。
