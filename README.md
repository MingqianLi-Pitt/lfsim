# LFSim — 大画幅与胶片前期模拟器（Blender / Cycles）

GPL-3.0-or-later。需要 Blender 4.5 或更新版本，渲染器用 Cycles（CPU，或 NVIDIA OptiX）。

## 安装
Edit → Preferences → Get Extensions → 右上角 ⌄ → Install from Disk → 选择 `lfsim-0.3.0.zip`（不用解压；装新版会直接覆盖旧版）。
装好后在 3D 视图按 `N`，侧边栏出现 **LFSim** 标签。

## 推荐流程
1. **场景**：添加人物（真实身高）。
2. **相机**：选中相机 → 侧边栏「相机 (大画幅)」或属性面板 → Make View Camera → 选机身、镜头、对焦、移轴。
3. **太阳与天空**：应用天空 → 选日期、时间、天气；「日落」「蓝调」按钮直接跳到对应时刻。
4. **曝光**：胶片、ISO、快门、滤镜（81A/B/C 等）。光圈就是相机的光圈。皮腔、滤镜、倒易律补偿自动计入。
5. **器材与灯光**：先选中被摄人物 → 添加灯（灯头 + 附件 + 色片 + 灯架，按"相对相机-被摄轴"的角度和距离摆放）→ 添加反光板 → 入镜检查。
6. **测光**：选中人物 → 添加测光点（自动放在脸前）→ 测光。读出环境光 lux / EV、闪光、自然光与人造光的光比、建议光圈，并提示当前设定过曝还是欠曝。
   选中一盏灯 →「按光比设功率」：让这盏灯比自然光亮（或暗）N 档。
7. **曝光分区分析**：整张画面每个区域比中灰亮暗几档，对照胶片宽容度（E100：约 −3 ~ +2.3 档）。
8. **胶片预览**：打开后渲染和视图都按胶片显示（反转片 = 灯箱上的正片）。
9. **拍摄单**：导出可打印的网页（相机参数、灯位、测光、俯视平面图、预览图），保存在 .blend 旁边的 `lfsim_shots` 文件夹。

## 0.3 新增
- **对焦到选中物体**：选中人物（自动对准脸）或任何物体，按镜头光轴方向算对焦距离和皮腔。
- **水平对准选中物体**：相机只转方向、保持水平（不俯仰），用升降来构图，和大画幅的用法一致。
- **视图中显示真实画框**：在 3D 视图里画出含升降、平移、俯仰、摇摆的实际取景框，实体模式下也能准确摆机位。
- **镜头列表**：把整个布置（相机、移轴、曝光、时间天气、灯和反光板的位置与功率）存成一个个镜头，随时切换；「导出全部镜头」一次生成包含所有镜头的拍摄单，每个镜头自动测光、附预览图。
- **对比渲染**：同一个镜头按时间（比如日落前一小时到蓝调结束，每 10 分钟一张）、按天气（晴/薄云/阴/厚阴）或按灯光功率（满功率到 1/32）各渲染一张，附每张的测光读数，生成对比页。时间对比可以选择每张按测光自动调快门。
- **地面设置会改变场景地面**：选「积雪」时地面变成雪的反射率。阴天下雪地大约给脸部多 1 档的自然补光。

## 单位和校准
- Blender 照度 W/m² × 683 = lux。测光表常数 C 默认 250（平面受光片），球形受光罩可改成 330 左右。
- 灯的输出 = 器材库里"1 米、正对、满功率"的数值 × 附件损失 × 功率档 × 色片损失。每盏灯生成时会用一次小渲染校准，所以面光源的尺寸和 spread 不会让读数跑偏。
- **带 \* 的器材都是通用估计值**。最准的方法：用你的测光表在 1 米处测一次，把读数填进灯的「实测 1 米」（常亮灯填 lux，闪光灯填 ISO 100 下的 f 值）。
- 天空亮度来自简单的照度模型（阴天约 300 + 21000·sin(太阳高度) lux，蓝调按太阳高度插值）。到现场实测一次后，用「按实测校准天空」修正。

