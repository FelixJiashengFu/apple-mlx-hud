# MLX HUD for Apple Silicon

打开 `MLX HUD.app`，点右上角设置按钮选择本地 MLX 模型，点「运行推理」即可采集第一条记录。点窗口图标切换迷你置顶模式。没有模型时，可以从设置页查看只读实测示例。

本机接口地址可从「本地 API」复制，默认 `http://127.0.0.1:8471/v1`。使用 OpenAI 兼容客户端时选择列表中的模型 ID，密钥可填 `local-only`。外部请求需要经这个接口发出。支持文本续写、文本聊天和流式返回。同一时间一次推理，空闲 5 分钟自动卸载。

## 回放与导出

首次运行会显示来自 Apple M2 的实测轨迹。已有记录时，点「最近请求 → 回放」或「设置 → 实测示例」。进入完整回放可打开最大 32 MiB 的配对 JSON，拖动时间轴或按方向键逐个检查生成时刻。回放是只读的。大记录库建议单独导出某一组实验。

压缩包中附带 `MLX-HUD-1.4.0-Replay.html`。用浏览器打开后，切换「请求开始」与「首个 Token」，就能看清等待与解码的差异。可以拖动任意轨道，也可以跳到单侧最长的出词间隔。The included HTML viewer runs offline and opens paired JSON exports up to 32 MiB.

## 定位慢请求

按 `/` 搜索全部本机记录。选择「最长间隔」，按「从高到低」排序。点击柱形缩小范围，再点行末的图表按钮，可放大查看一次停顿前后的 Token。勾选任意两条完整记录即可回放，跨页仍会保留选择。独立请求的输入、模型和生成长度可能不同，评估提速请使用「对照实验」。

「导出 → 当前筛选」会导出所有匹配页的 CSV。选择「全部本机记录」保留完整历史，JSON 还包含时间戳与配对关系。分享前请检查模型名和运行时间。

## 相同材料连续提问

选「运行推理 → 前缀复用」。第一次处理完整材料。通过「编辑重跑」只改最后的问题，可以复用开头相同的部分。最多在内存中保留一份 256 MiB 的 KV。点「释放内存」清除。对照实验页可直接发起前缀测试。API 使用 `{"mlx_hud":{"mode":"reuse","cache_scope":"notes-1"}}`，每段对话使用不同的作用域。

## 选择已有模型

支持本机 `~/.mlx-hud/models`、Hugging Face 和 LM Studio 缓存，也可在设置中添加其他模型目录。选择包含 `config.json`、分词器文件和 `.safetensors` 权重的 MLX-LM 模型。应用不需要访问整个「文稿」目录。

## 可选下载

如需相同的实测模型，在终端进入本文件所在目录，运行下面一行。已经有模型可跳过。脚本匿名下载 Qwen3 4B、0.6B 两份 4-bit 权重并校验大文件，约 2.63 GB。只需要小模型时加 `--small-only`。

```sh
"./MLX HUD.app/Contents/Resources/runtime/bin/python3.12" -s -B scripts/fetch_models.py
```

下载后在设置里点「重新扫描」。选择「对照实验 → 新建实验」，主模型选 4B，草稿选 0.6B。参考数据在 `measurements/`。本地历史保存在 `~/.mlx-hud/profiles.sqlite3`，不保存提示词和回答正文。备份这个文件前请先退出应用，或改用「导出」。

## Command line

The app includes an offline MLX-LM runtime. Keep `mlx-hud` next to the app if using the CLI. The optional model download above needs internet access. Existing weights can be selected in Settings. Click EN to use English. Copy the actual endpoint under Local API, especially if another service uses port 8471.

```sh
./mlx-hud doctor
./mlx-hud history --metric ttft_ms --sort high
./mlx-hud history --filter fail --csv > mismatches.csv
./mlx-hud run --model Qwen3-4B-4bit --task explain
./mlx-hud bench --mode draft --model Qwen3-4B-4bit --draft Qwen3-0.6B-4bit --task correction --pairs 3
./mlx-hud export > results.json
./mlx-hud export --format csv > results.csv
```

System-wide GPU estimates can include other applications. No administrator privileges are required. The app has a local ad hoc signature and is not Apple-notarized. Tested on a 16 GiB Apple M2 running macOS 27.3.1. Its arm64 build targets macOS 15 and later. Weights are not included. CPython and Python package licenses are under `MLX HUD.app/Contents/Resources/runtime/lib/python3.12`.
