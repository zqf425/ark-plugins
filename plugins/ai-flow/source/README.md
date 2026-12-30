# 研发流程源码

`ui/index.html` 自包含样式和经典脚本，可在支持 `code.session` 的 ark 中直接安装本目录。`skills/ai-flow/SKILL.md` 是通用指令，`agents/` 存放六份角色指令。验证命令由宿主处理，无独立的验证角色。

## 使用示例

在可丢弃的演示项目里测试以下需求。

> 资讯列表应支持按来源筛选。选择一个来源后只显示该来源的记录。清空选择后应恢复全部记录。空列表仍能正常显示。

先核对规格是否覆盖切换、清空和空列表。设计阶段检查任务是否列出准确的业务文件和测试文件。若路径超出范围，使用宿主中的驳回操作说明理由。确认前检查测试命令及其实际调用的脚本。

## 维护与验证

在仓库根目录执行以下命令。打包器只收录清单、应用页面、技能入口和六份角色文件。

```sh
python -B scripts/package.py ai-flow plugins/ai-flow/source
python -I -B scripts/test_catalog.py
python -I -B scripts/catalog.py --write
python -I -B scripts/catalog.py
```

在已安装 Python Playwright 和 Chrome 的可信开发环境可执行 `python -I -B scripts/test_ai_flow.py`。用 `--executable` 可指定本机 Chromium。`--screenshots` 会覆盖商店截图，发布前请检查图片。

浏览器测试运行的是实际应用页面，使用隔离的本机 SDK 样例数据，并阻止页面发起外网请求。它检查列表、筛选、暂停、取消、表单、过期响应、断线、界面语言与窄屏。不要在投稿校验中执行未经审查的页面。上线前仍需使用真实 ark 验证审批、写入范围、命令授权、工单恢复和失效处理。

## 宿主接口

- `window.ark.code.list()` 返回当前插件的工单摘要列表。
- `create({ticket, intake})` 与 `open(id)` 通过宿主窗口处理。取消时可返回空值。只有创建得到有效摘要后才清空输入。
- `pause(id)` 请求暂停运行中的工单。恢复、批准和驳回全部在宿主窗口处理。
- 页面不直接读取工程目录或运行命令。页面和模型输出都不能授予额外权限。不要把真实工作区、测试命令、访问令牌或工单记录写入插件包。
