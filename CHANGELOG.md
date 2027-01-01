# 更新记录 / Changelog

## 1.6.0

天空跟着天气预报走，地面跟着真实地形走。Sky from the forecast, ground from the real terrain.

- **按预报的天空**：获取预报后，天气变成「按预报」。直射太阳和天空散射直接用预报那个小时的直射、散射辐照度，用 Perez 光效模型换算成照度，天空的样子按晴朗度在晴和阴之间过渡；半阴半晴就算半阴半晴。超出预报范围时先按阴天算并提醒。
  "By forecast" weather: sun and sky light from the forecast's direct and diffuse irradiance (Perez luminous efficacy), sky shape by clearness between clear and overcast; falls back to overcast with a warning outside the forecast.
- **空气通透度**：晴天和薄云可以选很通透、一般、有霾、很浊（Ineichen 晴空模型 + Linke 浑浊度）。空气越浊，直射越弱、天空越亮、影子越淡。晴天的照度也改用这个模型，数值比以前更贴近实测。
  Air clarity for clear and thin-cloud skies (Ineichen clear sky with Linke turbidity); clear-sky levels now use this model.
- **地面的真实形状**：草坪、广场、停车场、水面直接画在地形上，跟着坡走（以前是平铺的一片，草坡会被盖平或穿进地里）。步道和路在路口之间也贴着地面起伏；桥是直的桥面；隧道不画；台阶按级画出；挡土墙和围墙是真的墙。
  Lawns, squares, car parks and water are painted onto the terrain and follow slopes (previously a flat sheet that hid or cut through slopes). Paths follow the ground between junctions; bridges are straight decks; tunnels are left out; steps and retaining walls are built.
- **预报可信度**：同时取 ECMWF、GFS、ICON 三家模型，每小时、每天标出一致、有分歧、分歧很大；分歧很大时一键检查提醒。再次获取时对比上一次，同一小时变化大就标出来。
  Forecast confidence: ECMWF, GFS and ICON compared hour by hour and day by day, with a check warning on strong disagreement; changes since the previous fetch are shown.
- **空气从预报来**：用 Open-Meteo 的气溶胶光学厚度和露点换算 Linke 浑浊度（Ineichen 2008），自动选「空气」；按预报时霾大会减直射、加天空光。
  Air from the forecast: aerosol optical depth and dew point give the Linke turbidity (Ineichen 2008), setting Air automatically; forecast haze trims direct sun into sky light.
- **1 米地形**：美国 USGS 3DEP 地形改为每 1 米一个点（大范围时稍粗），场地面板写出地形来源和精度，数据粗时提醒。旧的场地缓存会重新下载一次。
  1 m USGS 3DEP terrain (coarser for large radii); the site panel shows the terrain source and warns when it is coarse. Old site caches download again once.
- AI 控制：set_time 新增 air；状态里有空气、天空和太阳照度、预报读数。
  AI: set_time takes air; status reports air, sky and sun illuminance and the forecast reading.

## 1.5.0

扫描的真实场地，和自己的人物模型。Scanned real locations, and your own people.

- **真实场地（高斯泼溅）**：导入手机或无人机扫的 .ply / .spz（Blender 5.3 原生泼溅），自动找地面放平、放到 3D 游标处；可换地面、翻转、调比例、转向、位置和背景亮度。一帧一个文件的 4D 扫描可以挑帧。
  Real locations as Gaussian splats (.ply / .spz, native in Blender 5.3): levelled on their floor at the 3D cursor; floor choice, flip, scale, turn, position and backdrop brightness; 4D sequences pick a frame.
- 泼溅只当背景：所有测光都不算它，一键检查会提醒；可以加一块相机看不见、但会反光的地面（按地面反光率）。
  Splats are backdrop only: never metered, flagged by the check; a camera-invisible reflecting floor can be added.
- **自己的人物模型**：把扫描或 AI 生成的人物（.glb .gltf .fbx .obj .ply .vrm）换到人物上，按身高缩放、站在原地、面朝她的方向，脸上自动放测光点。
  Your own person model, scaled to her height, in her place and facing her way, with a face meter point.