## 自己的器材
「编辑我的器材库」会在 Blender 配置目录创建 `user_gear.json`，字段和内置的 `data/gear_db.json` 相同；同名 id 会覆盖内置条目。改完点旁边的刷新按钮。

## 移轴符号（摄影师从相机后面看）
| 参数 | 正值 |
|---|---|
| 前组 / 后组 升降 | 向上 |
| 前组 / 后组 平移 | 向右 |
| 前组俯仰 | 镜头顶部向前倾 |
| 前组摇摆 | 镜头转向右 |
| 后组俯仰 | 后框顶部向后倾 |
| 后组摇摆 | 后框右侧向后 |

## 已知限制
- 渲染预览和最终渲染才是真实效果；实体模式的相机框只是近似（不含俯仰摇摆）。
- 胶片曲线是近似拟合，三个通道用同一条曲线，没有颗粒和晕光。
- 镜头像场（image circle）是估计值，可以在相机面板里改。

## v0.4 新增

**光学**
- 景深：画面中心的近/远景深、超焦距；视图里画出焦平面（黄）和近/远景深面（蓝/粉），移轴后能看到楔形景深。弥散圆按画幅自动设（4×5 = 0.1 mm），可改。
- 三点对焦：选 3 个物体（人物按脸算）→ 自动算前组俯仰、摇摆和皮腔。
- 可拆（可变焦距）镜头：勾"只用后组"→ 换成后组单独的焦距，并提醒看第二套光圈刻度。
- 不选机身，只选画幅；最长皮腔和移轴极限按画幅给通用值，都能改，超出会提醒。
- 衍射提醒：衍射斑大于弥散圆时报警。

**测光**
- 放到第 N 区：选中物体 → 点测 → 自动改快门或光圈，让它落在你选的区（Ⅱ–Ⅸ）。
- 脸部光比：在脸两侧各测一次入射光，给出差几档和建议（人像一般约 1:2）。

**控光**（新面板）
- 柔光布（全档/半档/180 蝴蝶架/五合一）、黑旗、floppy 负补光、黑白 V 板。选中灯再添加 → 自动放在灯和人之间。
- 经典布光位置：蝴蝶光、环形光、伦勃朗光、侧光、轮廓光、蚌壳下补，按人物脸的朝向放灯。
- 绕主体拖动：鼠标左右 = 水平绕、上下 = 高度、滚轮 = 距离。

**场地与天气**
- 指北箭头（场景原点，跟随天空的北方偏转）。
- 用 Blosm/BlenderGIS 导入地图后的经纬度设置太阳位置。
- 天气预报（新面板）：Open-Meteo 16 天 + 美国 NWS 7 天云量，每天 7–18 点概况、按小时天气、风/雨/雪/低温提醒；一键把当前时刻的预报天气用到天空。需要在 Blender 偏好设置里允许联网。

**拍摄单与界面**
- 每个镜头：曝光前检查清单（按这个布置生成）、片夹记录表、计划张数和包围、本镜器材。
- 导出全部镜头：时间表（按时间排序，间隔太短或过了蓝调会提醒）和器材总清单。
- 实时伪色曝光图：视图和渲染里每个像素按相对中灰的档数上色。
- 相机/俯视/渲染/实体 一键切换。

## v0.5 新增

**真实场地**（新面板"真实场地"）
- 一键从 OpenStreetMap 下载建筑、树、道路/步道、草坪，加上 90 m 精度的地形高度（Copernicus DEM），按真实经纬度建在场景里：原点 = 选定地点，+Y = 正北，太阳位置自动对上。
- 搜索地址、粘贴坐标或地图链接。
- OSM 没写高度的建筑用估计高度，偏红色标出；选中后"设建筑高度"（米或层数）改成实测值。
- 冬季模式：落叶树的树冠半透光（1 月树叶都落了，挡光和藏灯都不如夏天）。
- "3D 游标的经纬度"：复制到地图上核对位置。
- 下载的数据存在 .blend 里，换冬/夏不用重新下载。数据 © OpenStreetMap 贡献者 (ODbL)。

