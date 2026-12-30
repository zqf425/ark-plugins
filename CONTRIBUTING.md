# 投稿与发布指南

本仓库同时存放插件源码、安装包、用户说明和商店素材。发布校验使用 Python 3.11 或更新版本的标准库，在仓库根目录执行。

## 1. 准备发布文件

选择稳定的小写目录名，例如 `demo-note`。在 `plugins/demo-note/` 放入以下文件。

| 文件 | 要求 |
| --- | --- |
| `source/` | 必需。提交可编辑的完整工程，包括 `plugin.json`、提示文件、页面源码、必要的构建脚本和依赖锁。 |
| `listing.json` | 必需。填写名称、作者、简介、分类、标签和最低 ark 版本。 |
| `plugin.json` | 必需。与安装包根目录清单逐字节一致，插件 ID 和目录名在首次发布后保持不变。 |
| `package.zip` | 必需。ZIP 内直接放清单和清单引用的页面、提示文件。 |
| `README.md` | 必需。写明用途、操作、权限、数据去向和已知限制。每篇文档最多 256 KiB。 |
| `CHANGELOG.md` | 可选。按版本倒序说明功能变化、兼容性与新增权限。 |
| `icon.png` | 可选。建议使用 128×128 或 256×256 方形图标。 |
| `screenshots/home.png` | 可选。最多八张，按文件名排序。请使用真实页面截图并清除私人信息。 |

目录名和截图文件名主体仅用小写字母、数字和连字符，长度 1 到 64。图像使用非隔行、每通道 8 位的 RGB 或 RGBA PNG，单张不超过 2 MiB，单边不超过 4096 像素。说明文档使用相对引用，例如 `![首页](screenshots/home.png)`。所有文本均为 UTF-8 无 BOM。

`listing.json` 示例

```json
{
  "name": "随手记",
  "author": "填写维护者名称",
  "description": "在本机记录和整理短文。",
  "category": "写作工具",
  "tags": ["草稿", "本地保存"],
  "min_ark_version": "0.4.8"
}
```

## 2. 从分发目录打包

以 `plugins/<slug>/source/` 为开发入口。无需构建的插件把 HTML 和提示文件按清单中的相对路径直接放入 `source/`。有构建步骤的插件将可编辑代码放入 `source/src/`，在 `source/README.md` 说明如何生成分发目录。请勿提交依赖缓存、构建输出或凭据。使用以下命令打包。脚本只读取清单引用的文件，统一文本换行和 ZIP 时间戳，不会运行插件。

```sh
# 无需编译的插件
python scripts/package.py demo-note plugins/demo-note/source
# 需要构建的插件，先执行工程内的构建步骤
python scripts/package.py demo-note plugins/demo-note/source/dist
```

- 目前收录 `kind` 为 `ui_page` 的应用，使用独立的 `/apps/` 路由、带插件 ID 前缀的页面 ID 和单文件 HTML。各插件的页面 ID 和路由均须唯一。
- 请使用自己的插件 ID。`ark.builtin.` 前缀及 `ark.memory.core` 由宿主保留。插件版本和最低 ark 版本均使用完整三段版本号，可带预发布后缀，长度上限 64 个字符。
- 清单和 ZIP 都必须列出同一组实际权限。索引自动从清单读取 `permissions`，省略时为空数组。普通页面支持 `agent.run`、`network.readPublicSources`、`storage.private`、`files.export`、`clipboard.write`。使用普通任务时需申请 `agent.run`，工具表仅支持空列表或 `web_search`。Code 工单使用下述独立授权。
- 每包最多 8 个页面、16 个任务。单页最多 2 MiB，页面总计最多 4 MiB。每个提示文件最多 8128 字节。资源路径使用相对路径和正斜线，禁止链接、越界路径和重复文件名。
- 每个路径最多 24 段。请避开 Windows 设备名和宿主保留路径，包括 `memories/`、`memories.index`、`provision-state.json`、`.disabled` 及 `.ark-` 开头的宿主管理文件。
- 安装包最多 16 MiB，解压后最多 32 MiB、1024 个文件，仅支持 Stored 和 Deflate。不要加入依赖目录、源码工程、用户数据、密钥、系统状态、截图或发布说明。代码使用的第三方许可请随页面正确保留。

### Code 工单应用

参考[研发流程清单](plugins/ai-flow/source/plugin.json)和[完整源码](plugins/ai-flow/source/)。发布前请说明项目授权、模型输入、测试命令及文件改动的风险，并核对包内每份角色指令。

