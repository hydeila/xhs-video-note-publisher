# 全流程：商品链接 → 无配音 F1 风格短视频 → 小红书视频笔记（停在发布前）

本文把"一条小红书商品链接 → 20 秒内竖版成品短视频 → 上传到小红书视频发布页、封面/标题/正文/话题填好、停在发布前等确认"整条链路串起来。每一步都给出命令、产物和验收口径；第一次实战对象：比美高 1:43 红牛 RB22（维斯塔潘 #3，简装无头盔版），16.0 s，1080×1440，30 fps。

## 0. 产物目录

```
<workspace>/
├── .work/vid/                         临时区（可清理）
│   ├── goods/                         fetch_goods.py 输出：goods.json + g01..gNN
│   ├── hf/                            HyperFrames 工程（index.html + assets/）
│   ├── out/                           渲染出的 mp4
│   └── make_bgm.py / 迭代脚本          可丢弃
└── video-<YYYYMMDD>-<产品短名>-<时长>s/
    ├── <产品短名>-<规格>-竖版16s.mp4     成片（1080×1440 / 30fps / H.264+AAC / faststart）
    ├── 封面-首屏.jpg                    成片首帧截图，作视频封面 + 图文封面
    ├── BGM-<风格>-16s.wav               原创 BGM 独立音轨（48k 立体声）
    ├── 成片分镜与音轨波形.jpg             15 帧抽帧分镜 + 波形，交付时一眼看全片
    ├── 发布文案.md                      六段结构：标题候选/正文/话题/封面文案/配图/元信息
    ├── publish-video-preview.png/-body.png 上传后回读截图（发布前留证）
    └── 发布文案.md 里的图1 = 封面图路径      upload_video.py 默认取它当封面
```

临时区 `.work/` 允许保留到用户确认发布之后再清；交付目录必须自包含（成片、封面、BGM、分镜图、文案、预览截图）。

## 1. 抓商品（事实只来自商品页）

```bash
python scripts/fetch_goods.py "<小红书商品链接>" --out .work/vid/goods --json
```

- 读 `.work/vid/goods/goods.json`：标题、已选 SKU（`已选` 字段）、规格参数、保障/发货/店铺。价格、已售、包邮只做内部知情，**不进视频不进文案**。
- 看 `g01..gNN` 原图：找出哪张是"带型号/车手/品牌字的官图"（做首屏与尾条）、哪张是白底多视角（裁前 3/4、后 3/4）。
- 锁定口径：SKU 名称 → 片内文案（例：`1:43` / `红牛 RB22` / `维斯塔潘 #3` / `简装无头盔版` / `26 赛季` / `合金摆件`）。其它配色只能称"同系列"。
- 细节与坑见 `references/goods-extraction.md`（沿用图文技能的抓取脚本）。

## 2. 定脚本：5 镜 × 3.2 秒（16 秒）或按比例缩放

先写清 5 个镜头的"任务"，再动 HTML（详见 `references/composition-guide.md`）：

| 镜 | 时间 | 任务 | RB22 实战画面 |
|----|------|------|----------------|
| 1 首屏 | 0–3.2 | 第 0 帧就给型号与比例，超大数字 + 产品官图 | 深蓝底「1:43」286px +「红牛RB22」+ 黄底官图（3 号车+红牛） |
| 2 细节 A | 3.2–6.4 | 换浅底，看车头/正面 | 白底「先看前脸」+ 前 3/4 实拍 + 3 个涂装标签 |
| 3 细节 B | 6.4–9.6 | 换深底，横移看车尾/侧面 | 黑底「转过来，看车尾」+ 后 3/4 长图 x 0→−880 平移 + 3 个看点 |
| 4 规格 | 9.6–12.8 | 黄底信息卡，一眼看懂参数 | 「1:43」+ 比美高 BBURAGO + 品牌/车手/版本/赛季 四行 |
| 5 收尾 | 12.8–16.0 | 桌面场景 + 互动提问 + 品牌尾条 | 深蓝「桌面新搭子」+ 提问药丸 + ORACLE 尾条上滑 |

- 时长 ≤ 20 s；16 s = 150 BPM 的 10 个 bar，天然对拍（1 bar = 1.6 s，2 bar = 1 镜）。
- 分镜时长必须与 BGM 的 `--scenes` 对齐（默认 5 镜 → 3.2 s 一切），换镜时间 = crash + 引擎啁啾的落点。
- 每镜只讲一件事，屏上文字 ≤ 3 行主文案 + 1 行小字；不出现价格、销量、促销词、二维码。
- 无配音：信息全靠"大字 + 产品图 + BGM 情绪"，所以首屏数字要大（≥ 260 px）、每镜都要有产品实拍。

## 3. 准备素材（全部来自商品原图，不生成产品）

