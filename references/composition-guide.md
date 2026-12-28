# HyperFrames 合成规范：16 s 商品展示短片（HTML → MP4）

本文件是 `templates/index.f1-showcase.html`（RB22 实战模板，485 行，可直接改用）的说明书：工程怎么搭、场景怎么写、`check` 每条告警怎么修、渲染命令与常见坑。

## 1. 工程与命令

```bash
npx --yes hyperframes@latest init hf --example blank --non-interactive --skip-skills --skill=hyperframes
# hf/ 下得到 index.html（blank 模板）+ hyperframes.json + meta.json + package.json + assets/
```

- CLI 也可直接用缓存的入口（避免每次 npx 解析）：`node <npm-cache>/_npx/<hash>/node_modules/hyperframes/bin/hyperframes.mjs <cmd>`；版本以 `npx --yes hyperframes@latest --version` 为准（实战 0.10.79）。
- 首次渲染前 `hyperframes browser ensure`：下载 `chrome-headless-shell` 到 `~/.cache/hyperframes/chrome/...`（Windows：`C:\Users\<u>\.cache\hyperframes\chrome\`）。不下就会 `check/render` 报找不到浏览器。
- 常用命令：

| 命令 | 用途 |
|------|------|
| `check --json` | lint / runtime / layout / motion / contrast / craft / audio 八项体检；`ok:true` 才能渲染 |
| `snapshot --at 0.05,1.6,4.4 --no-end --out .shots1 --json` | 指定秒数离线截帧 + contact-sheet.jpg，用来做视觉验收（改一版看一版） |
| `render hf -o out/xx.mp4 --fps 30` | 输出 MP4（H.264 + AAC，faststart；480 帧 1080×1440 约 1.5 分钟，software gpu） |
| `doctor --json` | 环境自检（whisper/TTS/Docker 缺失不影响本流程；HeyGen 未登录不影响） |

- **把 JSON 重定向到 Windows 可见路径**（如 `../check.json`），别写 `/tmp`：Git Bash 的 `/tmp` 与 Windows Python 的 `/tmp` 不是同一个地方。
- `check` 偶发打印 `[WARN] could not remove an intermediate path ... captured-frames`（safe-delete 拦截了 500 个中间帧的批量删除）——不影响成片，可忽略。

## 2. 合成契约（写错就不出画面）

- 根节点：`<div id="root" data-composition-id="main" data-start="0" data-duration="16" data-width="1080" data-height="1440" data-fps="30">`（宽高 fps 以根节点为准；1440 高对应 3:4）。
- 每个按时间出现的元素带 `class="clip"` + `data-start` `data-duration` `data-track-index`：本片用 5 个 `<section class="scene clip" data-start="0|3.2|6.4|9.6|12.8" data-duration="3.2" data-track-index="0">` 做 5 镜；音轨 `<audio id="bgm" class="clip" src="assets/audio/bgm.wav" data-start="0" data-duration="16" data-track-index="1" data-volume="1">`（`data-track-index` 不要和画面轨冲突）。
- 时间线脚本：`<script src="assets/vendor/gsap.min.js"></script>`（本地 GSAP，别引 CDN）；`window.__timelines = window.__timelines || {}; const tl = gsap.timeline({ paused: true, defaults: { ease: "power3.out" } }); ...; window.__timelines["main"] = tl;`。
- **所有 tween 必须用 `fromTo`**（`from` 会被 lint 拒）；同一元素不要写两段 `fromTo` 基线冲突的动画（重复 fromTo → `gsap_repeated_fromto_without_baseline`）。
- 不要在 GSAP 已经改 transform 的元素上再写 CSS `transform`（会被覆盖）；负 `z-index` 会报 `negative_z_index`，用 `z-index: 0/1` + 正常文档流层级。
- 不要用 `Date.now()` / `Math.random()` 生成画面内容（快照/渲染不一致）。
- 资源用相对路径 `assets/...`；所有会动的时钟都来自 tl 的绝对秒数 `tl.fromTo(sel, {...}, {..., duration: d}, startTime)`，**startTime + duration 不得超过该元素所在场景的结束时间**（否则 `gsap_tween_exceeds_duration`）。
- 装饰性溢出层（扫光、跑马灯、大圆点、贴边斜纹）加 `data-layout-ignore`，或 `data-layout-allow-overflow`，否则 layout 检查报 `container_overflow/escaped_container`。

## 3. 五镜结构（16 s = 5 × 3.2 s；1.6 s/bar @150 BPM）

场景时间 = `[0, 3.2, 6.4, 9.6, 12.8, 16.0]`，每镜的进出场动画都写在 `[start, start+3.2)` 内。以下参数即模板里的取值，可直接套用再改文案/换图：

| 镜 | 背景 | 主色/字 | 核心元素与动效（startTime 相对镜起点） |
|----|------|---------|--------------------------------------|
| s1 | 深蓝 `#05070f` + 红/黄径向光晕 + 斜向网格 + 速度线 | 黄 `#ffd400` 大字 + 红描边阴影 | 顶部小标「BBURAGO 比美高 / 26 赛季」；`1:43` 286 px（0.15 s 起从 1.25 缩到 1，**首帧 from opacity 0.78、y 24 起，不能从 0 开始**）；`红牛RB22` 134 px；副标「【#3】维斯塔潘 · 合金赛车模型」；黄色圆角卡（`yellow_promo.png` 1080 宽）+ 扫光；脚注「26 赛季涂装 —— 简装无头盔版」 |
| s2 | 浅纸白 `#f7f8fb→#eef1f6` + 左侧 28 px 红条 + 右上淡圆环 + 右下幽灵「3」 | 墨黑 `#0b0d17` + 黄高亮条 | eyebrow「DETAIL 01 / 前脸」；标题「先看前脸」138 px，黄色高亮条自左 scaleX 0→1；副标；白色圆角卡 1004×214（`front34.png` 960 宽，scale 1→1.06）；3 个胶囊 chips（ORACLE 涂装 / Red Bull 红牛 / Mobil 1 标识）；底行「1:43 [合金摆件] 维斯塔潘 #3」；扫光 |
| s3 | 深黑蓝 `#090c14` + 蓝/红径向光 | 白 + 黄 + 红 | eyebrow「DETAIL 02 / 车尾」；标题「转过来，看车尾」；徽标「3 VERSTAPPEN」；白色视窗 1008×534，`rear34.png` 1900 宽，`x: 0 → −880`，`sine.inOut`，时长 ≤ 镜长−0.2；3 个看点标签（ORACLE 尾翼 / Mobil 1 侧箱 / 红色公牛涂装）；底部跑马灯幽灵字「RB22 · ORACLE RED BULL RACING」 |
| s4 | 红牛黄 `#ffd400` + 大「1:43」幽灵底 | 墨黑 | eyebrow「SPEC / 一眼看懂」；左「1:43」284 px；右品牌块「比美高 / BBURAGO / 合金摆件」top 196；分隔线；4 行规格（品牌 比美高 Bburago / 车手 维斯塔潘 #3 / 版本 简装无头盔版 / 赛季 26 赛季 · RB22）；白卡 940 宽（`front34.png`）+ 扫光；**不要放斜纹压住文字**（第一版曾因斜纹覆盖品牌字返工，直接 `#s4-stripes{display:none}`） |
| s5 | 深蓝 `#0a1030` + 蓝光晕 + 斜切色块 | 白 + 黄 | eyebrow「BBURAGO · 1:43 · RB22」；标题「桌面新搭子」+ 黄色下划线；白卡 972×216（`front34.png` 940）+ 扫光；副标「1:43 红牛 RB22 · 维斯塔潘 #3」；黄色药丸提问「放桌面，还是展示柜？」（scale 0.82→1 pop）；底黄线 + `sponsor.png`（ORACLE 尾条，1080×324，从底部 y 110 滑入到 1116） |