- **自动绑骨**：调用你电脑上装的 SkinTokens 或 UniRig（MIT 开源，不随 LFSim 分发），后台运行，完成后自动换上带骨骼的模型，测光点绑在头的骨头上（没有骨头名字也能找到头）。也可以接自定义命令。模型不离开这台电脑。
  Automatic rigging with SkinTokens or UniRig installed on your computer (MIT, not bundled), in the background; the face point rides on the head bone (found even without bone names). Custom commands too. Nothing leaves the computer.
- AI 控制新增：use_own_model、auto_rig、rig_status、import_splat、set_splat；状态里列出泼溅场地。
  New AI commands for the above; status lists splat locations.

## 1.4.3

代码整理，功能和数值不变。Code reorganisation; no change in behaviour or numbers.

- 测光、器材、AI 命令三个大文件拆成包，每个文件只做一件事；包只对外公开别处用得到的名字，没有循环引用。
  The meter, gear and AI command modules are now packages with one job per file; each exposes only what is used elsewhere, with no import cycles.
- 搜索快门、临时改渲染输出这两件事各只留一份实现；跨文件调用的内部函数改成正式的名字。
  One implementation each for the shutter search and temporary PNG output; helpers used across files have proper public names.
- 删掉没用的函数、变量和导入。Unused functions, variables and imports removed.

## 1.4.2

第二轮代码复查后的修正。Fixes from a second code review.

- 修正：渲染输出设成视频或多层 EXR 时，测光、环境烘焙、布光图和方案预览图都会报错，而且报错后渲染设置没有还原。现在任何输出设置都能用，用完原样还原。
  Fix: with a video or multilayer EXR output, metering, environment bakes, setup pictures and plan previews failed and left render settings changed. Any output works now and is restored.
- 修正：1.4.0 存的测光缓存在 1.4.1 里仍被当作有效，闪光读数改快门后的问题会再现；现在旧缓存自动重测。
  Fix: meter caches saved by 1.4.0 were reused, bringing back the flash-after-shutter problem; they are baked again.
- 附件选择按名字保存更稳：只在文件存盘后没改过时才纠正（自动保存、崩溃恢复的文件不会被改回旧选择）；旧文件先看灯上实际的附件模型来判断，不再只靠猜。
  Modifier choices by name: only corrected when unchanged since the save (autosave and recovery files keep the newer choice); old files are judged from each light's modifier model first.
- 换附件时灯的类型变化后重新读取设置，避免极少数情况下的崩溃。Light settings are re-read after a modifier change switches the light type.
- AI 控制：关掉后正在等待的请求立刻返回，排队的旧命令重新打开后也不会执行；打开文件时开关显示真实的监听状态；「测光并设快门」在光太强或太暗、快门调不回来时明确提示；状态里的建议光圈改为刻度值；普通 Blender 相机报实际光圈。
  AI control: waiting requests return as soon as it is switched off and old queued commands never run; the box shows the real state after loading; clear notes when no shutter can fix the exposure; suggested aperture is a marked value; plain cameras report their real aperture.
- 布光图批量出图时离地高度按各自地点计算。Setup-picture heights use each location's own ground.
- 色温建议：最接近的滤镜已装上但仍有偏差时如实说明；灯不加色片就和自然光对得上时提示可以拿掉色片。
  Colour advice says when the fitted filter is the closest but still off, and when a light's gel can come off.

## 1.4.1

全面代码复查后的修正。Fixes from a full code review.

**测光 / Metering**
- 修正：测完闪光后改快门或打开互易律，闪光读数会跟着快门变（应该不变），建议光圈因此出错；长曝光时闪光还被互易律多算了一次。
  Fix: after metering a flash, changing the shutter (or reciprocity) scaled the flash reading with it, and long exposures counted reciprocity on the flash twice.
- 修正：按建议装好滤镜、色片后，再测还会建议叠加一片；现在显示「正合适」，按钮是换片不是叠片。
  Fix: a fitted filter or gel was suggested again on top; now it reads "right", and the buttons swap instead of stacking.
- 点选测光位置时可以隔着造雾机的范围框点到人和地面。Placing a meter point clicks through the hazer box.

**存盘 / Files**
- 修正：1.4.0 在附件列表中间加了深抛 Ø60，旧文件里 Ø90 及后面的附件（包括「我的附件」）会错位成前一项。现在旧文件自动纠正，以后存盘同时记下名字，器材列表怎么变都不会再错位。
  Fix: the Ø60 parabolic inserted in 1.4.0 shifted saved modifiers (Ø90 and later, including your own) by one. Old files are corrected on load, and choices are now also saved by name.