**毛玻璃视图**（新面板"毛玻璃视图"）
- 上下左右颠倒；看片时光圈全开（对焦）或收到拍摄光圈（看真实景深）。
- 真实亮度：毛玻璃亮度随有效光圈的平方下降，眼睛只能适应到一定程度，蓝调时几乎全黑。
- 有/无菲涅尔透镜的四角失光，网格线（间距可调），切角。
- 放大镜：对准选中的人脸放大 4 倍检查对焦。
- 面板显示中灰在毛玻璃上的亮度和能不能看清的提示。

**修正**
- 修正升降/横移在渲染里被算了两次的问题（之前前组升 8 mm 实际渲染成约 16 mm）。打开旧文件时自动修正。

## v0.6 界面

- 侧边栏按拍摄流程排好：总览 → ① 场地与人物 → ② 时间与天气 → ③ 相机 → ④ 灯光 → ⑤ 曝光与测光 → ⑥ 镜头与拍摄单。次要功能收进各步骤的子面板，默认折叠。
- 总览面板：一个开关切换 实体 / 渲染 / 胶片 / 伪色 / 毛玻璃；当前镜头的曝光和时间；"一键检查"（测光 + 入镜检查 + 曝光分区）；所有提醒集中显示；准备进度 6 步。
- 3D 视图顶栏显示 光圈 · 快门 · 胶片 · 时间天气，和提醒数量。
- 饼菜单 Alt+Shift+Q：相机视角、俯视、毛玻璃、胶片、伪色、实体、一键检查、保存镜头。
- 相机面板全部中文；常用参数（机身、画幅、镜头、光圈、对焦）一直显示，移轴用前组/后组对照表，其余折叠；加了"移轴归零"。

## v0.7 拍摄方案与项目流程

**一个 .blend = 一个项目，一个场景 = 一个拍摄地点。**

**拍摄方案**（⑥ 镜头与拍摄单 → 拍摄方案）
- "导出本地点拍摄方案"：这个地点保存的每个镜头生成一节，包括：
  1 概况（时间窗口、光线每 10 分钟变化几档、天气假设、人物、想要的效果）
  2 机位图（俯视 + 侧视高度图）
  3 相机（机身镜头、相机位置、皮腔、景深、按顺序的移轴步骤）
  4 布光（每盏灯/反光板/柔光布的位置、高度、功率、色温）
  5 曝光（计划曝光、测光读数、晴天/阴天备选曝光）
  6 预览（胶片效果、伪色曝光图、毛玻璃）
  7 现场流程（摆灯步骤 + 曝光前检查，可打勾）
  8 风险与预案
  另附片夹记录表和本镜器材。
- "导出全部地点"：项目总方案（需求、时间表、器材总清单 + 每个地点）。
- "新建拍摄地点"：新建场景，自动带上相机、镜头、胶片和日期。
- 手机上打开也能看（单栏排版），打印时每个镜头一页。

**项目与流程**（新面板，六个阶段，自动判断完成情况，也可手动标记）
1 需求：项目名、给谁拍、用途、风格、交付张数、日期、胶片预算、人物（身高）、参考图
2 勘景：每个地点的怎么去、许可/限制、电源、最佳时间、笔记、照片（在 ① 场地里）
3 设计：每个地点在 Blender 里细调并保存镜头
4 方案：导出拍摄方案
5 拍摄：现场"记录一张"，计划值自动填好，填实际光圈快门、片夹号、实测读数
6 复盘：评每张冲出来偏几档；"把复盘结果写进资料库"