### 转场

- 整屏色块擦除：每镜第一个子元素 `<div class="wipe" data-layout-ignore style="background:#e10600">`，`.wipe{position:absolute;left:-25%;top:-5%;width:150%;height:110%;z-index:60}`，从 `xPercent:0 → 132`，`0.52 s power4.inOut`，起始时间 = 镜起点。颜色：s2 红 `#e10600`、s3 黄 `#feed01`、s4 墨 `#0b0d17`、s5 红 `#e10600`。整屏纯色覆盖约 0.18 s 后快速扫出——和 BGM 的 crash/引擎啁啾同拍，抽帧验收时不要把它当花屏。
- 每镜的其余元素在 wipe 末尾（≈ start+0.14）开始入场，错峰 0.05–0.16 s。
- 需要的话可在 s1 做"先从暗场 0.1 s 亮起"，但**首帧（t=0）必须是可读的完整首屏**（HyperFrames 规则：第一帧即钩子，不能黑场/纯 logo）。

### 排版与可读性

- 画布 1080×1440；左右安全边距 72–88 px；底部 120 px 不放关键信息（平台 UI 会压）。
- 标题 130–140 px/900 字重；数字展示 280+ px（Oswald/Archivo Black）；副标 36–40 px/500；脚注 30–34 px；标签 34 px。
- 浅底用墨黑 `#0b0d17`，深底用白 `#fff` + 黄 `#ffd400`；红只用 `#e10600`（品牌红），蓝 `#1c36d8`。
- 中文字体只保留一套本地 `Noto Sans SC Local`（`assets/fonts/NotoSansSC-VF.ttf`），避免缺字回退。
- 文案最小可读停留：一个元素出现后到镜头结束 ≥ 1.2 s（`line_unread` craft 规则会查，出现太晚的短行会被点名 → 把入场时间提前到 start+0.24 之前，或合并进标题）。

## 4. `check --json` 告警对照表（实战全部见过）

