<p align="center"><img src="docs/header.png" alt="roughcut" width="100%"></p>

<p align="center"><b>把一堆 AI 生成的镜头剪成一部成片。roughcut 掐掉每个镜头的起势和尾部漂移但绝不切进台词，声画分开剪（J 剪、L 剪），每镜自己的现场音交叉淡化，配乐在对白时自动让开，母带做到 -14 LUFS，最后逐帧质检。只需要 ffmpeg。</b></p>

<p align="center"><a href="https://github.com/tj-nova-labs/roughcut/actions/workflows/ci.yml"><img src="https://github.com/tj-nova-labs/roughcut/actions/workflows/ci.yml/badge.svg" alt="CI"></a> <a href="https://pypi.org/project/roughcut/"><img src="https://img.shields.io/pypi/v/roughcut" alt="PyPI"></a></p>

<p align="center"><a href="README.md">English</a></p>

## 上手

```bash
pip install roughcut     # Python 3.9+，PATH 里要有 ffmpeg
roughcut demo demo                                          # 生成 4 个样例镜头：2 个场景、1 次时间跳跃
roughcut make demo/shots.json -o demo/out                   # 剪辑决策 + 渲染 + 质检 + 时间线图
```

输出就是英文版 README 里那一段：每镜画面和声音各用哪一段、哪里是 J 剪 / L 剪，然后是质检表（响度 -14.1 LUFS、真峰值 -2.0 dBTP、没有黑帧、3 个剪辑点都落在计划的那一帧）。

<p align="center"><img src="docs/timeline.png" alt="样例的时间线：画面、两条声音轨和淡入淡出、台词" width="100%"></p>

`roughcut timeline` 把剪辑画成上面这张图：两条声音轨交替，蓝色是下一镜声音先于画面进来（J 剪），琥珀色是时间跳跃，绿色是台词跨过剪辑点继续说完（L 剪）。

## 镜头清单

和片子放在一起的一个 JSON，只有 `video` 必填。

```json
{
  "fps": 24,
  "shots": [
    {"video": "shots/01.mp4", "scene": "厨房", "note": "阿梅在窗边倒茶。",
     "dialogue": [{"speaker": "阿梅", "line": "起这么早？"}]},
    {"video": "shots/02.mp4", "scene": "厨房"},
    {"video": "shots/03.mp4", "scene": "街上", "note": "第二天早上，街面干了。",
     "audio": "shots/03.wav", "speech": [[1.2, 2.9]], "trim": {"vin": 0.5}}
  ]
}
```

| 字段 | 作用 |
|---|---|
| `scene` | 和上一镜同场：声音软切；换场：下一镜声音先进 |
| `note` | 镜头描述；以时间短语开头（「第二天」「几天后」「The next morning」）就算时间跳跃 |
| `cut` | 手动指定切进这一镜的类型：`same` / `space` / `time` |
| `speech` | 这一镜哪几秒有人说话；不写就用 Silero VAD 自动检测（`pip install "roughcut[vad]"`），没装就不做台词保护 |
| `audio` | 生成器给的无损音轨，优先于片子里压缩过的声音 |
| `trim` | 导演说了算：画面 `vin` / `vout`，声音 `ain_min` / `aout_max`（把模型在沉默处填的乱语剪掉） |

任何生成器出的片子都能用；尺寸、帧率不一样的镜头会统一到第一镜；没有声音轨的镜头补静音。

## 它怎么剪

| 情况 | 画面 | 声音 |
|---|---|---|
| 每个镜头 | 掐头 4 帧（起势）、去尾 8 帧（漂移） | 每镜保留自己的现场音，不铺全片统一环境底 |
| 台词靠近首尾 | 绝不切进台词，前后留 0.12 秒气口 | |
| 同场 | 硬切 | 两边各 2 帧交叉淡化 |
| 换空间 | 硬切 | 下一镜声音提前 8 帧进（J 剪） |
| 时间跳跃 | 硬切 | 提前 16 帧 |
| 台词正好说到换空间的剪辑点 | 画面在台词结束前 0.25 秒先走 | 台词在下一镜画面上说完（L 剪） |
| 每个剪辑点 | 对齐到整帧，剪多少刀口型都不跑 | 重叠段做等功率淡入淡出 |
| 整片 | 片头 12 帧淡入、片尾 1 秒淡出 | 压缩 + 动态 loudnorm 到 -14 LUFS，真峰值低于 -1.5 dBTP |
| 配乐（可选） | | 比现场音低 8 dB；每句台词前 150 ms 压下 10 dB、说完停 200 ms、500 ms 回来 |

所有决策都写进 `edl.json`，可以手改后 `roughcut render edl.json -o film.mp4` 重新渲染。

**配乐**：roughcut 不作曲。`roughcut spot edl.json` 输出一段给任意大模型的配乐进出点提示词（进出点落在剧情节点、离剪辑点至少 0.5 秒、关键台词前留白）；`roughcut cues edl.json reply.txt -o cues.json` 校验它的回答。每段填上音频文件路径，再 `--music cues.json` 渲染。

**调色**：`--color-match` 让每个镜头向本场亮度居中的那一镜靠一半，只动亮度和反差、不动色度：近景满屏红毛衣是内容，不是调色错误（`pip install "roughcut[color]"`）。

## 质检

| 命令 | 测什么 | 什么时候不过 |
|---|---|---|
| `roughcut qc film.mp4 --edl edl.json` | 综合响度、真峰值、最大短时响度、黑帧、每个剪辑点和计划差几帧、总长和 EDL 差多少 | 真峰值高于 -1 dBTP、淡入淡出以外有黑帧、剪辑点偏 1 帧以上 |
| `roughcut listen shots.json` | 每镜声音转文字（faster-whisper），按顺序比对剧本台词说了多少 | 某句低于 0.8：模型漏词、重讲，或在沉默处填了乱语 |
| `roughcut sheet film.mp4 -o sheet.jpg` | 均匀取 12 帧拼一张图，给人看或给视觉模型看 | |

`roughcut rules --lang zh` 打印背后的导演规则卡：编剧、审稿、拆镜三段共 48 条能检查的规则，都来自实际拍坏过的地方（机位一动脸就变形、道具从脸前甩过留重影、台词装不进一镜）。[中文](roughcut/rules/director_rules.zh-CN.md) · [English](roughcut/rules/director_rules.md)

## 可选组件

`roughcut[vad]`（Silero VAD）、`roughcut[listen]`（faster-whisper）、`roughcut[color]`（numpy）、`roughcut[all]`。不需要显卡；有 NVIDIA 显卡可加 `--encoder h264_nvenc`，Mac 可用 `h264_videotoolbox`。Linux、macOS、Windows 都在 CI 里跑。

## 许可

MIT。Silero VAD 和 faster-whisper 都是 MIT 许可的可选依赖，不随包分发；渲染调用外部的 FFmpeg 程序。