- 复盘里按镜头上刻的 1/60、f/11 填的记录，不再被算成 0.1 档的偏差。Sheet reviews entered as marked 1/60 or f/11 no longer count a 0.1 stop difference.

**布光图 / Setup picture**
- 输出格式设成 JPEG、EXR 时也一定出 PNG。Always a PNG, whatever the output format.
- 遮挡的楼和树也能被剖开。Imported buildings and trees can be cut away too.
- 批量出图时按各自的地点计算遮挡和落地。In batches each location uses its own geometry.

**AI 控制 / AI control**
- 「测光并设快门」算上闪光和互易律；闪光本身已经过曝时告诉 AI 要收光圈或降功率，不乱改快门。"Meter and set shutter" includes flash and reciprocity, and says so when the flash alone is over.
- 移动坐着的人保持离地高度。Moving a seated person keeps her height.
- 按名字找东西只在当前地点里找，复制出来的地点不会改到另一个。Names are looked up in the current location only.
- 状态里光圈、快门给刻度值（另给实际值），和设置时用的一致。Status gives marked aperture and shutter (effective values beside them).
- 关掉「允许 AI 控制」后，排队中的命令和旧连接一起作废；打开文件不会留下勾着但没在监听的开关。Switching AI control off drops queued commands and old connections; a loaded file no longer shows it ticked while nothing listens.

**性能 / Performance**
- 一键检查的「测光可信度」扫描有缓存，大场景里界面不再卡。The trust checks are cached, so large sites stay responsive.

## 1.4.0

**布光图 / Lighting setup picture**
- 总览 → 出一张布光图（AI：`render_setup`）：另用观察相机从外面看整个现场，灯、附件、灯架、反光板和三脚架上的大画幅相机都看得到；自动选被挡最少的方向，挡住的柱子、墙只对观察相机隐身（保留阴影和反射）；灯架脚、三脚架脚悬空或插进墙里会提醒；输出无字 PNG 和一份记录位置、高度、距离的 JSON；可按场景、镜头批量；出完场景完全复原。
  Overview → Lighting setup picture (AI: `render_setup`): the set from an observer camera with lights, modifiers, stands, reflectors and the view camera on a tripod; least-hidden direction; blocking columns and walls hidden from the observer only; feet over edges or into walls reported; PNG plus JSON; batch by scene and shot; the scene is restored exactly.

**多地点 / Locations**
- 修正：所有地点共用一个 World，改一个地点的天气会改到别的地点。现在每个地点有自己的天空和太阳，复制场景、存盘重开都一样。
  Fix: all locations shared one World, so one location's weather changed the others. Each location now has its own sky and sun, also after copying and reopening.
- 修正：改灯的色片、附件、朝向或反光板后，测光读数没有标成过期。
  Fix: changing a light's gel, modifier or aim, or a reflector, didn't mark readings as out of date.
- 每次测光前先把脸前的测光点放回脸上。Face meters are put back at the face before every measurement.

**器材 / Gear**
- 新增深口抛物线罩 Ø60（估计值，不影响 Ø90）。New deep parabolic Ø60 (estimates; Ø90 unchanged).
- 「存为我的附件」：从当前附件出发，填口径、深度、内外柔光布、蜂巢、光束角、光损失、是否实测、测光距离、来源；另存一项，不改内置预设。灯信息里显示附件参数并标「估计 / 实测」。
  "Save as my modifier": diameter, depth, diffusers, grid, beam, loss, measured or not, distance, source; saved as your own entry. The light info shows the modifier and marks estimates.
- 闪光灯显示额定 Ws、档位和当前 Ws。Flashes show rated Ws, the setting and the Ws now.

**人物和地面 / People and ground**
- 「脸部目标」：空物体，或骨架的头、眼睛骨头；测光点、灯的朝向、对焦都跟着它。Face target: an Empty or a head/eye bone; meters, aim and focus follow it.
- 「地面集合」：只有集合里的东西算地面，屋顶、道具、家具不再让人和灯架落错。Ground collection: only its objects count as ground.

