# Re:Venter Admission builder の KVM

home-k8s で `admission-kvm-device-plugin.yaml` を適用する。
DaemonSet は `workload.miutaku/reventer-build=true` の amd64 ノードで
`/dev/kvm` を検出し、`reventer.miutaku/kvm` を kubelet に登録する。

3台の build worker で device resource が allocatable になったら、
`arc-reventer-validation` の Helm release `arc-reventer-infrastructure-admission`
に既存の values と `admission-kvm.values.yaml` を適用する。
この values は builder の init container を指定するため、chart や builder の更新時は
既存の builder と image、resources、probe、mount の差分を確認する。
共通の `reventer-qemu-build-scripts` ConfigMap の QEMU 起動行を変更した場合は、
Admission の起動行の置換も合わせて確認する。

`arc-reventer-validation` は Pod Security Standards の `restricted` を適用する。
Device Plugin は `kube-system` で動き、Admission の builder は extended resource
として KVM を要求する。
