# 小红书视频发布页：流程、选择器、封面弹窗与确认门

2026-12 实测（创作服务平台改版后仍以此为准；改版时先按 §7 的探查脚本重取选择器，再改 `upload_video.py`）。图文笔记的发布页是 `target=image`（见 `xhs-goods-note-publisher` 技能），**视频必须走 `target=video`**，两套页面 DOM 不同。

## 0. 前置与风险提示

- 本机 Chrome 已登录小红书创作者平台（右上角有账号名）；`python scripts/cdp.py health` → `"connected": true`。掉线先 `node <web-access>/scripts/check-deps.mjs`。
- 操作前向用户说明：平台对浏览器自动化有检测，账号存在被风控的可能；已做低频、真实交互（键盘输入事件 / 建议面板点击），继续即视为接受。
- `upload_video.py` 只新开**后台 tab**，不动用户已有 tab；默认跑完保留 tab 让用户核对/自行点发布。

## 1. 确认门（最重要）

1. 脚本填完 → 回读校验 → 截图两张 → 打印摘要（封面、标题、字数、话题、`未生成的话题`、截图路径）→ **停**。
2. 把摘要 + 文案全文 + 截图给用户，明确说「尚未发布，等你确认」。
3. 用户确认后，在同一 tab 点发布：

```bash
python scripts/upload_video.py --note "<同一 md>" --click-only <target> --publish --xy X,Y
```

4. 成功判据：`publish()` 轮询到 `location.href` 含 `/publish/success`，或页面出现「发布成功」；随后打开 `https://creator.xiaohongshu.com/new/note-manager` 核对最新一条（封面图、标题、发布时间、状态 审核中）并截图留证。
5. 用户自己点了页面上的「发布」同样算完成——之后只需去笔记管理页核对。

**没有用户确认，绝不执行 `--publish` / `--click-only`。** 用户说"发到小红书"但还没看过文案时，先填好、给摘要、等一句"确认/发"；用户说"发吧/直接发"才点。

## 2. 页面结构（`?from=homepage&target=video`）

| 元素 | 选择器 / 特征 |
|------|----------------|
| 上传 input（视频） | `input.upload-input[accept*=".mp4"]`（accept=".mp4,.mov,.flv,...,.ts"） |
| 标题 | `input[placeholder="填写标题会有更多赞哦"]`（与图文页相同，原生 setter 才生效） |
| 正文编辑器 | `.tiptap.ProseMirror`（contenteditable，placeholder「输入正文描述，真诚有价值的分享予人温暖」，计数 `N/1000`） |
| 话题按钮 | `.contentBtn.topic-btn`「话题」（编辑器内输入 ` #词` 亦会触发联想） |
| 联想面板 | `.item`，名字 `.item .name`（文本 `#关键词`）；**点击后**编辑器里生成 `<a class="tiptap-topic" data-topic='{"id","link","name"}'>#词<span class="content-hide">[话题]#</span></a>` |
| 封面区 | `.publish-page-content-cover`；`.cover-plugin-title`「设置封面」；`.cover-edit-entry`「编辑封面」；`.cover-container` 缩略图；`AI 一键生成`「智能推荐封面」/「PK封面」开关 |
| 封面弹窗 | `.d-modal.cover-modal`（打开后 body 下出现 `.d-modal-mask`）；左侧工具 `AI修改/裁剪/模版/贴纸/文字/滤镜`；中间画布；底部缩略帧 + 「上传」；右下 `d-button`「完成」 |
| 封面弹窗的图片 input | `input.upload-input[accept*="image"]`（accept="image/png, image/jpeg, image/*"）——页面上有两个 `.upload-input`，必须带 `[accept*="image"]` 才能选中封面这个 |
| 发布按钮 | 底部居中偏右红色「发布」按钮（在 `xhs-publish-btn` / shadow 里，无文本节点）；底部左侧「暂存离开」 |
| 滚动容器 | `.publish-page`（scrollHeight≈2194, clientHeight≈610），不是 window |
| 布局参数 | 视口 1536×674，dpr 1.25；页面截图 1080 宽展示 |

## 3. 脚本做了什么（`upload_video.py` 主流程）

