# inputs（不提交到仓库）

构建 v1.0.0 需要两个本地文件（来源于你自己的 X100T 1.11 固件转储，**不要上传到 GitHub**）：

- `x100t_1.11.flat.bin` — X100T 1.11 原厂固件完整 flat 镜像，32,768,000 B。
- `base_full.bin` — 完整基线镜像（32,768,000 B，SHA-256 `16b9bc5aabedb0b9e5014df1b44fb4c881fc6a442d6ce8023015bc0c8f8c0167`）。

这两个文件不在仓库中分发，也不在开源包内。把文件放到本目录后运行：

```bash
bash scripts/build_all.sh
```
