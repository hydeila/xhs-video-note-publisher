---
name: xhs-video-note-publisher
display_name: 小红书商品短视频（无配音 F1 风 BGM）到视频笔记
display_name_en: XHS Goods Short Video to Video Note
description: 从一个小红书商品链接出发，用商品原图做一条 20 秒内的竖版展示短视频（HyperFrames HTML→MP4，1080×1440、30fps、无配音、原创合成的 F1/汽车风格 BGM+引擎声，与镜头对拍），做完 ffprobe 验收与分镜抽帧，写视频笔记文案（≤20 字标题、短正文、真话题，可含用户指定活动话题），再把成片、自制封面、标题、正文、话题填进小红书视频发布页并停在「发布」前等用户确认；当用户要"给这个商品做个短视频/做个十几秒的视频/不要配音要有背景音乐/发到小红书视频笔记/加封面和文案"时使用
description_zh: 小红书商品链接 → ≤20s 竖版无配音短视频（原创 F1 风 BGM、引擎声、对拍剪辑、HyperFrames 渲染）→ 视频笔记文案 → 上传小红书视频发布页（自制封面+标题+正文+话题）并停在发布前
description_en: Turn a Xiaohongshu goods link into a <=20s vertical silent-voiceover video with original F1-style BGM and engine SFX, then fill the creator video publish page with a custom cover, caption and real topic tags, stopping before publish
category: marketing
version: 1.0.0
agent_created: true
---

# 小红书商品短视频到视频笔记

一条链路跑完：商品链接 → 5 镜脚本 → 商品原图切图 → 原创 F1 风 BGM（无人声）→ HyperFrames 合成并渲染 → 成片验收 → 视频笔记文案 → 上传到小红书**视频**发布页（自定义封面 + 标题 + 正文 + 真话题）→ **停在发布前，等用户确认**。

姊妹技能：`xhs-goods-note-publisher`（同一套 `cdp.py / fetch_goods.py / compliance_scan.py / constants.py` 与图文笔记侧的 `upload_note.py`）；渲染引擎契约参考 `hyperframes` 技能。本技能自带全部脚本与模板，可独立运行。

## 硬性约束（先读）

- **绝不自动点「发布」**。`upload_video.py` 默认只填不发布；只有用户明确确认后才 `--click-only <target> --publish --xy X,Y`。用户说"发到小红书"但还没看过文案时：先填好 → 摘要+截图+文案全文给用户 → 等一句"确认/发"。
- 成片 **≤20 秒、竖版 3:4（1080×1440）、30 fps、无配音、必须带背景音乐**；BGM 与商品或品类强相关（F1 车模 → 引擎点火车 + 150 BPM 电子），全程**原创合成**，不采样现成音乐/音效。
- 产品像素 100% 来自商品原图（只裁切/缩放/加字/加动效），不 AI 生成产品；画面不出现价格、销量、促销、二维码、站外导流。
- 事实只来自商品页：比例/型号/车手/版本/赛季/材质以「已选」SKU 与规格参数为准；没写的不写（不编重量、手感、升值）。
- 文案与画面都不写「最 / 第一 / 冠军 / 绝对 / 首选 / 闭眼入」等极限词或承诺；`compliance_scan.py` 须 0 命中（初筛，不是平台官方结论）。
- 用户指定的 TAG（如「额外加上 #竞体人年终结算」）必须原样、精确同名地成为真话题；联想不到同名话题要停下来报告，不许用近义词或纯文本假 tag 顶替。
- 首帧（t=0）必须是完整可读的首屏钩子（不能黑场、不能从全透明淡入）。
- 上传后回读不通过（标题超 20 字、封面没生效、话题缺失、正文段数不对）不得汇报"已完成"。

## 依赖

