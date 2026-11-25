# Auto-CC：CloudCampus 工具



## 文件与运行环境

```text
Auto-CC/
├── README.md
├── solve_h5p.py
├── list_upload_assignments.py
├── upload_homework.py
├── pull_materials.py
├── homework/             # 放入“作业ID.扩展名”
├── browser.py
├── cdp_bridge.mjs
└── js/{h5p,homework,materials}/*.js
```

需要 Python 3.10+ 和 Node.js 20+，脚本本身没有第三方 Python 依赖。Windows 上推荐使用 Edge 的本地 CDP 端口。浏览器需要先由用户登录 CloudCampus。CDP 使用独立的浏览器配置目录，避免与正在运行的常用浏览器配置冲突。

Windows PowerShell 启动示例：

```powershell
& "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --remote-debugging-port=9222 --user-data-dir="$env:LOCALAPPDATA\Temp\cloudcampus-cdp-profile" "https://www.cloudcampus.com.cn/course/view.php?id=12519"
```

打开的新窗口若要求登录，先在该窗口完成登录。保持窗口开启，然后在本目录运行：

```powershell
python solve_h5p.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --inspect --out inspect.json
python solve_h5p.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --only 664639,668233 --out results.json
```

`--inspect` 只读取题型、当前实例分数和成绩报告，不作答。正常运行会先读取成绩报告，自动跳过已有 100% 成绩的活动。明确要重新作答时使用 `--redo`。

运行课程内所有尚未满分的 H5P：

```powershell
python solve_h5p.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --out results.json
```

如果已经有课程扫描生成的 `inventory.json`，可用 `--from-scan` 直接读取其中的 H5P 清单：

```powershell
python solve_h5p.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --from-scan .\scan\inventory.json --inspect
```

## 命令行接口

| 参数                    | 含义                                                                                                                                 |
| --------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `--course-id ID`      | 必填，Moodle 课程编号。                                                                                                                    |
| `--base-url URL`      | 站点根地址。省略时从选中的已登录标签读取域名。                                                                                                            |
| `--browser NAME`      | `auto`、`cdp`、`edge`、`chrome`、`safari`、`brave`、`arc`、`opera`、`vivaldi`、`chromium`、`webdriver`。Windows 上 `edge` 等 Chromium 名称使用 CDP。 |
| `--cdp-port PORT`     | CDP 端口，默认 `9222`。                                                                                                                  |
| `--webdriver-url URL` | WebDriver 服务地址，使用 `--browser webdriver` 时传入。                                                                                       |
| `--tab ID`            | 指定现有 CDP 标签 ID 或 WebDriver 窗口句柄。                                                                                                   |
| `--from-scan PATH`    | 从原项目的 `inventory.json` 读取活动清单。省略时扫描课程页面。                                                                                           |
| `--only ID,ID`        | 只检查或作答列出的活动编号。                                                                                                                     |
| `--inspect`           | 只读预检。                                                                                                                              |
| `--redo`              | 包含成绩报告中已有 100% 的活动。                                                                                                                |
| `--no-fix-books`      | 逐页阅读 InteractiveBook 后跳过完成分记录。                                                                                                     |
| `--out PATH`          | JSON 输出路径，默认 `h5p_results.json`。                                                                                                   |

环境变量 `SKILL_BROWSER` 可设置默认浏览器后端。WebDriver 的能力配置可通过 `SKILL_WD_CAPABILITIES` 提供 JSON。退出码 `0` 表示所选活动未报告错误，`1` 表示至少一项失败。

## 输出接口

输出文件包含课程编号、站点、运行模式和 `activities` 数组。每项至少包含 `id` 和 `title`。预检项还包含 `library`、`score`、`maxScore`、`gradebook`。作答项包含 `steps`、`state`，必要时包含 `completion` 或 `xapi`。失败项包含 `error`。已有满分且被跳过的项目包含 `status: "skipped_full_credit"`。

```json
{
  "course_id": 12519,
  "base_url": "https://www.cloudcampus.com.cn",
  "mode": "solve",
  "activities": [
    {
      "id": "664639",
      "title": "Activity B",
      "gradebook": "100.00 %",
      "status": "skipped_full_credit"
    }
  ]
}
```

Python 代码可复用 `browser.py` 中的 `create_driver(browser, cdp_port, webdriver_url, tab)`。返回的驱动提供 `new_tab(url)`、`close_tab()`、`navigate(url)`、`eval_js(expression)`、`url()`、`screenshot()`、`wait_for(expression, timeout)`。`cdp_bridge.mjs` 从标准输入读取单行 JSON，字段包括 `action`、`port`、`tab`，操作所需时再传 `code` 或 `url`。它向标准输出返回 `{ "ok": true, "value": ... }`，错误时返回 `{ "ok": false, "error": "..." }`。H5P JS 文件导出形如 `data => result` 的表达式，由 `solve_h5p.py` 注入同源 H5P iframe 执行。

