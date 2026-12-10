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

## 开发与发布

需要 .NET 10 SDK、Python 3 和 Docker。在仓库根目录运行：

```sh
dotnet build src -c Release
python3 scripts/package.py
python3 tests/playback.py
```

集成测试在临时 Jellyfin 12.1 容器中添加测试插件源、安装并重启，然后验证远程 STRM 的播放源、预览清单和实际返回的 JPEG。安装包和仓库清单位于 `artifacts/`。

GitHub Actions 对拉取请求和推送到 `main` 的提交执行上述流程。发布时，更新 `src/StrmTrickplay.csproj` 中的四段版本号，并推送对应标签（例如 `v1.0.0.0`）。标签工作流检查版本一致性，测试通过后将 ZIP 和含 MD5 校验值的 `manifest.json` 一起上传到 GitHub Release。已有标签的发布需要重试时，可在 Actions 的该工作流选择 Run workflow 并填写标签名。仓库需要启用 GitHub Actions 并允许发布作业写入仓库内容。