| code / 级别 | 含义 | 修法 |
|---|---|---|
| `gsap_repeated_fromto_without_baseline`（lint） | 同一元素两段 `fromTo` 的起始状态不一致 | 合并成一段，或第二段用 `to` 包裹在同一个 fromTo 序列里；装饰动画只保留一次 fromTo |
| `gsap_tween_exceeds_duration`（lint） | tween 结束晚于元素 `data-start+data-duration` | 缩短 duration 或提前 startTime（例：s3 横移 2.94 s 必须在 9.6−6.52 内结束） |
| `negative_z_index`（lint） | 用了负 z-index | 改 0/1 层级或放平级文档流 |
| `nested_structure_needs_subcomposition`（warning） | section 里嵌套了很多 div，时间线只显示一条（提示级别） | 可接受；要消除得把每个场景拆成 `compositions/s1.html` 用 `data-composition-src` 挂载（工程量大，16 s 短片没必要） |
| `timeline_track_too_dense`（info） | 同一文件 5 个以上时间元素 | 可忽略 |
| `container_overflow` / `escaped_container`（warning/info） | 扫光/跑马灯等绝对定位元素超出容器 | 装饰层加 `data-layout-ignore`；卡内扫光把父容器 `overflow:hidden` 并在子元素标 `data-layout-ignore`；`#s5-sheen` 的 warning 不影响成片 |
| `line_unread`（craft） | 某行字出现太晚、停留太短 | 提前入场（≥ start+0.24），或删掉这行并进其它行；改完重跑 check 应为 0 |
| `audio` 节点失败 | `<audio>` 路径/时长不对 | `src="assets/audio/bgm.wav"`，`data-duration` 与 BGM 一致（16） |

解析 check JSON 的小脚本（放在工程目录跑，输出写到 `../check.json`）：

```python
import json
d = json.load(open("../check.json", encoding="utf-8"))
print("overall ok:", d.get("ok"))
for sec in ("lint", "runtime", "layout", "motion", "contrast", "craft"):
    o = d.get(sec, {})
    bad = [f"{f.get('severity')}:{f.get('code')}:{f.get('selector')}" for f in o.get("findings", []) if f.get("severity") != "info"]
    print(sec, "ok=", o.get("ok"), bad)
print("audio", d.get("audio", {}).get("ok"))
```

## 5. 视觉验收（snapshot）与常踩的版面坑

- 命令：`$HF snapshot --at 0.05,0.9,4.4,5.8,11.2,12.4,15.8 --no-end --out .shots2 --json`，生成 `frame-XX-at-Xs.png` + `contact-sheet.jpg`；用 ViewImage 看 contact-sheet 和逐帧 PNG。
- 必看的 4 个时间点：`0.05`（首帧亮度/完整度）、每镜中段（图有没被裁、字有没压图）、每镜末尾（脚注/品牌字出全没）、`15.8`（收尾）。
- 实战返工记录（照做可避免）：
  1. **首帧太暗**：`fromTo` 的 `from` 写了 `opacity: 0.05` → 快照 0.05 s 几乎全黑。首屏元素的 from 必须 `opacity ≥ 0.75`、`y ≤ 30`，或干脆只做 scale/字距变化。
  2. **s2 图带太细、右缘被裁**：白卡原高 214 但图片 1040 宽超出 1004 卡宽。改 `#s2-imgwrap{left:38;top:548;width:1004;height:214;overflow:hidden;border-radius:26px;background:#fff}`，`#s2-img{width:960}`，`display:flex;align-items:center;justify-content:center`。
  3. **s2 下半部空**：chips 顶到 856、底行「1:43 合金摆件 维斯塔潘 #3」顶到 1052（`big` 96 px）。
  4. **s4 斜纹压住「比美高」**：装饰斜纹与文字抢位 → 去掉斜纹，品牌块 top 196，白卡 top 1018。
  5. **文案错层**：每改一次坐标就重跑 snapshot，不要一次改 5 处再一起看。
- 横向长图（1218×218 之类）在卡内要留 20–40 px 内边距；zoom 到 1.06 时宽度别超过卡宽（960×1.06=1017 > 1004 会裁边——所以放在 1004 卡里的 img 宽 960 时 scale 上限 1.04，或在卡上加 `overflow:hidden` 接受轻微裁切）。
- 生成封面：`ffmpeg -ss 1.4 -i out.mp4 -frames:v 1 -q:v 2 封面-首屏.jpg`（选一个首屏完全展开、无 wipe 的帧；1.4 s 通常合适），封面 1080×1440 直接满足 3:4。

## 6. 模板使用方式

1. `templates/index.f1-showcase.html` 是 RB22 实战成片源码，可直接复制为 `hf/index.html` 后改：标题/副标/规格行/脚注文案、`assets/img/*.png` 切图、`#s2/#s3` 的图宽与平移距离、`@font-face` 路径。
2. 换品类（非汽车）：保留"深色首屏大字 + 浅底细节 A + 深底细节 B + 品牌色规格卡 + 场景收尾"的节奏与 CSS 结构，换配色变量 `--red/--yellow/--blue` 与字体即可；BGM 同步换成对应风格（`synth_bgm.py` 的引擎段可换成鼓点/环境音）。
3. 模板依赖的资源（不在模板文件里，要自己放）：`assets/vendor/gsap.min.js`、`assets/fonts/NotoSansSC-VF.ttf`、`assets/img/{yellow_promo,sponsor,front34,rear34}.png`、`assets/audio/bgm.wav`。缺任何一个，`check` 的 runtime/audio 或画面会直接报错。