## 支持范围与核验

`mod_hvp` 支持 DragText、Blanks、FindTheWords、SortParagraphs、QuestionSet、Flashcards 和 InteractiveBook。`mod_h5pactivity` 支持本课程使用的双层 iframe InteractiveBook 与 SingleChoiceSet。Flashcards 和 QuestionSet 使用活动自身的 `getXAPIData()` 报告调用平台 xAPI 接口。InteractiveBook 在读完后默认调用 H5P 完成接口。运行结果应以成绩报告复核，尤其在 H5P 插件版本或页面结构变化后。

`--redo` 会产生新尝试。核心 H5P 活动在开始时会重置活动实例以清除残留的局部状态。脚本不会登录、修改教师评分或改动截止时间。

## 材料上传作业要求清单

在已登录的 CDP 浏览器窗口保持开启时运行：

```powershell
python list_upload_assignments.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --out upload_requirements.md
```

命令只访问课程的作业索引、作业说明和提交编辑页，不保存表单。输出 `upload_requirements.md` 和同名的 `upload_requirements.json`。清单包含作业标题、章节、链接、原文说明、当前提交状态、是否同时接受在线文字及页面显示的上传限制。若编辑页无法访问，作业列入“上传类型待确认”，不会被默默排除；退出码 `2` 表示存在待确认项，`0` 表示全部类型已确认。

如果另有课程扫描快照，也可以从 `inventory.json` 和 `assignment_forms.json` 生成历史清单：

```powershell
python list_upload_assignments.py --course-id 12519 --from-scan .\scan\inventory.json --forms .\scan\assignment_forms.json --out upload_requirements.md
```

快照模式保留历史扫描时的作业要求与上传类型，报告会标注来源。[course_upload_assignments.md](course_upload_assignments.md) 是课程 12519 的通用参考清单，不含个人提交状态；需要最新要求时使用上面的浏览器命令重新扫描。实时生成的 `upload_requirements.md/json` 属于个人运行结果，已由 Git 忽略。

## 批量提交已完成的作业文件

把已经完成的文件放进 `homework/`，文件名须为**数字作业 ID + 扩展名**，例如 `homework/671935.wav`、`homework/668591.docx`、`homework/675607.png`。音频、写作文件、图片、思维导图文件均可按此规则处理。一个 ID 只对应一个文件；执行文件和脚本文件会被拒绝。目录中的个人作业文件被 `.gitignore` 排除，不会随代码提交。

先检查本地文件名，再在已登录的浏览器里核对课程作业和上传入口：

```powershell
python upload_homework.py --course-id 12519
python upload_homework.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --inspect
```

确认后批量上传并完成 Moodle 提交流程：

```powershell
python upload_homework.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --submit
```

脚本逐项验证 ID 属于该课程、提交表单支持文件上传、文件扩展名符合网页允许的类型、草稿区出现指定文件，以及最终页面显示文件名和“Submitted for grading”。已有提交或已有文件的作业默认跳过，不覆盖；若已提交的是不同文件名，会报告 `submitted_different_file` 供核对。若平台要求勾选“本人原创”声明，脚本会停在该项并记录 `confirmation_required`；确认确属本人作品后，才可增加 `--confirm-original-work` 让脚本勾选。`--only 668591,675607` 可只处理指定作业。结果逐项写入 `homework_upload_results.json`，失败后可用报告定位问题并重新运行。

默认命令仅预览本地文件，`--inspect` 只读取网站，只有 `--submit` 会上传和提交。脚本不生成、修改作业文件，也不伪造提交状态。退出码 `0` 在预览模式表示文件名有效，在预检模式表示可上传或已提交，在提交模式表示已提交或原本就已提交；`1` 表示存在待处理或失败项目。

## 拉取课程材料

在已登录的浏览器中运行以下只读命令；默认收集课程所有作业相关的章节原文、作业说明和匹配到的课程资源，并下载可访问的附件到 `materials/`：

```powershell
python pull_materials.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp
```

只处理指定作业、或扩大到课程索引中所有资源：

```powershell
python pull_materials.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --only 676417,668591,668679,670940,674573
python pull_materials.py --course-id 12519 --base-url https://www.cloudcampus.com.cn --browser cdp --all-resources
```

结果为 `materials/report.md`、`materials/report.json`、`materials/assignments/作业ID.md`、章节文本、网页文本及附件文件。每个作业有独立清单，资料文件可点击打开；报告保留来源链接，并区分直接链接与按标题匹配的候选资料。默认扫描全部章节文本以便发现前后课程中的提示；`--selected-sections-only` 只扫描所选作业章节，`--reuse-sections` 可复用已抓取的章节文本。单文件默认上限 25 MB，可用 `--max-mb` 调整。网站没有提供的课堂原稿、个人经历或未公开阅读材料会明确留待补充，命令不会编造。