- 最低 ark 版本为 `0.4.9`。保留单独一个 `ui_page` 页面，权限仅有 `code.session`。不得混用 `agent`、外部工具或其他额外授权。
- 顶层 `code` 对象仅包含 `skill`、`roles`、`max_fixes` 和 `run_directory`。技能入口固定为 `skills/<slug>/SKILL.md`。`roles` 是包含 `spec`、`context`、`design`、`implement`、`review`、`fix` 的对象，每个值为 `skills/<slug>/agents/<角色名>.md`，与入口位于同一技能目录。
- 七份指令文件均为非空 UTF-8 无 BOM 文本，单份最多 8192 字节。打包器按声明收录，校验器逐份对照源码和 ZIP。不要复制个人技能目录、历史工单或机器配置。
- `max_fixes` 为 0 到 3 的整数。工单目录格式为 `.<名称>/runs`，名称和技能目录名都以小写英文字母或数字开头，至多 64 位，可包含小写字母、数字、连字符和下划线。工单目录须避开宿主保留名，详见[静态校验规则](scripts/validate.py)。
- 决定是否批准、选择项目和授权命令的操作归 ark 宿主。请使用可信测试项目验证拒绝、暂停和恢复路径。应用内的提示文字不能代替宿主授权。

## 3. 验证和提交

```sh
python -I -B scripts/test_catalog.py
python -I -B scripts/catalog.py --write
python -I -B scripts/catalog.py
```

提交本次插件目录即可。建议不要提交本地生成的 `catalog.json`，由发布工作流统一刷新。若一并提交，索引必须与生成结果完全一致。插件包字节发生变化时必须提高 `plugin.json` 的版本号，例如从 `1.0.9` 升到 `1.0.10`。单独修改说明、分类或截图无需重发安装包。

离线校验和 `--write` 默认保留已有的 `revision`。它指向本次发布所用的插件内容提交，取值为 40 位小写十六进制提交哈希。投稿时不要手改该字段。校验通过后由主分支工作流设置新提交。索引最多包含 1000 个插件，文件上限 2 MiB。

可对照另一个干净的主分支工作副本检查升级规则。命令中的路径指向该工作副本根目录。

```sh
python -I -B scripts/catalog.py --base /path/to/main
```

在拉取请求中列出源码目录、构建方法、验证结果和权限变更理由。请在独立的 ark 测试环境中实际检查安装、升级、授权拒绝、取消和卸载行为。

## 4. 审核与发布

- 拉取请求使用基准分支中的工作流和校验脚本，只读取待合并版本的 `plugins/` 和索引。工作流只有仓库读取权限，不安装依赖、不导入投稿脚本、不执行插件。校验包含清单对照、资源路径、图像、权限、版本和 SHA-256。校验无法替代人工代码和权限审核。
- 校验器会核对源码清单、发布清单、ZIP 中的清单及可直接比对的页面和提示文件。需要打包的 HTML 由维护者在可信环境中重建和核对。静态校验不能证明打包后的脚本与可编辑源码等价。工作流、校验器和仓库配置的修改需单独人工检查。建议保护 `main`，将投稿校验设为合并前必需检查。
- 当 `main` 上的 `plugins/` 内容变化时，发布工作流读取 `git rev-parse HEAD`，用该提交生成索引并按 ID 排序。插件目录内的说明或截图变化也会刷新提交号。只改根目录说明、脚本或索引不会触发重复发布。
- 工作流仅在索引变化时提交 `catalog.json`。因此 `revision` 指向含发布文件的源提交，随后生成索引的提交会有不同的哈希。发布需要 Actions 的仓库内容写权限和主分支写入许可。
- 发布后查看 Actions 结果并核对 [catalog.json](catalog.json) 的版本和摘要。工作流支持从主分支手动重跑。

首次创建索引或需要恢复时，维护者可在已审核且没有本地修改的 `main` 工作副本中执行以下命令。传入的提交必须实际包含全部发布文件。脚本只校验哈希格式和本地文件，不联网查询提交。

```sh
python -I -B scripts/catalog.py --write --revision "$(git rev-parse HEAD)"
python -I -B scripts/catalog.py
```

## 5. 在本仓库复现四款示例

[研发流程](plugins/ai-flow/source/)、[免费节点助手](plugins/free-vpn/source/)、[资讯速览](plugins/news/source/)和[摘要草稿](plugins/brief-lab/source/)的源码均在仓库内。仅在已审核、可信的工作副本执行以下命令。构建需要 Node.js 22+、npm 和 Python 3.11+。

```sh
python -B scripts/build_examples.py --check
python -I -B scripts/catalog.py
```

`--check` 在临时目录构建免费节点助手，直接打包另外三个源目录，并比较每个 ZIP 内的文件名与文件字节。已有完整 npm 缓存时可加 `--offline`。需要更新安装包时，先在 `source/plugin.json` 中调整版本，执行以下命令。

```sh
python -B scripts/build_examples.py
python -I -B scripts/catalog.py --write
python -I -B scripts/catalog.py
```

打包脚本只写入清单和其中引用的资源。不同 zlib 版本可能产生不同的压缩字节，提交前应核对变更范围。若只改一款插件，优先按第 2 节单独打包。

最初三款应用来自 [ark 的原始示例](https://github.com/zqf425/ark/tree/4193781f416181e5c215d20989392e81a162bfb9/examples/plugins)，摘要草稿取自该版本手册。可用 `python -B scripts/build_examples.py /path/to/ark --check` 对比其他可信的 ark 工作副本。研发流程始终使用本仓库内的源码。
