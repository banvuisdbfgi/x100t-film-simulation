# NOTICE / 第三方组件与版权说明

本仓库的原创脚本、文档与图片以 GPL-2.0 发布（见 `LICENSE`）。

## 1. justjake/fujimod

- 项目：https://github.com/justjake/fujimod
- 许可证：GNU General Public License v2.0
- 用途：X100T 1.11 SD 卡启动器与补丁格式、Fujimod 0.3.1 运行文件、`boot-patch.generated.json` 目录元数据。
- 本仓库 `vendor/fujimod-0.3.1/` 中的以下文件来自 Fujimod 0.3.1，逐字节未修改：
  - `ffboot.bin` — 1,488 B，SHA-256 `a74569eb3ca2a8b58ba4ac023c8b39707c25619cc10a4ef30c70acf59114ea3e`
  - `ffsys.bin` — 1,024 B，SHA-256 `385b6ae154b9b805802f52ee9c2ee7291bcdcb752a57ed40e7cda1d5f73c3765`
  - `FM_EXR2.BIN` — 56,476 B，SHA-256 `8a73a2988c83d6940d37d3174412a00df1e3493650c42fed271427ca2a0fc500`
- 对应的 Fujimod 源码与许可证见上游仓库。

## 2. Fujifilm 版权材料

- FUJIFILM、X100T 等名称与商标归富士胶片株式会社所有。
- 本仓库**不包含**任何原厂固件二进制、32MB 完整镜像或从原厂固件提取的素材；`inputs/` 仅给出本地构建说明，相关文件不提交。
- 补丁脚本中的地址、偏移与差分数据用于个人研究，不构成对原厂代码的授权分发。

## 3. 本仓库原创部分

- v61 的 10 档色彩参数、图标生成、菜单/Q 列表补丁、live badge 补丁、stage3 增量打包、离线测试和打包验证脚本。
- `docs/说明_v61.txt` 与 `docs/images/` 的原始交付内容。
- 如转载或二次分发，请保留本 NOTICE、`LICENSE` 以及上游 Fujimod 的署名与许可证。
