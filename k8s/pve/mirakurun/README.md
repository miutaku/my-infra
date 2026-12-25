# Mirakurun

## イメージの更新

デプロイはArgo CDの自動同期だけで行う。
DependabotのPRをマージすると、GitHub ActionsがイメージをビルドしてGHCRへpushし、`kustomization.yaml`のタグをcommitする。
GitHub Actionsはクラスタへ接続しない。

DependabotのPRブランチへcommitをpushしたり、「Update branch」でmainをマージしたりしない。
Dependabot以外のcommitが入ったPRは更新されず、そのPRが開いている間は新しいversionのPRも作られない。
mainを取り込むときはPRに`@dependabot rebase`とコメントする。編集済みのPRは`@dependabot recreate`で作り直すか閉じる。

`docker/mirakurun/Dockerfile`のMirakurunが対応しないNode.jsへ更新するPRは、ビルドに失敗する。
その場合はMirakurunの更新を先にマージする。

## 永続データ

`/app-data`はサービス一覧、番組情報、局ロゴを持つ。サービス一覧と番組情報は放送波から再取得できる。
録画予約と録画ファイルは含まれず、EPGStationとTNLAStationのDBとNASにある。

| 操作 | `mirakurun-data`への影響 |
|---|---|
| Gitからマニフェストを削除、またはApplicationを削除 | PV・PVC・Namespaceはクラスタに残る（`Prune=false,Delete=false`） |
| PVCまたはNamespaceを直接削除 | PVは`Retain`で`Released`になり、NASのデータは残る |
| Ansibleの定義からデータセットを削除 | NASのデータセットは残る（playbookに削除処理はない） |

PVCを作り直すと、PVの`claimRef`に残る古い`uid`のため再割り当てされない。
同じnamespaceと名前のPVCを使うことを確認し、`claimRef`の`uid`と`resourceVersion`だけを外す。

`raid1_case/home-k8s-mirakurun`は`k8s/pve/nas-backup`の対象外。