| 依赖 | 用途 | 缺失时 |
|------|------|--------|
| `web-access` 技能 + 已登录小红书的本机 Chrome + `python scripts/cdp.py health` | 抓商品页、上传视频/封面 | 先 `node <web-access>/scripts/check-deps.mjs` |
| Node ≥ 20 + `npx hyperframes@latest`（首次自动下载；`browser ensure` 下载 chrome-headless-shell） | HTML → 视频 合成/检查/快照/渲染 | `npx --yes hyperframes@latest doctor --json` 自检 |
| Python 3.10+ + `numpy` + `pillow` | 合成 BGM、裁图 | `python -m pip install numpy pillow` |
| FFmpeg / ffprobe（9.x 实测） | 成片验收、抽帧、封面、分镜波形图、响度 | 安装 FFmpeg 并加入 PATH |
| 中文字体 `C:/Windows/Fonts/NotoSansSC-VF.ttf` | 片内中文（复制进 `hf/assets/fonts/`） | 换其它本地中文字体并改 `@font-face` |

操作站点前按 web-access 要求先向用户说明浏览器自动化风险提示。

## 流程

### 1. 抓商品、锁定口径

```bash
python scripts/fetch_goods.py "<商品链接>" --out .work/vid/goods --json
```

- 读 `.work/vid/goods/goods.json`：标题、已选 SKU、规格参数；价格/已售/包邮只做内部知情，不进片不进文案。
- 逐张 ViewImage 看 `g01..gNN`：找出「带型号/品牌字的官图」（做首屏卡/尾条）与「白底多视角图」（裁前 3/4、后 3/4）。详见 `references/goods-extraction.md`。

### 2. 写 5 镜脚本（16 s = 5 × 3.2 s）

| 镜 | 任务 | RB22 实战 |
|----|------|-----------|
| 1 首屏 0–3.2s | 大字型号+比例 + 官图，第一帧就完整 | 深蓝底「1:43」286px +「红牛RB22」+ 黄底官图（3 号车+红牛） |
| 2 细节 A 3.2–6.4s | 浅底，正面/前 3/4 | 白底「先看前脸」+ 前 3/4 实拍 + 3 个涂装标签 |
| 3 细节 B 6.4–9.6s | 深底，横移看车尾/侧面 | 黑底「转过来，看车尾」+ 后 3/4 长图 x 0→−880 平移 |
| 4 规格 9.6–12.8s | 品牌色信息卡 | 黄底「1:43」+ 比美高 BBURAGO + 品牌/车手/版本/赛季 |
| 5 收尾 12.8–16.0s | 场景 + 互动提问 + 品牌尾条 | 深蓝「桌面新搭子」+ 提问药丸 + ORACLE 尾条上滑 |

节奏：每镜只讲一件事；每镜有产品实拍 + 一个动效（放大/平移/扫光/上滑）；转场是整屏色块快扫（红/黄/深蓝/红 0.18 s 覆盖 + 斜切擦出），与 BGM 的 crash/啁啾同拍。细节参数见 `references/composition-guide.md`。

### 3. 准备素材（商品原图裁切 + 本地字体/GSAP）

```bash
python scripts/crop_asset.py .work/vid/goods/g01.png .work/vid/hf/assets/img/yellow_promo.png --box 0,850,1500,1520
python scripts/crop_asset.py .work/vid/goods/g01.png .work/vid/hf/assets/img/sponsor.png --box 0,1550,1500,2000
python scripts/crop_asset.py .work/vid/goods/g02.png .work/vid/hf/assets/img/front34.png --box 16,872,1234,1090
python scripts/crop_asset.py .work/vid/goods/g03.png .work/vid/hf/assets/img/rear34.png --box 4,856,1274,1090
# GSAP：从 npx 缓存里的 hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js 复制到 hf/assets/vendor/
# 字体：cp "C:/Windows/Fonts/NotoSansSC-VF.ttf" .work/vid/hf/assets/fonts/NotoSansSC-VF.ttf
```

### 4. 合成原创 F1 风 BGM（无人声、无采样）

```bash
python scripts/synth_bgm.py --out .work/vid/hf/assets/audio/bgm.wav --duration 16 --bpm 150 --scenes 5
ffmpeg -hide_banner -nostats -i .work/vid/hf/assets/audio/bgm.wav -af ebur128=peak=true -f null - 2>&1 | grep -E "I:|Peak:" | tail -3
# 期望 I ≈ -13.5 LUFS（−16..−12 可接受），Peak ≈ -1.0 dBFS
```