**资料库**（所有项目共用，存在你的用户文件夹）
- 地点库：坐标、勘景笔记、下载好的场地模型，下个项目直接调用
- 布光配方：把一套布光（相对相机和人物）存下来，套到任何场景的人身上；自带 4 个：阴天 45° 柔光箱补光、蓝调暖色聚光、反光板补光、柔光布 + 负补光
- 人物库：名字和身高
- 个人校准：复盘算出每种胶片在你手里偏几档、天空模型和实测差多少，之后所有曝光计算自动带上

**修正**
- 每个地点的器材、人物、场地放在各自场景的集合里，不会串到别的地点。
- 胶片/伪色/毛玻璃预览在多个场景之间切换时显示正确的场景。

## 1.0

- **新建项目向导**（总览第一个按钮）：一次填好项目名、日期、第一个地点、机身、镜头、胶片、被摄者，自动建好相机、人物、测光点、天空。
- **环境检查**：Blender 版本、渲染设备（OptiX/CPU）、着色器、联网、资料库文件夹、文件是否已保存。
- **我的器材与镜头**（项目与流程 → 我的器材与镜头）：在 Blender 里直接添加自己的灯（闪光/常亮）和附件；灯的 1 米实测值存进器材库，以后所有场景都用实测值；存/用我的镜头。
- **场地离线导入**：下载不了时，复制 Overpass 查询到 overpass-turbo.eu，导出 JSON 后"从文件导入"。
- **使用说明**：总览 → 使用说明（docs/manual.html）。
- 全部测试重跑：光学投影（含升降/横移/俯仰，与渲染误差 1 像素内）、景深公式、三点对焦、测光与区域、布光与控光、场地与毛玻璃、拍摄方案、项目流程与复盘、面板绘制。

## 我的配置

插件只带通用的默认值。你自己的东西都存在用户文件夹里，不在插件里：

- 新项目默认值：机身、镜头、胶片、人物身高、常用时间、常用地点、场地半径、显示和画质。
- 资料库：地点、布光配方、人物、我的镜头、复盘得到的校准。
- 我的器材：自己的灯、附件、反光板、灯架和实测输出。

在「项目与流程 → 我的配置与资料库」里：

- **把当前设置存为默认**：以后新建项目自动填上。
- **导出我的配置 / 导入配置**：存成一个 .json 文件，可以备份，或者拿到另一台电脑。导入时可以选合并或替换。

## 真实场地和自己的人物模型 / Real locations and your own people

- **扫描的真实场地**：手机或无人机扫出的高斯泼溅（.ply / .spz，Blender 5.3 原生支持）当背景，自动找地面放平，可调比例、朝向、亮度；一帧一个文件的 4D 扫描可以挑帧。只当背景，不参与测光；可以加一块会反光的地面。见说明书 7.7。
  A scanned location (Gaussian splat, native in Blender 5.3) as the backdrop, levelled on its floor; 4D sequences pick a frame. Backdrop only, never metered; a reflecting floor can be added. Manual 7.7.