1. `new_tab(PUBLISH_URL)` → 等 `input.upload-input`。
2. `setFiles(input.upload-input, [mp4])` → 轮询 `AFTER_UPLOAD_JS`：编辑器与标题框都出现、body 文本不含 `上传中|转码中`、不含 `上传失败|…`。16 s/4.7 MB 的文件约 4–6 s 出编辑器，页面提示「检测为高清视频」。大文件最长等 240 s。
3. **封面**（`set_cover`）：
   - JS 点 `.cover-edit-entry` → 等 `.d-modal` 可见且含「设置封面」「完成」；
   - `setFiles('input.upload-input[accept*="image"]', [封面 jpg])` → 等约 2.8 s（画布换成上传图，显示为居中 3:4 预览）；
   - JS 点 `d-modal` 内文本为「完成」的按钮（`button, .d-button` 里按 `innerText.trim()==='完成' && offsetParent` 找）；
   - 成功判据：`document.body.innerText` 出现 `封面效果评估中/封面效果评估通过，未发现封面质量问题/…问题` 的提示，或 `.d-modal` 已从 DOM 消失。**不要用 `offsetParent` 判弹窗关闭**：弹窗节点是异步移除的，轮询期间会短暂存在导致误报失败（实测误报了一次，成片/封面其实已生效——用「封面效果评估」文案判断是可靠的）。
   - 封面要求 3:4（1080×1440 最佳）；上传后页面略等几秒会显示「封面效果评估通过，未发现封面质量问题」。默认不覆盖时不传 `--no-cover` 即可。
4. **标题**：原生 `HTMLInputElement.prototype.value` setter + `input`/`change` 事件；读回 `el.value`。硬上限 20 字（超了页面标红「N/20」）。
5. **正文**：聚焦编辑器 → Range 折叠到末尾 → `document.execCommand('insertText', false, body)`；`\n` 成新段落、`\n\n` 成空段（段间空行）。读回 `paras` 段数与 `bodyCharsNoSpace`（去话题、去空白）。
6. **话题**（`add_tag`，逐词串行，**短轮询**）：
   - 先确认编辑器末尾当前无未完成的话题输入；`execCommand('insertText', false, ' #'+kw)`；
   - **必做插入校验**：0.9 s 后读 `ED_STATE`（`innerText` 末 70 字 + `.tiptap-topic` 数量），必须看到 `kw` 在末尾且话题数未变，否则再试一次；两次都没插入就返回失败（绝不进入清理步骤）。
   - Python 侧每 0.8 s 读一次 `TAG_PANEL`（`.item .name` 去重数组），20 s 内等 `#kw` 精确匹配（忽略大小写；面板通常 1–6 s 出结果，热门词 1 s 内）；
   - 命中 → JS 点该 `.item` 的 `.name` → 轮询 `ED_STATE.n` 增加（+1）才算成功；
   - 没命中 → 仅当「末尾确实是我们刚插入的 `#kw` 且话题数未变」时才 `delete` `len(kw)+2` 次把纯文本删掉，记入 `failed_tags`（带 `seen` 候选列表，便于换词）。
   - 已存在的话题（读 `VERIFY.topics` 的名字集合）自动跳过 → 可以在已填 tab 上用 `--target <id>` 续填/补标签。
7. **回读与截图**：`ed.blur()`、`.publish-page.scrollTop=0`、截图 `<prefix>.png`；滚到 560 截 `<prefix>-body.png`（标题+正文+蓝色话题）；打印摘要。退出码：全部话题成功 0，否则 1（仍保留 tab）。

## 4. 实测的坑（必须记住）

