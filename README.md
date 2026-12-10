# Jellyfin STRM Trickplay

在 Jellyfin 中播放指向 OpenList 等 HTTP 视频地址的 `.strm` 时，拖动进度条即可查看同目录里的预览图。插件面向 **Jellyfin Server 12.1**，使用 Jellyfin 原生 trickplay 接口，客户端需支持 trickplay。

## 安装

1. 在 Jellyfin 管理控制台打开「插件 → 仓库」，新增仓库，名称可填 `STRM Trickplay`，地址填下方的完整 URL。
2. 打开插件目录，选择 **STRM Trickplay** 并安装。
3. 重启 Jellyfin 服务，打开视频，在播放进度条上查看预览。

插件源地址（升级时继续使用同一地址）：

```text
https://github.com/SaltedDCat/jellyfin-plugin-strm-trickplay/releases/latest/download/manifest.json
```

## 文件布局

例如，`示例电影.strm` 第一行是视频 URL，预览图放在同级的 `示例电影.trickplay` 目录里。Docker 部署需要让 Jellyfin 容器可以读取整个目录。

```text
电影/
├── 示例电影.strm
└── 示例电影.trickplay/
    └── 320 - 10x10/
        ├── 0.jpg
        └── 1.jpg
```

`320 - 10x10` 表示每帧宽 320 像素，每张 JPEG 按 10 列、10 行排列，可容纳 100 帧。JPEG 使用普通文件，从 `0.jpg` 开始连续编号，最后一张也使用完整网格。可同时放置不同宽度的目录。缺号或首张图片尺寸与目录不符时，插件跳过该分辨率。

使用原视频已有的 Jellyfin 拼图时，保持主文件名一致，并将服务器 trickplay 的采样间隔设为生成这些图时使用的值。JPEG 不包含采样时间或末张有效帧数，插件结合该间隔和媒体时长估算预览时间。媒体时长未知时按完整网格处理。插件直接读盘，无需启用媒体库的缩略图提取或「与媒体一起保存」。图片变更最多约 30 秒后可在重新打开播放页时识别。

## 把已有视频替换为 STRM

从插件 1.1.0.0 起，可以直接复用同一版本视频的预览图。先安装插件并重启 Jellyfin，在原目录写好同主文件名的 `.strm`（例如在 `电影.mkv` 旁创建 `电影.strm`），再从文件系统移走原视频并扫描媒体库。片名中的年份、版本后缀等也要保留。

Jellyfin 清理旧视频条目时，插件会保留同目录的 `电影.trickplay/`。如果预览图保存在 Jellyfin 服务器的数据目录，插件会把拼图移到新条目的内部目录，因此只读媒体库也能使用。两处都有图片时，同一宽度优先读取媒体旁的拼图。拖动进度条即可复用原图，采样间隔按上节设置。

清理旧条目时，同名 STRM 必须已在磁盘上，无需等它先入库。如果 Jellyfin 在 STRM 出现之前已扫描并清除了原图，插件无法事后找回。仅删除旧视频、没有同名 STRM 时，Jellyfin 仍会正常清理预览图。

## 开发与发布

需要 .NET 10 SDK、Python 3 和 Docker。在仓库根目录运行：

```sh
dotnet build src -c Release
python3 scripts/package.py
python3 tests/playback.py
```

集成测试在临时 Jellyfin 12.1 容器中添加测试插件源、安装并重启，然后验证远程 STRM 的播放源、预览清单和实际返回的 JPEG。安装包和仓库清单位于 `artifacts/`。

GitHub Actions 对拉取请求和推送到 `main` 的提交执行上述流程。发布时，更新 `src/StrmTrickplay.csproj` 中的四段版本号，并推送对应标签（例如 `v1.0.0.0`）。标签工作流检查版本一致性，测试通过后将 ZIP 和含 MD5 校验值的 `manifest.json` 一起上传到 GitHub Release。已有标签的发布需要重试时，可在 Actions 的该工作流选择 Run workflow 并填写标签名。仓库需要启用 GitHub Actions 并允许发布作业写入仓库内容。
