# SPDX-License-Identifier: GPL-3.0-or-later
"""Help for people new to Blender: click to place, beginner setup, a welcome
box on first use, and a "?" on every panel."""

import bpy
from bpy.props import BoolProperty, StringProperty

from .. import i18n
from ..scene import perf



# ---------------------------------------------------------------------------
# Click to place: the object follows the mouse over surfaces, click to drop
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Beginner setup
# ---------------------------------------------------------------------------

class LFSIM_OT_beginner_setup(bpy.types.Operator):
    """Blender settings that make it easier without a numpad or a three-button mouse, and use the graphics card"""
    bl_idname = "lfsim.beginner_setup"
    bl_label = "新手设置"

    numpad: BoolProperty(name="模拟数字键盘 (笔记本没有小键盘)", default=True)
    mouse: BoolProperty(name="模拟三键鼠标 (Alt + 左键 = 中键)", default=True)
    zoom: BoolProperty(name="缩放朝鼠标指的地方", default=True)
    gpu: BoolProperty(name="用 NVIDIA 显卡渲染 (OptiX)", default=True)
    online: BoolProperty(name="允许联网 (下载场地、地形、天气预报要用)", default=False)

    def invoke(self, context, event):
        self.online = bool(getattr(bpy.app, "online_access", False))
        return context.window_manager.invoke_props_dialog(self, width=420)

    def draw(self, context):
        col = self.layout.column()
        for k in ("numpad", "mouse", "zoom", "gpu", "online"):
            col.prop(self, k)
        col.label(text="这些是 Blender 自己的设置，以后可以在 编辑 → 偏好设置 里改回来")

    def execute(self, context):
        p = context.preferences
        done = []
        if self.numpad:
            p.inputs.use_emulate_numpad = True
            done.append("数字键盘")
        if self.mouse:
            p.inputs.use_mouse_emulate_3_button = True
            done.append("三键鼠标")
        if self.zoom:
            p.inputs.use_zoom_to_mouse = True
            done.append("缩放到鼠标")
        if self.gpu:
            done.append(perf.setup_gpu(context.scene))
        if self.online and not getattr(bpy.app, "online_access", False):
            try:
                p.system.use_online_access = True
                done.append("联网")
            except Exception:
                done.append("联网要在 偏好设置 → 系统 → 网络 里手动打开")
        try:
            bpy.ops.wm.save_userpref()
        except Exception:
            pass
        try:
            bpy.ops.lfsim.env_check()      # refresh the notes in the overview
        except Exception:
            pass
        i18n.report(self, {'INFO'}, "已设置：%s" % "、".join(i18n.tr(x) for x in done))
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Welcome box (first time) and panel help
# ---------------------------------------------------------------------------

class LFSIM_OT_welcome(bpy.types.Operator):
    """What to do first"""
    bl_idname = "lfsim.welcome"
    bl_label = "欢迎使用 LFSim"

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=380)

    def draw(self, context):
        lay = self.layout
        lay.label(text="欢迎使用 LFSim", icon='OUTLINER_OB_CAMERA')
        col = lay.column(align=True)
        col.label(text="第一次用：先做新手设置，再打开示例看看。")
        col.label(text="以后在右边侧栏 (鼠标在 3D 视图上按 N) 的 LFSim 标签里。")
        col = lay.column(align=True)
        col.scale_y = 1.3
        col.operator("lfsim.beginner_setup", icon='PREFERENCES')
        col.operator("lfsim.open_demo", icon='FILE_BLEND')
        col.operator("lfsim.new_project", icon='ADD')
        col.operator("lfsim.open_manual", text="看说明书", icon='HELP')

    def execute(self, context):
        return {'FINISHED'}


def _welcome_once():
    from ..scene import config
    d = config.load_defaults()
    if d.get("welcomed"):
        return None
    d["welcomed"] = True
    try:
        config.save_defaults(d)
        win = bpy.context.window_manager.windows[0]
        with bpy.context.temp_override(window=win):
            bpy.ops.lfsim.welcome('INVOKE_DEFAULT')
    except Exception as ex:
        print("LFSim welcome:", ex)
    return None


HELP = {
    "LFSIM_PT_overview": ("先点「新建」或「示例」。画面卡了、看不见了，点「恢复正常」。",
                          "摆东西用「摆位置」，看灯光用「看光」，要看准确的效果点「出一张预览」。"),
    "LFSIM_PT_site": ("在搜索框里填地址、地名或坐标，点「找」，再点「导入真实场地」。",
                      "点「添加人物」后，鼠标移到地面上点一下放下。选中人按 G 可以拖动。"),
    "LFSIM_PT_sky": ("填日期和时间；时间可以写小数，15.5 就是 15:30。",
                     "四个按钮直接跳到正午、金色时段、日落、蓝调。天气选一个最接近的。"),
    "LFSIM_PT_side_camera": ("选画幅和镜头 (数值都能改)，先选中人，再点「水平对准」「对焦选中」。",
                        "按小键盘 0 进相机取景。移轴在下面展开。"),
    "LFSIM_PT_gear": ("先选中人再加灯，灯会对着她的脸。选中灯可以改功率、附件和色片。",
                      "按 G 拖动灯时离地高度不变，G 再按 Z 升降。"),
    "LFSIM_PT_exposure": ("选胶片、光圈、快门。选中人点「放测光点」，再点「测光」。",
                          "读数旁边写「过期」就再测一次。"),
    "LFSIM_PT_shots": ("设置好一个画面就「存为新镜头」，可以存很多个，随时切换回来。",
                       "最后导出这个地点的拍摄方案，打印或存成 PDF 带去现场。"),
}


class LFSIM_OT_help(bpy.types.Operator):
    """What this panel is for"""
    bl_idname = "lfsim.help"
    bl_label = "这一步怎么做"

    panel: StringProperty()

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=420)

    def draw(self, context):
        col = self.layout.column(align=True)
        for line in HELP.get(self.panel, ()):
            col.label(text=line)
        self.layout.operator("lfsim.open_manual", text="看说明书", icon='HELP')

    def execute(self, context):
        return {'FINISHED'}


def _help_header(panel_id):
    def draw_header(self, context):
        self.layout.operator("lfsim.help", text="", icon='QUESTION', emboss=False).panel = panel_id
    return draw_header


classes = (
    LFSIM_OT_beginner_setup,
    LFSIM_OT_welcome,
    LFSIM_OT_help,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    if not bpy.app.background:
        bpy.app.timers.register(_welcome_once, first_interval=1.5)


def add_help_header(cls):
    """Give a numbered panel a ? button in its header (before it is registered)."""
    if cls.__name__ in HELP and "draw_header" not in cls.__dict__:
        cls.draw_header = _help_header(cls.__name__)

def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
