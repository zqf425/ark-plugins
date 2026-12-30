# 免费节点助手源码

用 Node.js 22 或更高版本，在本目录执行以下命令。

```sh
npm ci --include=dev --include=optional --ignore-scripts
npm test
npm run build
```

在 ark 的 **插件中心 → 从本地安装** 中选择生成的 `dist/` 目录。需要安全的本地测试时，`npm test` 使用合成数据，无需连接代理。可选的 `npm run test:mihomo` 和 `npm run test:hiddify` 需要相应客户端核心，可分别用 `MIHOMO_BIN`、`HIDDIFY_BIN` 指定可执行文件。

- [清单](plugin.json)和[检索提示](prompts/discover.md)声明应用动作与权限。
- [主界面](src/main.js)、[模板](src/page.html)、[样式](src/page.css)和[中英文文案](src/i18n.js)控制交互。
- [来源收集](src/discovery.js)、[节点格式](src/proxy.js)、[分享链接](src/links.js)和[订阅解析与导出](src/config.js)负责数据处理。
- [构建脚本](build.mjs)把页面与脚本打成单文件并保留依赖许可。[测试](tests/)覆盖解析、筛选、导出与授权结果。

在仓库根运行 `python scripts/package.py free-vpn plugins/free-vpn/source/dist` 可更新发布目录里的清单和 ZIP。提交前请阅读[投稿指南](../../../CONTRIBUTING.md)。