- **自己的人物模型 + 自动绑骨**：扫描或 AI 生成的人物按身高放到人物上，脸上放测光点；用你电脑上装的 [SkinTokens](https://github.com/VAST-AI-Research/SkinTokens) 或 [UniRig](https://github.com/VAST-AI-Research/UniRig)（都是 MIT 许可，VAST-AI-Research；LFSim 不带它们）自动绑骨，测光点跟着头的骨头。见说明书 7.8。
  Your own person model, scaled and placed, with a face meter point; auto-rigged by SkinTokens or UniRig installed on your computer (MIT, VAST-AI-Research; not bundled), the face point following the head bone. Manual 7.8.

## AI 控制 (MCP) / AI control

在 LFSim 侧边栏「AI 控制」里勾上「允许 AI 控制」，点「复制 MCP 配置」贴到支持 MCP 的 AI 应用里，AI 就能在你的 Blender 里搭场景、测光、出图并看图。见说明书 7.6。
Tick "Allow AI control" in the LFSim sidebar, click "Copy MCP config" and paste it into any MCP-capable AI app; the AI can then build the scene, meter, render and see the renders. See manual 7.6.

- `mcp/lfsim_mcp.py`：独立的 MCP 服务，只用 Python 标准库。Standalone MCP server, standard library only.
- `agent/bridge.py`：Blender 里的接收端，只听本机，要口令，默认关。The receiver in Blender: local only, token, off by default.
- `agent/api/`：所有命令，按人物、相机和曝光、灯、出图分文件，也可以在 Blender 的 Python 里直接用。Every command, one file per area; also usable from Blender's Python.

## 代码结构 / Code layout

分四层，每层只用它上面几层的东西，没有循环引用。
Four layers; each one imports only from the layers listed above it, with no import cycles.

| 文件夹 Folder | 内容 Contents | 用 Blender？ |
|---|---|---|
| `core/` | 计算：单位、镜头光学、太阳和天空模型、曝光算术、拍摄计划规则、OSM/地形和天气数据 · calculation: units, optics, sun and sky model, exposure arithmetic, planning rules, OSM/terrain and weather data | 不用 · no |
| `scene/` | Blender 里的东西：相机、曝光、灯、测光、天空、场地、人物、胶片和毛玻璃预览、镜头、项目、资料库 · Blender data: camera, exposure, lights, meter, sky, site, people, film and ground-glass previews, shots, project, library | 用 · yes |
| `export/` | 拍摄方案、拍摄单、对比渲染、时间扫描；共用的页面在 `doc.py`、预览在 `previews.py`、各段内容在 `sections.py` · plan, shot sheets, contact sheets, time sweep; shared page shell in `doc.py`, previews in `previews.py`, blocks in `sections.py` | 用 · yes |
| `ui/` | 侧边栏，每个编号面板一个文件（`site_panel` = ①…`shots_panel` = ⑥），总览、新建项目、新手帮助 · sidebar, one module per numbered panel, overview, new project, newcomer help | 用 · yes |

三个大模块是包，每个文件只做一件事，包的 `__init__.py` 只列出别处用得到的名字：
The three large modules are packages with one job per file; each package's `__init__.py` lists only the names used elsewhere:

- 新模块 New modules: `scene/ownmodel.py` 自己的人物模型 · `scene/autorig.py` 自动绑骨 · `scene/splatsite.py` 泼溅场地 · `agent/api/cmd_models.py` 对应的 AI 命令
- `scene/meter/`：`bake` 渲染测光片 · `points` 测光点 · `fresh` 读数是否过期 · `readings` 读数 · `colour` 色温建议 · `frame` 整幅分析和点测 · `ops` 按钮
- `scene/gear/`：`catalog` 器材库 · `output` 灯的输出和颜色 · `lightprops` 灯的设置 · `rig` 附件和灯架模型 · `placement` 摆放和寻找 · `info` 文字说明和入镜检查 · `gearops` 按钮
- `agent/api/`：`cmd_base` 公用 · `cmd_state` 状态和检查 · `cmd_site` 项目和地点 · `cmd_people` 人物和移动 · `cmd_camera` 相机、曝光、测光 · `cmd_lights` 灯和造雾机 · `cmd_outputs` 出图和导出 · `commands` 命令表

根目录 / Root: `i18n.py`（中文界面和英文翻译 · Chinese UI, English translation）、`paths.py`（插件文件在哪 · where the add-on's files are）。

下层要通知上层时（比如相机改了要重算曝光）走 `scene/refresh.py`，不直接 import 上层。
When a lower module must tell a higher one that something changed (the camera changed, so exposure must be recomputed), it calls `scene/refresh.py` instead of importing upward.

`core/` 不装 Blender 也能用：`python3 -c "import lfsim.core.sun"` 之类，方便单独测试计算。
`core/` runs without Blender, so the calculations can be tested on their own.

`tools/` 是开发用的脚本，不打进插件包。`tools/` holds developer scripts and is not packaged.