| 现象 | 原因 | 处理 |
|------|------|------|
| **长轮询单个 eval 超时（HTTP 500 `CDP 命令超时: Runtime.evaluate`）** | 把「插入 + 轮询 15–22 s + 点击 + 等计数」塞进一个 JS promise，接近 CDP 30 s 上限；面板慢时必超 | 拆成短调用：Python 侧循环每次 eval < 1 s；`add_tag()` 已是这个结构 |
| **失败清理把正文末尾几十字删掉（真实事故）** | 连续快速加标签时某些 `insertText` 没落地，但旧逻辑仍 `delete` `len(kw)+2` 次，把已有正文剪掉（本次丢了约 33 字 + 2 个话题） | 清理前必须验证「末尾 = 刚插入的 `#kw`」且「话题数未变」；插入失败只重试不删除。已损坏时：聚焦编辑器 → `selectNodeContents` + `execCommand('delete')` 清空 → `js_set_body` 重写全文 → 重新加标签 |
| `no exact suggestion` | 该词没有完全同名话题（面板给的是近义词或长尾，如「F1周边」可能无联想；"维斯塔潘"首次因面板未加载被误判） | 看 `seen` 列表换词；用户指定话题（如 `#竞体人年终结算`）必须用精确同名项，不能拿近似词顶替；重试一次往往就好了 |
| 面板出现一堆「#红薯地新鲜事…」 | 实际查询串只有「红」字（上一次输入残留在面板里） | 忽略，按精确匹配规则自然不命中；或等 1 s 再读一次 |
| 截图 `HTTP 500 CDP 命令超时: Page.captureScreenshot` | 偶发，第一次常超时 | 重试 2–4 次、间隔 2.5 s（`screenshot_retry`） |
| 标题没生效 | 直接改 `el.value` 没走原生 setter / 没派发事件 | 用 `js_set_title` 的写法 |
| 正文粘贴后没有分段 | 用 `innerHTML` 或 `textContent` 赋值 | 用 `execCommand('insertText')` 让 ProseMirror 接管 |
| 页面里点到了「暂存离开」/左上「发布笔记」 | 会存草稿并退出当前编辑 | 不要点这两个；脚本只点弹窗「完成」和（确认后的）红色发布按钮 |
| 想标「笔记含AI合成内容」 | 视频页「更多设置/内容类型声明」里有选项 | 默认不选；先问用户 |

## 5. 发布与发布后

- 读红色「发布」按钮中心的视口坐标：截图上看红色按钮中心像素 (px,py)，`x = px × innerWidth / 截图宽度`，`y = py × innerHeight / 截图高度`（当前布局底栏按钮位置固定，但不同视口/改版必须重算）。历史实测 1536×674 视口约 (774, 627)。
- 点完轮询 `/publish/success` 或「发布成功」字样（脚本 `publish()`，45 s 超时）。若没跳转但页面提示成功 → 记 `body_ok`；若既没跳转也无提示 → 别重复点，先截图看页面是否弹出二次确认（如「确认发布」/违规提示/封面评估中）。
- 用户自己发布时：直接去 `/new/note-manager`，最新一条即本次视频（核对封面缩略图、标题、时间），截图保存为交付证据。
- 发布前若用户改主意要改文案：在同一个已填 tab 上 `--target <id> --force` 重填，或直接改 `发布文案.md` 重跑（新 tab 重来一遍最稳）。

## 6. 内容格式备忘（视频笔记）

- 标题 20 字内；正文 1000 字上限，但本流程写 100–200 字（视频本身讲完了，正文只补充+引导评论）；4 段左右最耐看。
- 话题 6–10 个（含用户指定活动话题）；实测可命中的 F1 类话题：`F1`、`红牛车队`、`维斯塔潘`、`赛车模型`、`F1周边`、`比美高`、`车模`、`竞体人年终结算`。
- 视频 1080×1440 / 30fps / 16 s / 4.7 MB 上传后提示「检测为高清视频」。

## 7. 改版时重新探查选择器

```python
import sys; sys.path.insert(0, "scripts"); import cdp, time, json
t = cdp.new_tab("https://creator.xiaohongshu.com/publish/publish?from=homepage&target=video"); time.sleep(6)
print(cdp.eval_json(t, r"""(() => JSON.stringify({
  inputs: [...document.querySelectorAll('input')].map(i => [i.type, i.className, i.accept, i.placeholder]),
  edit: [...document.querySelectorAll('[contenteditable=true]')].map(e => e.className),
  cover: [...document.querySelectorAll('[class*=cover]')].slice(0, 12).map(e => [e.tagName, (e.className||'').toString().slice(0, 40), (e.innerText||'').trim().slice(0, 20)])
}))()"""))
cdp.screenshot(t, "probe.png")   # 1500 宽的 PNG，看整体布局与底部按钮
```

依次点 `.cover-edit-entry`、`input.upload-input[accept*="image"]` 上传、找「完成」，把新出现的 class 名对照本文件 §2 更新即可。