```bash
# 盒选区：x0,y0,x1,y1（原图像素）；--ratio 可按宽高比取一条；--width 统一到目标宽
python scripts/crop_asset.py .work/vid/goods/g01.png .work/vid/hf/assets/img/yellow_promo.png --box 0,850,1500,1520
python scripts/crop_asset.py .work/vid/goods/g01.png .work/vid/hf/assets/img/sponsor.png      --box 0,1550,1500,2000
python scripts/crop_asset.py .work/vid/goods/g02.png .work/vid/hf/assets/img/front34.png     --box 16,872,1234,1090
python scripts/crop_asset.py .work/vid/goods/g03.png .work/vid/hf/assets/img/rear34.png      --box 4,856,1274,1090
```

- 每张切图放 `hf/assets/img/`，命名即用途：`yellow_promo`（官图带字，做首屏卡）、`sponsor`（底部品牌条）、`front34` / `rear34`（白底多视角长条，做前/后 3/4）。
- 宽长条（如 1218×218）在白底卡里宽度略小于卡宽、留白 20–40 px，圆角 26 px，投影 `0 26px 64px rgba(11,13,23,.10)`；长条会随场景轻微 zoom（scale 1→1.06）或平移（x 0→−880）产生"运镜"。
- 字体 / GSAP 本地化：

```bash
# GSAP：从 hyperframes 自带 vendor 复制（npx 缓存目录，版本号 0.10.x 对应 gsap 3.15）
cp "<npx-cache>/node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js" .work/vid/hf/assets/vendor/gsap.min.js
# 中文字体：Windows 自带 Noto Sans SC 可变字体
cp "C:/Windows/Fonts/NotoSansSC-VF.ttf" .work/vid/hf/assets/fonts/NotoSansSC-VF.ttf
```

- 页面里的 `@font-face { font-family:"Noto Sans SC Local"; src:url("assets/fonts/NotoSansSC-VF.ttf") }`；英文/数字展示字用 `"Oswald","Archivo Black"` 引用即可（快照/渲染时会解析）。

## 4. 合成原创 BGM（F1 风格，无人声，无版权素材）

```bash
python scripts/synth_bgm.py --out .work/vid/hf/assets/audio/bgm.wav --duration 16 --bpm 150 --scenes 5
```

- 产物默认 −13 ~ −14 LUFS、峰值 −1 dBFS、48 kHz 立体声 16-bit；结构：1 bar 引擎轰鸣开场（点火→收油→大轰）→ 四拍底鼓/拍手/16 分踩镲 + 锯齿贝斯 + supersaw 铺底 + 主旋律 → 每个镜头切点 crash + riser + 退挡啁啾 → 尾段长轰 + 低频 boom 收尾。
- 检查响度（必须做，避免"太亮"或"太小"）：

```bash
ffmpeg -hide_banner -nostats -i bgm.wav -af ebur128=peak=true -f null - 2>&1 | grep -E "I:|Peak:" | tail -3
```

- 配方、参数与"第一版高频过亮"的修正记录见 `references/bgm-recipe.md`。要换风格（不是 F1/汽车）就改和弦/音色/律动，但"开场引擎/与商品相关的音效 + 对拍 + 结尾收束"的结构保留。

## 5. HyperFrames 工程、检查与渲染

```bash
HF="node <npx-cache>/node_modules/hyperframes/bin/hyperframes.mjs"   # 或 npx --yes hyperframes@latest ...
cd .work/vid && npx --yes hyperframes@latest init hf --example blank --non-interactive --skip-skills --skill=hyperframes
# 用模板或手写覆盖 hf/index.html（参考 templates/index.f1-showcase.html）
cd hf
$HF browser ensure                                   # 首次：下载 chrome-headless-shell
$HF check --json   > ../check.json 2> ../check.err    # 写 Windows 可见路径，别写 /tmp
$HF snapshot --at 0.05,4.4,5.8,11.2,15.8 --no-end --out .shots1 --json
$HF render hf -o out/<name>.mp4 --fps 30             # 480 帧约 1.5 分钟
```

- `check` 必须 `ok: true`：lint / runtime / layout / motion / contrast / craft / audio 全过。可接受：`nested_structure_needs_subcomposition`（5 个内联 section 的提示）、`container_overflow/escaped_container`（扫光/跑马灯装饰层，`data-layout-ignore` 或 `data-layout-allow-overflow`）。
- 快照逐帧用 ViewImage 看：首帧必须亮且完整、图不被裁、字不压图/不重叠、底部安全区不压字。修完再快照直到干净。
- 详细契约、每个 warning 的修法、布局参数见 `references/composition-guide.md`。

## 6. 成片验收 + 交付物

```bash
python scripts/video_check.py .work/vid/out/<name>.mp4 --sheet .work/vid/out/sheet.jpg
# 期望 ALL PASS：1080x1440 / 30fps / <=20s / h264 / yuv420p / faststart / aac 2ch 48k / -16..-11 LUFS / peak<=-0.3
ffmpeg -hide_banner -loglevel error -y -ss 1.4 -i <mp4> -frames:v 1 -q:v 2 封面-首屏.jpg
ffmpeg -hide_banner -loglevel error -y -i wave.png -i sheet.jpg -filter_complex "[0]scale=1080:-1,pad=1080:ih+8:0:0:0x222222[a];[1]scale=1080:-1[b];[a][b]vstack" 成片分镜与音轨波形.jpg
```