**检查 / Checks**
- 一键检查新增「测光可信度」：普通相机、普通 Blender 灯、自发光材质、非 LFSim 天空、共用相机数据的相机。Metering trust: ordinary cameras or lights, glowing materials, a non-LFSim sky, cameras sharing data.
- 薄雾在界面上注明「只改变成片，不影响测光」。Outdoor haze is labelled as visual only.

## 1.3.2

- 修正：测完光仍提示「还没测光」。1.3.0 写入色温读数时覆盖了状态键，读数永远显示为过期。
  Fix: right after metering it still said "not metered" (1.3.0 overwrote the reading's state key when storing colour).
- 改进：室外薄雾不再改变天空（天空模型本身已含大气），雾的浓淡图先去掉孤立噪点（深度通道不抗锯齿，树叶、细枝对着天空时会一个像素有雾一个像素没雾）；每个地点都会打开深度通道。
  Haze: the sky keeps its own atmosphere, the haze map is despeckled (the depth pass isn't anti-aliased, so foliage against the sky could speckle), and every location gets the depth pass.

## 1.3.1

- 修正：多个地点（场景）出图串场。胶片、伪色、毛玻璃、雾的合成节点以前全项目共用一份，复制场景后渲染层会指回原场景，批量出图时胶片和曝光也可能用错。现在每个地点各用自己的一份；复制或改名的场景会自动拿到自己的。
  Fix: renders of several locations could mix up. The compositor groups were shared; now each location has its own, and copied or renamed scenes get theirs.
- 修正：导入或复制场景后，着色器被改名成 lfsim_view_camera.osl.001 时，大画幅相机认不出来。
  Fix: the view camera wasn't recognised after an import renamed its shader text (.001).
- 修正：复制场景后名字变成「模特 A.001」，脸前测光点、存的镜头、点灯架选灯会找不到或找到别的场景里的东西；现在都在当前场景里按名字找。
  Fix: after a scene copy (names with .001) the face meter point, saved shots and stand selection looked for objects by the old names.
- 新增：人物的「保持离地高度」（坐、跪、站在东西上），移动时不再被放回地面。AI 移动人物时给了高度会自动打开。
  New: "Keep height above ground" for sitting, kneeling or raised people; set automatically when the AI places a person at a height.

## 1.3.0

**光的颜色 / Colour of light**
- 测光同时测色温：每个测光点显示色温、比胶片暖或冷多少 mired、偏绿还是偏品；建议镜头滤镜（新增 81EF、82、82A–C、80B、80C、85、85C），天光加灯时建议给哪盏灯加哪张 CTO/CTB，都能一键加上。方案和 AI 状态里也有。
  The meter reads colour too: kelvin, mired off the film's balance, green/magenta; suggests a lens filter (81EF, 82, 82A–C, 80B, 80C, 85, 85C added) and the CTO/CTB that matches a light to daylight, each one click. Also in the plan and the AI status.
- 灯的「发光类型」：LED、钨丝灯（调暗变暖，约每档 8%）、镝灯、RGB 灯。双色温灯有「暖端亮度」。
  Emitter type per light: LED, tungsten (warmer when dimmed, ~8% per stop), HMI, RGB. Bi-colour lights have a warm-end output.
- RGB 常亮灯（口袋灯、平板、灯管、COB）：白光（色温 + 偏绿/偏品）或彩色；越饱和越暗。
  RGB continuous lights (pocket, panel, tube, COB): white (CCT + green/magenta) or colour; saturated colours are dimmer.

**造雾机 / Hazer**
- ④ → 更多工具 → 加造雾机：一盒均匀的雾，光束显出来；按能见距离设浓度；测光算进雾吃掉的光。
  ④ → More tools → Add hazer: a box of even haze so beams show; density by visibility; metering includes it.

## 1.2.5

- 修正：倒易律补偿只算在环境光上。闪光只亮约 1/1000 秒，没有倒易律失效；以前长曝光时闪光部分在渲染和测光建议里都被多扣了。
  Fix: reciprocity failure applies to the ambient light only; a flash (~1/1000 s) has none. Long exposures used to darken the flash part in renders and meter suggestions.

## 1.2.4

- 光圈按 1/3 档：⑤ 里光圈两边有 ◀ ▶，每次 1/3 档，不超过镜头最大光圈；测光建议、点测也落到 1/3 档刻度上。
  Aperture in third stops: ◀ ▶ beside it in ⑤, never wider than the lens; meter suggestions land on the third-stop scale.
- 修正：光圈按真实数值计算（f/11 实际是 11.3，f/22 是 22.6），显示仍是镜头上刻的数字。
  Fix: marked f-numbers count as their true values (f/11 is 11.3); display still shows the marked number.
- 「出一张预览」前，如果还没测光或曝光差 1 档以上会提醒（过曝的胶片预览看起来发白、像起雾）。
  "Render a preview" warns when the exposure is unmetered or off by a stop or more (overexposed film previews look washed out, like fog).

## 1.2.3

- 快门菜单改成 1/3 档（1/1000 到 60 秒），和测光表一样。Shutter menu in third stops (1/1000 to 60 s), as on light meters.
- 修正：快门按真实时间计算（标 1/60 实际是 1/64，标 15 秒实际是 16 秒），以前有的档位差约 0.1 档；显示仍是快门上刻的数字。
  Fix: marked speeds count as their true times (1/60 is 1/64 s, 15 s is 16 s); some speeds were off by about 0.1 stop. Display still shows the marked speed.
- 修正：0.4、0.5、0.6、0.8 秒以前显示成「1/2」。Fix: 0.4–0.8 s showed as "1/2".

## 1.2.2

- 修正：「出一张预览」渲染完 Blender 崩溃（渲染结束时在渲染线程里改了场景）。现在回到主线程再还原设置。
  Fix: Blender crashed after "Render a preview" (scene data was changed on the render thread); settings are now restored on the main thread.

## 1.2.1

- AI 控制在 Windows 上遇到中文名字不再断开；加了 `--check` 测试能不能连上。
  AI control no longer drops on Windows with Chinese names; `--check` tests the connection.
- 说明书 7.6 写清楚了怎么连接（配置文件位置、彻底退出再开）。Manual 7.6 explains how to connect.

## 1.2.0

**AI 控制 / AI control (MCP)**
- 新的「AI 控制」小节：勾上后，支持 MCP 的 AI 应用可以在你的 Blender 里新建项目、找地点、下载场地、放人、摆相机和灯、测光、出图并看图、存镜头、导出方案。
  New "AI control" section: once ticked, an MCP-capable AI app can create projects, find places, download sites, place people, the camera and lights, meter, render and see the renders, save shots and export plans in your Blender.
- 位置可以用坐标，也可以相对某人或相机说（距离、角度、离地高度）。Positions by coordinates or relative to a person or the camera.
- 默认关；只听本机，要每次重新生成的口令。Off by default; local connections only, with a token that changes each time.

## 1.1.1

**通用、可改的器材 / Generic, editable gear**
- 不选机身，只选画幅；最长皮腔和移轴极限按画幅给通用值，都能改。
  No camera bodies: choose a format; its generic bellows and movement limits are editable.
- 46 个通用镜头预设；焦距、最大光圈、像场都能改，改过的写作自定义。
  46 generic lens presets; focal length, maximum aperture and image circle are editable.
- 灯分闪光灯和常亮灯，32 个预设、46 种附件；能量/瓦数、闪光指数/照度、色温范围、光束角、发光面都能改；可存为我的灯。
  Lights are flash or continuous, 32 presets and 46 modifiers; every value is editable; save as my light.
- 点灯头、柔光箱或灯架就选中整盏灯；④ 里列出所有灯，可选中、删除。
  Clicking any part of a light selects it; ④ lists every light to select or delete.
- 面板先放常用项，其余收在折叠小节里；总览里有「下一步」提示。
  Panels show the common settings first, the rest folded; the overview shows the next step.
- 胶片预览加了暗部、亮部色调。Film previews get shadow and highlight tones.
- 修正：③ 相机面板折叠「高级」时报错。Fix: ③ Camera errored while "Advanced" was folded.

**代码整理，功能和界面不变 / Code restructured; features and UI unchanged**
- 分成 `core/`（纯计算，不用 Blender）、`scene/`、`export/`、`ui/` 四层，去掉了所有循环引用。
  Split into four layers: `core/` (pure calculation, no Blender), `scene/`, `export/`, `ui/`; no import cycles.
- 每个编号面板一个界面文件。One UI module per numbered sidebar panel.
- 四种导出共用一个页面外壳和一套段落。All four exports share one page shell and one set of building blocks.
- 删掉没用到的函数；同一个常量和小工具只写一次。Unused functions removed; shared constants and helpers defined once.
- 修正：导出的配置文件里记录的插件版本不对（总写 1.0.1）。
  Fix: exported config files recorded the wrong add-on version (always 1.0.1).
- 修正：「焦平面贴地」按相机离脚下地面的高度算，有坡的地形上也对了（原来按离原点的高度）。
  Fix: "Focus plane on the ground" uses the camera's height above the ground under it, so it is right on sloping terrain.
- 修正：复盘得到的天空校准以前没法用上；现在 ② → 高级里有「用复盘得到的校准」。
  Fix: the sky calibration learned from reviews can now be applied: ② → Advanced → "Use the calibration from your reviews".
- 说明书重写：按一次真实拍摄的顺序，从准备、勘景校准、拍摄当天到复盘；补上移轴对焦、校准、对比渲染、资料库、我的器材、室内等。
  Manual rewritten around one real shoot: preparation, scouting and calibration, the day, the review; adds focus with movements, calibration, comparison renders, libraries, my gear and indoors.

## 1.1.0

**不卡了 / No more freezing**
- 视图里不再实时跑 Cycles。画面显示只有「摆位置」（实体）和「看光」（EEVEE）。
  The viewport never runs Cycles: only Place (solid) and Light (EEVEE).
- 新按钮「出一张预览」：照片、胶片、伪色、毛玻璃四种样子，单独窗口渲染，Blender 照常能用，Esc 停止。
  New "Render a preview": photo, film, false colour or ground glass, in its own window; Esc stops it.
- 新建项目时自动用 NVIDIA 显卡（OptiX）。New projects use the NVIDIA card (OptiX) automatically.
- 「恢复正常」按钮：实体显示、关掉线框和透视、取消选中、视角回到人物。
  "Restore view": solid display, no wireframe or x-ray, nothing selected, looking at the person.
- 柔光箱校准每种只算一次，不再隐藏整个场景。Softbox calibration is computed once per kind and no longer hides the scene.
- 远景要人移动约 10 米才重新烘焙。The far environment is re-baked only after the person moves about 10 m.

**算得更对 / More accurate**
- 时区按地点自动查，夏令时按日期自动算。Time zones are looked up per place; daylight saving follows the date.
- 灯和相机显示离地高度。Lights and the camera show their height above the ground.
- 按 G 移动时：人站在地面上，灯、反光板、相机保持离地高度，灯架跟着走。
  Moving with G: people stay on the ground, lights/reflectors/camera keep their height, stands follow.

**界面 / Interface**
- 面板重排：只有 ①–⑥ 一套编号，每个设置只出现一次，不常用的收进「高级」。删掉了步骤清单和项目进度。
  Panels reorganised: one numbering ①–⑥, every setting in one place, rarely used ones under Advanced. The checklist and project progress are gone.
- 光圈只在 ⑤ 曝光里改；③ 相机显示镜头的最大光圈。Aperture is set in ⑤ Exposure; ③ Camera shows the lens's maximum aperture.
- 中文和英文界面：跟着 Blender 的界面语言（换语言后重启 Blender）。
  Chinese and English interface, following Blender's language (restart Blender after changing it).
- 视角按钮：相机、人物、游标、全部。View buttons: camera, person, cursor, all.

**我的配置 / My config**
- 插件只带通用默认值；你的默认值、资料库、器材存在自己电脑上，可以导出、导入。
  The add-on ships neutral defaults; your defaults, libraries and gear live on your computer and can be exported and imported.

**示例 / Demo**
- 「打开示例」：旧金山艺术宫，一个人、一盏灯、一块反光板、两个存好的镜头。
  "Open demo": Palace of Fine Arts, San Francisco, with a person, a light, a reflector and two saved shots.

**发布 / Publishing**
- 导出的方案和拍摄单注明地图数据来自 OpenStreetMap。Exported plans credit OpenStreetMap.
- 插件说明里列出所有会访问的网站。The manifest lists every website the add-on contacts.
- 去掉了内置的具体地点和个人信息。Built-in places and personal details removed.
