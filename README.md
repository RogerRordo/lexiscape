# Lexiscape

**每天两张 iPhone 锁屏壁纸，每张学一个英语单词。** 清晨 04:00 和下午 16:00 换图。看沙丘的起伏，记住 *dune*。看水母透出的光，理解 *translucent*。

<p align="center">
  <img src="docs/examples/dune.jpg" width="30%" alt="沙丘的明暗纹理，dune · 沙丘">
  <img src="docs/examples/translucent.jpg" width="30%" alt="光线穿过水母，translucent · 半透明的">
  <img src="docs/examples/skyscraper.jpg" width="30%" alt="城市天际线，skyscraper · 摩天楼">
</p>

Lexiscape 是一个开源的 iPhone 壁纸生成工具，将摄影美学与碎片化英语学习相结合。每天两次自动更换锁屏壁纸，每张摄影作品都配有与画面相呼应的英文单词、音标和中文释义。智能排版让文字自然融入画面。无需安装额外 App，无需付费，无需预存壁纸，也不占用相簿空间。一次设置好快捷指令和自动化，**连续 527 天不重复**。让每一次亮屏，都成为一次不经意的学习。

## 图和词怎么配

从 [Unsplash Dataset Lite](https://github.com/unsplash/datasets) 的摄影标签中找词，用 [ECDICT](https://github.com/skywind3000/ECDICT) 查音标和中文释义。视觉语言模型（VLM）看竖屏裁切后的照片，判断画面能否解释这个词，并从词典里选一个贴切的短义。例如，照片里一只狗戴着 *collar*，这个词就取“颈圈”这一义。

当前词库共 **1,054 对**，每轮中每张照片和每个单词都只出现一次。文字会根据照片的明暗和留白调整颜色与位置。

## 在 iPhone 上使用

用 iPhone 打开下面两个 iCloud 链接，分别添加快捷指令。手机联网即可取图，无需把整套壁纸存进相簿。也可以先[预览本周壁纸](https://rordo.top/lexiscape/)。

| 每天运行时间 | 点击添加快捷指令 |
| --- | --- |
| 04:00 | [Lexiscape · Morning](https://www.icloud.com/shortcuts/aec1ec1f76d5431dbf483c2758897b0b) |
| 16:00 | [Lexiscape · Afternoon](https://www.icloud.com/shortcuts/9fb1fda4c2d947619a0956b41f92e2b9) |

### 设置自动换图

1. **选好墙纸。** 准备一个照片锁屏。在「快捷指令」里点每条指令右上角的「…」，检查最后一步的目标墙纸。截图中的「墙纸 3」是示例。图中同时更换锁定屏幕和主屏幕，若想保留主屏幕，请只勾选「锁定屏幕」。关闭「显示预览」和「裁剪到主体」。
2. **手动试运行。** 两条指令各运行一次，按提示允许访问 `rordo.top` 和更换墙纸。锁屏查看文字是否完整。
3. **创建清晨自动化。** 打开「快捷指令 → 自动化 → ＋ → 特定时间」，设为 **04:00**，勾选「每天」和「立即运行」。点「下一步」，选择 **Lexiscape · Morning**。
4. **创建下午自动化。** 重复上一步，时间改为 **16:00**，选择 **Lexiscape · Afternoon**。两条自动化都需要在自己的手机上创建。手机按当地时间触发，站点按香港时间排期。

<p align="center">
  <a href="docs/examples/shortcut-morning.jpg"><img src="docs/examples/shortcut-morning.jpg" width="40%" alt="Morning 快捷指令的六个操作，包括日期格式、取图地址和墙纸设置"></a>
  <a href="docs/examples/automation-morning.jpg"><img src="docs/examples/automation-morning.jpg" width="40%" alt="清晨自动化设置，特定时间 04:00、每天、立即运行"></a>
</p>

<details>
<summary>iCloud 链接打不开？按左图手动制作快捷指令</summary>

新建快捷指令，命名为 **Lexiscape · Morning**，依次添加以下操作。每一步都可以选用上一步的输出。

1. **当前日期**。
2. **格式化日期**。日期格式选「自定义」，填入 `yyyy-MM-dd`，区域选「英语（美国）」。
3. **URL**。先输入 `https://rordo.top/lexiscape/`，从变量栏插入蓝色的「格式化后的日期」，最后输入 `-04.jpg`。例如 2026 年 12 月 27 日会拼成 `https://rordo.top/lexiscape/2026-12-27-04.jpg`。
4. **获取 URL 内容**。使用默认的 GET 方法。
5. **从输入中获取图像**。输入选「URL 的内容」。
6. **设置墙纸照片**。选择上一步的图像和自己的目标墙纸，关闭「显示预览」和「裁剪到主体」。

复制这条指令，改名为 **Lexiscape · Afternoon**，仅将 URL 末尾改为 `-16.jpg`。然后按上面的步骤试运行并创建两条自动化。

</details>

[Apple 时间触发器说明](https://support.apple.com/guide/shortcuts/apd932ff833f/ios) · [自行部署与手动搭建快捷指令](docs/08-delivery.md)

---

## 开发者指南

[架构](#architecture) · [本地运行](#local) · [扩充词库](#build) · [贡献与发布](#contribute) · [部署](#deploy) · [设计与实验](docs/design.md)

<a id="architecture"></a>
### 项目架构

```mermaid
flowchart TD
  subgraph local["本地建库 · 扩充词库时运行"]
    U["Unsplash Lite"] --> P["① 筛尺寸和裁切比例"]
    U -->|关键词| W["② 还原词形、筛难度"]
    E["ECDICT"] --> W
    P --> C["③ 按图词关联分和稀缺度选候选"]
    W --> C
    C --> V["④ VLM 看图选义"]
    I["Unsplash 照片"] -->|裁切预览| V
    V --> D[("SQLite 审核记录")]
    D --> M["⑤ 全局匹配，同图同词各用一次"]
    M -.->|未达目标且允许补审| C
  end
  M -->|export| J["catalog.json"]
  subgraph publicRun["本地渲染或 GitHub Actions"]
    J --> S["⑥ 按编号、词或日期选图"]
    S --> H["下载高清图并裁成锁屏尺寸"]
    I --> H
    F["仓库字体和系统字体"] --> R["⑦ 测字、选位、配色、合成"]
    S -->|单词、音标、短义| R
    H --> R
    R --> O["JPEG 壁纸"]
  end
  O -->|site| G["⑧ GitHub Pages"]
  G -->|每天两次| A["快捷指令设置锁屏"]
```

①② 分别检查照片能否铺满屏幕、词条是否适合学习。③④ 先用元数据减少请求，再看实际构图排除误配。⑤ 汇总历次有效结果，让更多词拥有独立配图。⑥⑦ 只为选中的词下载照片、绘字。⑧ 提前发布一周的图片，手机按文件名取图。

<a id="local"></a>
### 本地运行

在仓库根目录操作。推荐 Python 3.11+ 和 Ubuntu，以下命令会安装字体、开发工具和 `lexiscape` 命令。

```sh
sudo apt-get update
sudo apt-get install -y python3-venv fonts-sil-gentiumplus fonts-noto-cjk-extra
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'

lexiscape list
lexiscape render --word dune,translucent
```

打开 `output/render/` 查看成品。第一次渲染自动从 Unsplash 下载对应照片，缓存在 `data/cache/photos/`。**使用现有词库无需准备原始数据或 API Key。** 英文字体 Cormorant Garamond Italic 随仓库提供。其他系统可自行将 `GentiumPlus-Regular.ttf` 和 `NotoSerifCJK-Medium.ttc` 放入 `fonts/`，程序也会搜索 `/usr/share/fonts/`。

```sh
lexiscape render --id 1,5,23
lexiscape render --current       # 当前时段的一张
lexiscape render --today         # 当天的两张
lexiscape render --date 2026-12-27
lexiscape render --all           # 整套，首次需要下载全部照片
lexiscape render --word dune --offline
lexiscape site                   # 生成 output/pages/
```

| 路径 | 用途 |
| --- | --- |
| `src/lexiscape/` | 正式 Python 包，包含命令行、建库、渲染和站点生成 |
| `scripts/` | 实验复现、旧数据导入、发布检查等独立工具，日常渲染不用运行 |
| `catalog.json` | 随 Git 发布的词库，供本地和 Actions 直接读取 |
| `fonts/`、`docs/`、`tests/` | 字体与许可、设计记录与示例图、自动化测试 |
| `data/` | 本地原始数据、熟词表、照片缓存和审核账本 |
| `output/` | 可重新生成的壁纸、相簿和站点，Git 忽略 |
| `.github/workflows/pages.yml` | 检查、构建和部署工作流 |

`catalog.json` 是建库的输出，也是每次发布的输入。保留在根目录可以在 PR 中审阅配对变化，清空 `output/` 后仍能重新生成网站。

<a id="build"></a>
### 扩充词库

**1. 自备两份数据。** 仓库没有原始数据下载脚本。下载 [Unsplash Lite ZIP](https://unsplash.com/data/lite/latest) 和 [ECDICT CSV](https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv)，分别存到下表路径。上游更新会改变统计结果，实验版本见[快照校验值](docs/experiments/eda.md)。

| 路径 | 内容 |
| --- | --- |
| `data/raw/unsplash/lite.zip` | 保持压缩，包内需含 photos 和 keywords 的 TSV 文件 |
| `data/raw/ecdict/ecdict.csv` | 含音标、翻译、词频和词形的 CSV |
| `data/known.txt` | 可选，每行一个已掌握的英文原形 |

**2. 先离线检查候选量。** 以下命令只读。全新环境没有本地审核记录，`approved` 和 `matched` 为零是正常的。公开词库无法还原完整审核库。

```sh
lexiscape batch --name library --count 2512 --dry-run
```

**3. 需要新增审核时才配置百炼。** 使用北京区业务空间 ID（以 `ws-` 开头，仅填 ID）和有权调用 Qwen3.7 Flash 的 API Key。以下在 Bash 中运行，输入密钥时不回显。程序直接读取环境变量。

```bash
read -rp 'Workspace ID: ' DASHSCOPE_WORKSPACE_ID
read -rsp 'API Key: ' DASHSCOPE_API_KEY
echo
export DASHSCOPE_WORKSPACE_ID DASHSCOPE_API_KEY
```

下面的命令**会向百炼发送裁切预览与词条并产生费用**。确认数据授权和费率后再运行。示例将 `library` 的累计估算限额设为人民币 1 元，含已用和待结算金额。它不能替代平台限额。`--count` 指整库目标上限。`--review-only` 只入库，不取高清图或渲染。

```sh
lexiscape batch --name library --count 2512 --live --review-only --budget 1
unset DASHSCOPE_API_KEY DASHSCOPE_WORKSPACE_ID
```

每次只运行一个建库进程。备份 `data/cache/audit.sqlite` 和原始数据。中断后已确认的记录可复用，若存在未结算请求，先核账。

**4. 离线重排并导出。** 先看 `matched`。当前快照有 2,512 个候选原形，示例以此为上限。省略 `export` 的 `--count` 会默认截到 1,000 对。确认接受变化后再导出，尤其是从空库起步时，少量结果也会替换原有整份词库。

```sh
lexiscape batch --name library --count 2512 --dry-run
lexiscape export --count 2512
git diff -- catalog.json
```

导出会重新分配历次通过的配对，保留仍可用的词序，允许更换配图。需要本地完整相簿时见[匹配与相簿重建](docs/05-matching.md)。

<a id="contribute"></a>
### 贡献与发布前检查

1. Fork 后从最新 `main` 建分支。使用 GitHub 隐私邮箱提交。修改行为时补测试，改变设计取舍时同步更新对应决策文档。
2. 在虚拟环境中运行与 CI 相同的检查。缺少私有样本时，对应实验测试会跳过。

   ```sh
   ruff format --check src tests scripts
   ruff check src tests scripts
   mypy
   python -m unittest discover -s tests
   ```

3. 查看 `git status` 和 `git diff --cached`。确认不含密钥、熟词表、账本、原始数据或个人截图。提交后在干净工作树中运行以下检查，需预先安装 [Gitleaks 8](https://github.com/gitleaks/gitleaks/releases) 并加入 PATH。

   ```sh
   python scripts/check_public.py
   ```

4. 脚本核对允许公开的文件、被跟踪的忽略项、可达提交邮箱及历史密钥。新增路径需审核后更新允许列表。脚本不会推送。检查通过后，将分支推至自己的 Fork，向上游 `main` 发起 PR，写清改动理由、测试结果和影响。版式改动附前后效果，词库改动注明配对数变化。
5. 维护者在合并发布前复核差异和检查结果。PR 仅执行代码检查，公开检查需本地运行。

<a id="deploy"></a>
### 部署 GitHub Pages

1. 在自己的 GitHub 仓库使用 `main` 作为默认分支，在 **Settings → Actions → General** 允许[工作流](.github/workflows/pages.yml)使用的 GitHub 官方 Actions。无需添加百炼密钥或上传 `data/`。
2. 按 [GitHub Pages 设置说明](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)，在 **Settings → Pages → Build and deployment → Source** 选择 **GitHub Actions**。
3. 在 **Actions → Lexiscape Pages → Run workflow** 选择 `main` 手动运行。确认 `checks`、`build`、`deploy` 依次成功。用部署网址打开首页和当天的两张 JPEG，再按[取图规则](docs/08-delivery.md)配置快捷指令。
4. 工作流每天 UTC 17:17（香港次日 01:17）构建 16 张图。推送词库、代码、字体等指定路径的改动到 `main` 也会触发，单改 README 不会。若[定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)停跑，检查 Actions 状态并手动补跑。

### 实验与更多内容

[设计索引](docs/design.md)按流程图的八个环节列出最终决策、方案对照和复现入口。可直接查看 [200 张照片的模型实验](docs/experiments/trial.md)和[全局重排对照](docs/experiments/audit.md#200-图离线重分配实验)。

## 摄影署名

开篇三张 iPhone 16 Pro 锁屏截图中的摄影来自 Unsplash，依次为 [ysdnsingh](https://unsplash.com/photos/vUqQUabK3e8)、[rocinante_11](https://unsplash.com/photos/vPyhiJjBlSM)、[withfede](https://unsplash.com/photos/lt8JTmjav2Y)。

## 许可证

原创程序代码采用 [AGPL-3.0-only](LICENSE)。Cormorant Garamond Italic 使用 [SIL OFL 1.1](fonts/editorial/cormorantgaramond-OFL.txt)。照片、元数据和词典内容沿用各自授权，见 [Unsplash Dataset 条款](https://github.com/unsplash/datasets/blob/master/TERMS.md) 与 [ECDICT 许可](https://github.com/skywind3000/ECDICT/blob/master/LICENSE)。