- 结构：1 bar 引擎三连（点火/收油/大轰）→ 四拍底鼓 + 拍手 + 16 分踩镲 + 锯齿贝斯（sidechain）+ supersaw 铺底 + 主旋律 → 每个镜头切点 crash + riser + 引擎啁啾 → 尾段大轰 + 低频 boom 收尾。改参数/换风格/高频过亮的教训见 `references/bgm-recipe.md`。

### 5. HyperFrames 工程：check → snapshot → 修 → render

```bash
npx --yes hyperframes@latest init hf --example blank --non-interactive --skip-skills --skill=hyperframes   # 在 .work/vid 下
# 用 templates/index.f1-showcase.html 覆盖 hf/index.html 后改成自己的文案/图片
cd hf
HF="node <npm-cache>/_npx/<hash>/node_modules/hyperframes/bin/hyperframes.mjs"
$HF browser ensure
$HF check --json > ../check.json 2> ../check.err        # 必须 ok:true，解析脚本见 composition-guide.md
$HF snapshot --at 0.05,0.9,4.4,5.8,11.2,12.4,15.8 --no-end --out .shots2 --json   # ViewImage 逐帧验收
$HF render . -o ../out/<name>.mp4 --fps 30            # 480 帧约 1.5 分钟
```

- 契约（`#root[data-composition-id]`、`clip` 时间元素、`window.__timelines["main"]`、只用 `fromTo`、无负 z-index、tween 不越过场景时长、装饰溢出加 `data-layout-ignore`、首帧不淡入）与每条告警修法都在 `references/composition-guide.md`。
- 可接受的遗留 warning：`nested_structure_needs_subcomposition`（内联 section 提示）、扫光/跑马灯类的 `container_overflow/escaped_container`。

### 6. 成片验收 + 交付物

```bash
python scripts/video_check.py .work/vid/out/<name>.mp4 --sheet .work/vid/out/sheet.jpg   # 期望 ALL PASS
ffmpeg -hide_banner -loglevel error -y -ss 1.4 -i <.mp4 绝对路径> -frames:v 1 -q:v 2 "<交付目录>/封面-首屏.jpg"
ffmpeg -hide_banner -loglevel error -y -i <wave.png> -i <sheet.jpg> -filter_complex "[0]scale=1080:-1,pad=1080:ih+8:0:0:0x222222[a];[1]scale=1080:-1[b];[a][b]vstack" "<交付目录>/成片分镜与音轨波形.jpg"
```

- `video_check.py` 校验：1080×1440 / 30 fps / ≤20 s / h264 yuv420p / faststart（moov 在 mdat 前）/ AAC 2ch 48 kHz / LUFS −16..−11 / 真峰值 ≤ −0.3 dBTP。
- Windows：ffmpeg 传含中文路径用**绝对路径**（Git Bash 相对路径会 `Illegal byte sequence`）；检查 JSON 别写 `/tmp`。
- 目录与命名见 `references/workflow.md` §0。

### 7. 写发布文案.md 并过合规

六段结构（`references/copy-and-compliance.md`）：

- 标题 3 条候选 ≤20 字，第 1 条默认；正文 100–200 字、3–4 短段、末段二选一提问；话题 6–10 个（含用户指定 TAG，原样）；`图1（封面-首屏.jpg）` 即封面路径。
- 正文只写画面可见/页面可证的事实，提一句"配了引擎声 BGM，建议开声音看"，不写价格销量。

```bash
python scripts/compliance_scan.py "<交付目录>/发布文案.md"     # 期望：未命中
```

### 8. 上传到小红书视频发布页（停在发布前）

```bash
python scripts/upload_video.py --note "<目录>/发布文案.md" --video "<目录>/<name>.mp4" --dry-run
python scripts/upload_video.py --note "<目录>/发布文案.md" --video "<目录>/<name>.mp4" --shot-prefix "<目录>/publish-video-preview"
```