- `video_check.py` 失败项逐条修：分辨率/帧率 → `--fps`/根属性；时长 → 调镜头数/秒数；无音轨 → 检查 `<audio>` 节点与 `data-duration`；响度偏低 → 提高 `synth_bgm.py` 总线驱动（`tanh(mix*1.32)`）或换 seed 后复测；faststart → 渲染器默认满足，若转码过需 `-movflags +faststart`。
- 抽帧分镜里出现整屏色块（红/黄/深蓝）是转场 wipe 的瞬间，不是花屏；交付用分镜图抽帧时避开切点 ±0.2 s。
- Windows 注意：Git Bash 给 ffmpeg 传**含中文的相对路径**会报 `Illegal byte sequence`，用绝对路径；`/tmp` 与 Windows Python 不互通，检查 JSON 写到工程内路径。

## 7. 发布文案（video note md）

六段结构 `references/copy-and-compliance.md`。要点：

- 标题 3 条候选，每条 ≤20 字，第 1 条为默认；例：`1:43的红牛RB22，摆桌上刚刚好`（18 字）。
- 正文 100–200 字（非空白），3–4 个短段，口语、不喊下单；讲画面里看得到的东西（涂装、尾翼、侧箱、摆放场景）；结尾一个二选一提问；可提一句"配了引擎声 BGM，建议开声音看"。
- 话题 6–10 个，都是平台真话题；用户指定的活动话题（如 `#竞体人年终结算`）必须原样保留、放在列表里；标签联想失败要在上传回读里暴露，不允许纯文本假 tag。
- `## 配图与拍摄脚本` 的 `图1（封面-首屏.jpg）` 就是封面图路径（相对 md 所在目录）。
- 过一遍词表：`python scripts/compliance_scan.py <md>` 要"未命中"；同时人工复核极限词/承诺/价格/导流。

## 8. 上传到小红书视频发布页（停在发布前）

```bash
python scripts/upload_video.py --note "<dir>/发布文案.md" --video "<dir>/<name>.mp4" --dry-run
python scripts/upload_video.py --note "<dir>/发布文案.md" --video "<dir>/<name>.mp4" --shot-prefix "<dir>/publish-video-preview"
```

- 脚本：新开后台 tab → 传 MP4 → 等编辑器 → `编辑封面` 弹窗上传封面并 `完成` → 填标题 → 填正文 → 逐个真话题 → 回读校验 → 截两张图（封面+手机预览 / 标题正文话题）→ **不发布**，保留 tab。
- 回读必须核对：`封面: 已设置 封面效果评估…`；标题与预期一致且 ≤20 字；`正文: N 字（不含话题），4 段`；`话题(8)` 全部命中、`未生成的话题` 为空；截图里封面缩略图是自定义封面、手机预览可见封面+标题。
- 把摘要、文案全文、截图给用户，**明确说尚未发布**，等确认。用户确认后才：

```bash
python scripts/upload_video.py --note "<同上 md>" --click-only <target> --publish --xy X,Y
```

  `--xy` 是截图上红色「发布」按钮中心的**视口**坐标：`视口 x = 截图像素 x × innerWidth / 截图宽度`（1536×674 视口、dpr 1.25 时历史实测约 (774, 627)，但页面改版或视口变化后必须每次以当前截图重新换算，不要照抄）。
- 发布后：轮询 URL `/publish/success` 或页面出现"发布成功"；再开 `https://creator.xiaohongshu.com/new/note-manager` 核对最新一条（视频封面、标题、时间、审核状态）。
- 页面结构、封面弹窗、话题短轮询策略与"误删正文"事故复盘见 `references/video-publish-page.md`。

## 9. 收尾与汇报

- 交付目录文件清单 + 成片参数 + 分镜表 + BGM 说明（原创合成、无人声）+ 校验结果 + 上传状态（已填/已确认/已发布）。
- `present_files` 依次：mp4 → 封面 → 分镜波形图 → BGM；上传后补预览截图与文案 md。
- 工作日志追加：商品、片长/规格、BGM 参数、check 结果、文案标题与话题、上传/发布状态。

## 验收清单（打勾才算完成）

- [ ] 成片 ≤20 s、1080×1440、30 fps、H.264+AAC、faststart、LUFS −16..−11、峰值 ≤ −0.3 dBTP
- [ ] 第 0 帧即完整首屏（不是黑场/半透明淡入）；5 镜每镜图清、字不压图、不溢出安全边距
- [ ] 全片无价格/销量/促销词；SKU 口径与商品页一致；产品像素全部来自商品原图
- [ ] BGM 与主题相关（F1 引擎+电子）、无人声、原创合成、无版权素材、切点与画面同拍
- [ ] `hyperframes check` 全 ok；`video_check.py` ALL PASS；`compliance_scan.py` 未命中
- [ ] 上传页回读：封面自定义 + 标题 ≤20 + 正文段数/字数 + 全部真话题（含用户指定话题）
- [ ] 停在发布前，摘要+截图给用户并得到确认（或用户自行点击发布后去笔记管理页核对）
