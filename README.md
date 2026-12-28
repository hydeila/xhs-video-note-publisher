# xhs-video-note-publisher

WorkBuddy Skill：**小红书商品链接 → ≤20 秒竖版短视频（无配音 + 原创 F1 风格 BGM）→ 视频笔记文案 → 上传小红书视频发布页并停在「发布」前等确认**。

姊妹技能：[xhs-goods-note-publisher](https://github.com/hydeila/xhs-goods-note-publisher)（同商品链接 → 3 篇图文笔记）。

## 它能做什么

- **抓商品**：打开小红书商品页，导出标题 / 已选 SKU / 规格参数 / 原图；价格、销量、包邮只做内部知情，不进片不进文案。
- **做短片**：HyperFrames（HTML → MP4）5 镜 × 3.2 s，共 16 s，1080×1440 / 30 fps / H.264 + AAC。产品像素 100% 来自商品原图（只裁切、缩放、加字、加动效）。
- **配原创 BGM**：`synth_bgm.py` 纯 numpy 逐轨合成（150 BPM、D 小调、F1 V6 混动引擎轰鸣开场、四拍底鼓 + 侧链贝斯 + supersaw 铺底 + 主旋律、镜头切点 crash/riser/啁啾、尾段大轰收尾）。全程无人声、无采样、无第三方版权素材。
- **验收成片**：13 项 ffprobe/ffmpeg 检查（分辨率、帧率、时长、faststart、编码、AAC、LUFS、真峰值等），并抽 15 帧拼成分镜 + 音轨波形图。
- **写文案**：标题 ≤20 字、正文 100–200 字 4 段、6–10 个真话题（可含用户指定活动话题，必须精确同名）；过一遍保守合规初筛。
- **上传但不发布**：新开后台标签页上传视频 → 弹窗上传自制封面并点「完成」→ 填标题、正文 → 逐个选中联想面板里的真实话题 → 回读校验并截图。**默认不点「发布」**，等用户确认后才有 `--publish` 一步。

## 目录结构

```
xhs-video-note-publisher/
├── SKILL.md                          # 技能入口（流程、硬性约束、脚本清单）
├── references/
│   ├── workflow.md                   # 全流程命令串、产物目录、验收清单
│   ├── composition-guide.md          # HyperFrames 契约、5 镜参数、告警对照、版面返工记录
│   ├── bgm-recipe.md                 # BGM 逐层配方、高频过亮教训、响度质检
│   ├── video-publish-page.md         # 视频发布页选择器、封面弹窗、真话题短轮询、事故复盘
│   ├── copy-and-compliance.md        # 文案六段结构、标题/正文/话题写法、合规口径
│   └── goods-extraction.md           # 商品页信息与图片分组
├── scripts/
│   ├── cdp.py                        # web-access CDP 代理（localhost:3456）Python 客户端
│   ├── fetch_goods.py                # 抓商品页 → goods.json + 原图
│   ├── crop_asset.py                 # 商品图裁切 / 缩放
│   ├── synth_bgm.py                  # 原创 F1 风 BGM + 引擎声合成器
│   ├── video_check.py                # 成片验收 + 分镜抽帧
│   ├── compliance_scan.py            # 文案合规扫描（保守初筛）
│   ├── constants.py                  # 字数上限、六段结构解析等
│   └── upload_video.py               # 视频发布页全流程（默认停在发布前）
├── templates/
│   └── index.f1-showcase.html        # 实战成片源码（红牛 RB22 1:43，485 行，可直接改用）
└── data/
    └── compliance-baseline.json      # 保守初筛词表（非平台官方规则）
```

## 安装

把本仓库放到 WorkBuddy 用户级技能目录：

```bash
git clone https://github.com/hydeila/xhs-video-note-publisher.git \
  ~/.workbuddy/skills/xhs-video-note-publisher
```

Windows 对应 `C:/Users/<你>/.workbuddy/skills/xhs-video-note-publisher/`。

## 依赖

| 依赖 | 用途 |
|------|------|
| Node ≥ 20 + `npx hyperframes@latest` | HTML → 视频的 check / snapshot / render（首次运行 `browser ensure` 会下载 chrome-headless-shell） |
| Python 3.10+ + `numpy` + `pillow` | BGM 合成、裁图、脚本运行 |
| FFmpeg / ffprobe | 成片验收、抽帧、响度、分镜图 |
| [web-access](https://github.com/) CDP 代理（`http://localhost:3456`）+ 已登录小红书与 GitHub 的本机 Chrome | 抓商品页、上传视频笔记 |
| 中文字体（实测 `C:/Windows/Fonts/NotoSansSC-VF.ttf`） | 片内中文，复制到工程 `assets/fonts/` 并写 `@font-face` |

## 快速开始

```bash
# 1. 抓商品
python scripts/fetch_goods.py "<小红书商品链接>" --out .work/vid/goods --json

# 2. 裁切原图（示例）
python scripts/crop_asset.py .work/vid/goods/g01.png .work/vid/hf/assets/img/yellow_promo.png --box 0,850,1500,1520

# 3. 合成原创 BGM（16 s / 150 BPM / 5 镜）
python scripts/synth_bgm.py --out .work/vid/hf/assets/audio/bgm.wav --duration 16 --bpm 150 --scenes 5

# 4. HyperFrames：check → snapshot → render（在 hf/ 工程目录内）
#    templates/index.f1-showcase.html 覆盖为 hf/index.html 后改文案/图片
npx --yes hyperframes@latest check --json
npx --yes hyperframes@latest snapshot --at 0.05,4.4,11.2,15.8 --no-end --out .shots --json
npx --yes hyperframes@latest render . -o ../out/video.mp4 --fps 30

# 5. 成片验收 + 分镜图
python scripts/video_check.py .work/vid/out/video.mp4 --sheet .work/vid/out/sheet.jpg

# 6. 文案合规扫描
python scripts/compliance_scan.py "<交付目录>/发布文案.md"

# 7. 上传视频发布页（停在发布前）
python scripts/upload_video.py --note "<交付目录>/发布文案.md" --video "<交付目录>/<name>.mp4" --dry-run
python scripts/upload_video.py --note "<交付目录>/发布文案.md" --video "<交付目录>/<name>.mp4" --shot-prefix "<交付目录>/publish-video-preview"

# 8. 用户确认后才点发布
python scripts/upload_video.py --note "<同上 md>" --click-only <target> --publish --xy X,Y
```

每一步的完整参数、验收标准与踩坑记录见 `SKILL.md` 与 `references/`。

## 实战案例

比美高 1:43 红牛 RB22（维斯塔潘 #3 · 简装无头盔版）· 16 s 竖版成片：

- 5 镜：首屏大字（1:43 / 红牛 RB22）→ 白底「先看前脸」→ 深色「转过来，看车尾」横移 → 黄底规格卡 → 深蓝「桌面新搭子」+ ORACLE 尾条。
- BGM：1.6 s 三连引擎轰鸣开场 → 150 BPM 电子 → 切点 crash/啁啾 → 尾段大轰；整片 −13.3 LUFS、真峰值 −1.1 dBTP。
- 视频笔记：标题 18 字、正文 142 字 4 段、8 个真实话题（#F1 #红牛车队 #维斯塔潘 #赛车模型 #F1周边 #比美高 #车模 #竞体人年终结算）。

## 几个硬性约定

- **绝不自动点「发布」**：上传脚本只填不发布，用户确认后才 `--publish`。
- **不编事实**：比例、型号、车手、版本、赛季只取商品页「已选」SKU 与规格参数。
- **不用极限词**：最 / 第一 / 冠军 / 绝对 / 首选 / 闭眼入 等不写；`compliance_scan.py` 为保守初筛，不是平台官方结论。
- **指定话题**：用户额外指定的 TAG 必须原样命中为真实话题锚点，搜不到同名话题要停下来报告，不用近义词或纯文本顶替。
- **首帧即钩子**：t=0 必须完整可读，不能黑场或从全透明淡入。
- **原创 BGM**：全部 numpy 合成，人声为零、采样为零。

## 免责声明

- `data/compliance-baseline.json` 是保守初筛词表，不代表平台官方审核标准。
- 上传/发布脚本操作的是你自己已登录的小红书创作者账号；使用前请确认符合平台规则，并自行对发布内容负责。
- 商品图版权归品牌方/店铺所有，本技能只做裁切排版，不生成产品图。