- 脚本动作：新开后台 tab（`publish/publish?from=homepage&target=video`）→ 传 MP4 等编辑器 → 点 `编辑封面` → 弹窗里上传封面 jpg → 点 `完成` → 填标题（原生 setter）→ `insertText` 填正文 → 逐个真话题（短轮询 + 插入校验，见下）→ 回读校验 + 截两张图 → **停手**，tab 保留。
- 回读摘要必须核对：`封面: 已设置 封面效果评估…`、`标题(≤20字)`、`正文: N 字（不含话题），4 段`、`话题(N)` 全部命中且 `未生成的话题` 为空。截图：`-preview.png`（自定义封面缩略图 + 封面效果评估通过 + 手机预览）、`-preview-body.png`（标题 + 正文 + 蓝色话题）。
- 把摘要 + 文案全文 + 截图给用户，**明确说尚未发布**。确认后才：

```bash
python scripts/upload_video.py --note "<同上 md>" --click-only <target> --publish --xy X,Y
```

  `--xy` = 截图上红色「发布」按钮中心的视口坐标（截图像素 × innerWidth / 截图宽度；1536×674 视口历史实测约 (774,627)，以当前截图为准）。发布后核对 `/publish/success` 或「发布成功」，再到 `https://creator.xiaohongshu.com/new/note-manager` 核对新笔记并截图。
- 选择器、封面弹窗状态判定、话题短轮询、"失败清理误删正文"事故复盘都在 `references/video-publish-page.md`。

### 9. 收尾与汇报

- 回复必须包含：成片参数（分辨率/帧率/时长/大小/响度）、五镜内容、BGM 说明（原创合成、无人声、对拍）、文件路径清单、check/验收结果、上传状态（已填/已确认/已发布）与待确认事项。
- `present_files`：mp4 → 封面-首屏.jpg → 成片分镜与音轨波形.jpg → BGM wav；上传后补 `publish-video-preview*.png` 与 `发布文案.md`。
- 每日工作日志追加：商品、片长规格、BGM 参数、check/验收结果、文案标题与话题、上传/发布状态。

## 脚本清单（均在 `scripts/`）

| 脚本 | 作用 |
|------|------|
| `cdp.py` | web-access CDP 代理（localhost:3456）Python 客户端：health / new / close / eval / setFiles / screenshot / clickXY |
| `fetch_goods.py` | 打开商品页导出 `goods.json` 并下载主图/详情图 |
| `crop_asset.py` | 按 `--box x0,y0,x1,y1` 或 `--ratio` 裁商品图，可 `--width` 缩放 |
| `synth_bgm.py` | 原创 F1 风 BGM + 引擎声合成器（numpy，无采样，`--duration/--bpm/--scenes/--seed`） |
| `video_check.py` | 成片验收（分辨率/比例/帧率/时长/编码/faststart/音轨/LUFS/真峰值）+ 可选分镜抽帧 `--sheet` |
| `upload_video.py` | 上传 MP4、设置自定义封面、填标题/正文、加真话题、回读校验并截图；默认不发布 |
| `compliance_scan.py` | 基线词表 + 用户词表 + 促销/价格/导流模式扫描 |
| `constants.py` | 字数上限、六段结构解析等常量（视频笔记沿用：标题 ≤20、话题 5–10） |

## 参考文档与模板

- `references/workflow.md` — 全流程命令串、产物目录、验收清单。
- `references/composition-guide.md` — HyperFrames 契约、5 镜参数表、转场/扫光/跑马灯写法、`check` 告警对照表、snapshot 视觉验收与版面返工记录、模板用法。
- `references/bgm-recipe.md` — BGM 逐层配方、合成技巧、高频过亮教训、响度质检、换风格与改参数。
- `references/video-publish-page.md` — 视频发布页选择器、封面弹窗流程、真话题短轮询、事故复盘、确认门、发布后核对、改版探查脚本。
- `references/copy-and-compliance.md` — 视频笔记文案六段结构、标题/正文/话题/封面写法、指定话题规则、词表与合规口径。
- `references/goods-extraction.md` — 商品页信息与图片分组（沿用）。
- `templates/index.f1-showcase.html` — RB22 实战成片源码（485 行，5 镜完整实现，可直接改用）。
- `data/compliance-baseline.json` — 保守初筛词表（v1.0.0，注明非官方规则）。
