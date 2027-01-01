# SPDX-License-Identifier: GPL-3.0-or-later
"""Building blocks shared by the shooting plan and the shot sheets."""
from ..core import expocalc, optics, units
from ..scene import camera, checks, gravity
from ..scene.colls import ROLE
from ..core.planning import light_change_per_10min, time_window
from .doc import E
from mathutils import Vector
import html
import math
from ..scene.colls import face_point as _face_point


def subject(scene):
    for o in scene.objects:
        if o.get(ROLE) == "METER":
            return o.matrix_world.translation.copy(), o.name
    for o in scene.objects:
        if o.get(ROLE) == "PERSON" and not o.name.startswith(("杆上", "地面")):
            return _face_point(o), o.name
    return scene.cursor.location.copy(), "3D 游标"


def floor_plan_svg(scene, subj):
    from ..scene import camera as lfcam
    from ..scene import gear
    items = []
    cam = scene.camera
    if cam:
        items.append(("cam", cam.matrix_world.translation.copy(), "相机", cam))
    for ob in gear.lfsim_lights(scene):
        items.append(("light", ob.matrix_world.translation.copy(), ob.name.split(" ·")[0], ob))
    for ob in gear.reflectors(scene):
        items.append(("refl", ob.matrix_world.translation.copy(), "反光板", ob))
    for ob in scene.objects:
        if ob.get(ROLE) == "PERSON" and not ob.name.startswith(("杆上", "地面")):
            items.append(("person", ob.matrix_world.translation.copy(), ob.name, ob))
    pts = [p for _k, p, _n, _o in items] + [subj]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    pad = 1.5
    x0, x1 = min(xs) - pad, max(xs) + pad
    y0, y1 = min(ys) - pad, max(ys) + pad
    span = max(x1 - x0, y1 - y0, 4.0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    W = 560
    k = W / span

    def T(p):
        return (W / 2 + (p.x - cx) * k, W / 2 - (p.y - cy) * k)

    out = ['<svg viewBox="0 0 %d %d" width="%d" height="%d" xmlns="http://www.w3.org/2000/svg" '
           'font-family="sans-serif" font-size="12">' % (W, W, W, W)]
    out.append('<rect width="100%" height="100%" fill="#fbfaf7" stroke="#ccc"/>')
    step = 1.0 if span < 15 else 5.0
    g = math.floor((cx - span / 2) / step) * step
    while g <= cx + span / 2:
        X, _ = T(Vector((g, 0, 0)))
        out.append('<line x1="%.1f" y1="0" x2="%.1f" y2="%d" stroke="#eee"/>' % (X, X, W))
        g += step
    g = math.floor((cy - span / 2) / step) * step
    while g <= cy + span / 2:
        _, Y = T(Vector((0, g, 0)))
        out.append('<line x1="0" y1="%.1f" x2="%d" y2="%.1f" stroke="#eee"/>' % (Y, W, Y))
        g += step
    # field of view wedge
    if cam:
        cpos = cam.matrix_world.translation
        if lfcam.is_lfsim(cam.data):
            s = cam.data.lfsim
            w, _h = optics.film_size(s)
            e = optics.bellows_draw(s)
            off = s.front_shift - s.rear_shift
            angs = [math.atan((off - w / 2) / e), math.atan((off + w / 2) / e)]
        else:
            fov = cam.data.angle_x
            angs = [-fov / 2, fov / 2]
        reach = max((subj - cpos).length * 1.6, 4.0)
        for a in angs:
            d_local = Vector((math.tan(a), 0, -1)).normalized()
            d = cam.matrix_world.to_3x3() @ d_local
            d.z = 0
            if d.length > 1e-6:
                d.normalize()
                A, B = T(cpos), T(cpos + d * reach)
                out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#7aa6d8" '
                           'stroke-dasharray="5 4"/>' % (A[0], A[1], B[0], B[1]))
    S = T(subj)
    out.append('<circle cx="%.1f" cy="%.1f" r="5" fill="#c33"/>' % S)
    for kind, p, name, ob in items:
        P = T(p)
        if kind == "light":
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e0a020" stroke-width="1.5"/>'
                       % (P[0], P[1], S[0], S[1]))
            out.append('<circle cx="%.1f" cy="%.1f" r="9" fill="#ffd35a" stroke="#a07000"/>' % P)
            out.append('<text x="%.1f" y="%.1f" dx="12" dy="4">%s (离地 %.1f m)</text>'
                       % (P[0], P[1], html.escape(name), gravity.height_above_ground(scene, ob)))
        elif kind == "refl":
            n = ob.matrix_world.to_3x3() @ Vector((0, 0, 1))
            t = Vector((-n.y, n.x, 0))
            if t.length > 1e-6:
                t.normalize()
            half = 0.5 * ob.dimensions.x if ob.dimensions.x else 0.5
            A, B = T(p - t * half), T(p + t * half)
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#999" stroke-width="5"/>'
                       % (A[0], A[1], B[0], B[1]))
            out.append('<text x="%.1f" y="%.1f" dx="8" dy="-8">%s</text>' % (P[0], P[1], name))
        elif kind == "cam":
            out.append('<rect x="%.1f" y="%.1f" width="16" height="12" fill="#335" />' % (P[0] - 8, P[1] - 6))
            out.append('<text x="%.1f" y="%.1f" dx="12" dy="16">相机 (离地 %.2f m)</text>'
                       % (P[0], P[1], gravity.height_above_ground(scene, ob) if ob else p.z))
        elif kind == "person":
            out.append('<circle cx="%.1f" cy="%.1f" r="7" fill="none" stroke="#c33"/>' % P)
            out.append('<text x="%.1f" y="%.1f" dx="10" dy="-6" fill="#c33">%s</text>' % (P[0], P[1], html.escape(name)))
    # scale bar and north arrow
    bar = 1.0 if span < 8 else (5.0 if span < 40 else 10.0)
    out.append('<line x1="20" y1="%d" x2="%.1f" y2="%d" stroke="#333" stroke-width="3"/>'
               % (W - 20, 20 + bar * k, W - 20))
    out.append('<text x="20" y="%d">%g m</text>' % (W - 28, bar))
    no = math.radians(scene.lfsim_sky.north_offset)
    nx, ny = -math.sin(no), math.cos(no)
    out.append('<g transform="translate(%d,40)"><line x1="0" y1="0" x2="%.1f" y2="%.1f" stroke="#333" '
               'stroke-width="2" marker-end="url(#a)"/><text x="%.1f" y="%.1f" text-anchor="middle">N</text></g>'
               % (W - 40, nx * 22, -ny * 22, nx * 32, -ny * 32 + 4))
    out.insert(1, '<defs><marker id="a" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto">'
                  '<path d="M0,0 L8,4 L0,8 z" fill="#333"/></marker></defs>')
    out.append('</svg>')
    return "\n".join(out)


def checklist(scene):
    """Pre-exposure checklist tailored to the set-up."""
    from ..scene import camera as lfcam, exposure, gear
    es = scene.lfsim_exp
    cam = scene.camera
    n, bf = exposure.aperture(scene)
    t = expocalc.shutter_seconds(es)
    items = []
    if cam and lfcam.is_lfsim(cam.data):
        s = cam.data.lfsim
        items.append("对焦：快门全开、光圈全开，放大镜看毛玻璃（%s）" % (
            "移轴后先看近处再看远处，近处景深最浅" if (s.front_tilt or s.front_swing) else "看主体眼睛"))
        if s.front_tilt or s.front_swing:
            items.append("移轴：前组俯仰 %+.1f° / 摇摆 %+.1f°，锁紧旋钮" % (s.front_tilt, s.front_swing))
        if s.front_rise or s.front_shift:
            items.append("升降移位：前组升 %+.0f mm、移 %+.0f mm；看毛玻璃四角有无暗角" % (s.front_rise, s.front_shift))
        if s.lens in optics.CONVERTIBLE and s.lens_rear_only:
            items.append("后组单独用：" + optics.CONVERTIBLE[s.lens][3])
        if bf > 1.0001:
            items.append("皮腔补偿已算进去：+%.2f 档（光圈刻度 %s，有效 %s）" % (
                math.log2(bf), units.fstop_str(n), units.fstop_str(n * math.sqrt(bf))))
    items.append("关快门 → 设光圈 %s、快门 %s → 上弦" % (units.fstop_str(n), units.shutter_str(t)))
    flt = [units.LENS_FILTERS[f][0] for f in (es.filter1, es.filter2) if f != "NONE"]
    if flt:
        items.append("装滤镜：%s（对焦后再装，补偿 +%.2f 档已算）" % ("、".join(flt), expocalc.filter_loss_stops(es)))
    if gear.lfsim_lights(scene):
        fl = [o for o in gear.lfsim_lights(scene) if gear.is_flash(o.data)]
        if fl:
            items.append("闪光：同步线/引闪器接好，镜间快门 X 档；试闪一次，看回电指示")
        items.append("灯和灯架压沙袋；收起入镜的灯架脚")
    items.append("插片夹 → 拉黑片（拉出后放在相机上不要丢）")
    r = expocalc.reciprocity(es)
    if r > 0.01:
        items.append("倒易律：已加 +%.2f 档；长曝光期间叫被摄者别动" % r)
    items.append("看一眼：人有没有眨眼、风有没有吹动、器材有没有入镜 → 按快门")
    items.append("插回黑片（黑色一面朝外表示已曝光）→ 记录片夹号 → 取下片夹")
    return items


def holder_log(sheets, bracket):
    offs = [b.strip() for b in bracket.split(",") if b.strip()] or ["0"]
    rows = []
    for i in range(sheets):
        rows.append("<tr><td>%d</td><td></td><td></td><td>%s</td><td></td><td></td><td></td></tr>" % (
            i + 1, html.escape(offs[i % len(offs)])))
    return ("<table class=\"lt\"><tr><th>#</th><th>片夹号 / 面</th><th>光圈 · 快门 (实际)</th><th>包围</th>"
            "<th>冲洗 (N / 推拉)</th><th>时间</th><th>备注</th></tr>%s</table>" % "".join(rows))


def inventory(scene):
    """Gear needed for this set-up: {category: {item: count}}."""
    from ..scene import gear, shaping
    inv = {}

    def add(cat, item, k=1):
        inv.setdefault(cat, {})
        inv[cat][item] = inv[cat].get(item, 0) + k
    for ob in gear.lfsim_lights(scene):
        if ob.hide_render:
            continue
        ls = ob.data.lfsim
        add("灯头", gear.light_name(ob.data))
        m = gear.modifier(ob.data)
        if m and ls.modifier != "none":
            add("附件", m.get("name", ls.modifier))
        st = gear.db()["stands"].get(ls.stand, {})
        if st:
            add("支撑", st.get("name", ls.stand))
        for g in (ls.gel1, ls.gel2):
            if g != "NONE":
                add("色片", units.GELS[g][0])
    for ob in gear.reflectors(scene):
        rf = gear.db()["reflectors"].get(ob.get("lfsim_reflector", ""), {})
        add("反光板", rf.get("name", ob.name))
    for ob in scene.objects:
        if ob.get(ROLE) == "PANEL":
            add("柔光布/黑旗", shaping.PANELS.get(ob.get("lfsim_panel"), (ob.name,))[0])
    es = scene.lfsim_exp
    for f in (es.filter1, es.filter2):
        if f != "NONE":
            add("滤镜", units.LENS_FILTERS[f][0])
    cam = scene.camera
    if cam and hasattr(cam.data, "lfsim"):
        s = cam.data.lfsim
        add("画幅", optics.FORMATS[s.film_format][0])
        add("镜头", optics.lens_label(s))
    add("胶片", units.FILMS[es.film][0], scene.lfsim_shot.sheets)
    return inv


def merge_inventory(invs):
    """Simultaneous need: max per item across shots, except film which adds up."""
    out = {}
    for inv in invs:
        for cat, items in inv.items():
            o = out.setdefault(cat, {})
            for k, v in items.items():
                o[k] = o.get(k, 0) + v if cat == "胶片" else max(o.get(k, 0), v)
    return out


def inventory_html(inv):
    rows = []
    for cat in ("画幅", "镜头", "胶片", "滤镜", "灯头", "附件", "色片", "支撑", "反光板", "柔光布/黑旗"):
        if cat in inv:
            rows.append("<tr><th>%s</th><td>%s</td></tr>" % (cat, "、".join(
                "%s ×%d" % (html.escape(k), v) for k, v in sorted(inv[cat].items()))))
    rows.append("<tr><th>固定带</th><td>沙袋 ×%d、备用电池、遮光布、放大镜、测光表、卷尺、手电（蓝调时）</td></tr>" %
                max(1, sum(inv.get("支撑", {}).values())))
    return "<table>%s</table>" % "".join(rows)


def side_view_svg(scene, subj):
    from ..scene import gear
    cam = scene.camera
    axis = (cam.matrix_world.translation - subj) if cam else Vector((0, -1, 0))
    axis.z = 0
    if axis.length < 1e-6:
        axis = Vector((0, -1, 0))
    axis.normalize()
    side_dir = Vector((axis.y, -axis.x, 0))  # camera's right as seen from behind the camera
    items = []
    if cam:
        items.append(("cam", cam.matrix_world.translation.copy(), "相机"))
    for ob in gear.lfsim_lights(scene):
        items.append(("light", ob.matrix_world.translation.copy(), ob.name.split(" ·")[0]))
    for ob in gear.reflectors(scene):
        items.append(("refl", ob.matrix_world.translation.copy(), "反光板"))
    for ob in scene.objects:
        if ob.get(ROLE) == "PANEL":
            items.append(("panel", ob.matrix_world.translation.copy(), "柔光布/黑旗"))
    ground = 0.0
    people = [o for o in scene.objects if o.get(ROLE) == "PERSON" and not o.name.startswith(("杆上", "地面"))]
    if people:
        ground = min(o.matrix_world.translation.z for o in people)

    def hx(p):
        d = p - subj
        d.z = 0
        r = d.length
        sgn = 1 if d.dot(side_dir) >= 0 else -1
        return sgn * r

    xs = [hx(p) for _k, p, _n in items] + [0.0]
    zs = [p.z - ground for _k, p, _n in items] + [subj.z - ground, 0.0]
    x0, x1 = min(xs) - 1, max(xs) + 2.5
    z1 = max(zs) + 0.8
    W, H = 560, 260
    kx = (W - 40) / max(x1 - x0, 3.0)
    kz = (H - 40) / max(z1, 2.5)
    k = min(kx, kz)

    def T(x, z):
        return 20 + (x - x0) * k, H - 20 - z * k

    out = ['<svg viewBox="0 0 %d %d" width="%d" height="%d" xmlns="http://www.w3.org/2000/svg" '
           'font-family="sans-serif" font-size="12">' % (W, H, W, H),
           '<rect width="100%" height="100%" fill="#fbfaf7" stroke="#ccc"/>']
    gx0, gy = T(x0, 0)
    gx1, _ = T(x1, 0)
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#888" stroke-width="2"/>' % (gx0, gy, gx1, gy))
    for m in range(0, int(z1) + 1):
        _, y = T(0, m)
        out.append('<text x="4" y="%.1f" fill="#999">%d m</text>' % (y + 4, m))
        out.append('<line x1="18" y1="%.1f" x2="%d" y2="%.1f" stroke="#eee"/>' % (y, W - 4, y))
    # subject
    sx, sy = T(0, subj.z - ground)
    _, s0 = T(0, 0)
    out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#c33" stroke-width="6"/>' % (sx, s0, sx, sy))
    out.append('<circle cx="%.1f" cy="%.1f" r="6" fill="#c33"/>' % (sx, sy))
    for kind, p, name in items:
        X, Y = T(hx(p), p.z - ground)
        col = {"cam": "#335", "light": "#e0a020", "refl": "#999", "panel": "#6a8"}[kind]
        out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-dasharray="3 3"/>' % (X, Y, X, s0, col))
        if kind == "light":
            out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e0a020"/>' % (X, Y, sx, sy))
        out.append('<circle cx="%.1f" cy="%.1f" r="7" fill="%s"/>' % (X, Y, col))
        out.append('<text x="%.1f" y="%.1f" dx="9" dy="-6">%s %.1f m</text>' % (X, Y, E(name), p.z - ground))
    out.append('<text x="%d" y="16" fill="#666">侧视：横向 = 到被摄者的水平距离（右 = 相机右侧），纵向 = 离地高度</text>' % 20)
    out.append("</svg>")
    return "".join(out)


def light_rows(scene, subj):
    from ..scene import gear, shaping
    rows, steps = [], []
    for ob in gear.lfsim_lights(scene):
        if ob.hide_render:
            continue
        ld = ob.data
        ls = ld.lfsim
        h = gear.head(ld) or {}
        m = gear.modifier(ld)
        side, el, dist = camera._relative(scene, subj, ob.matrix_world.translation)
        gels = [units.GELS[g][0] for g in (ls.gel1, ls.gel2) if g != "NONE"]
        _loss, mired = gear.gel_loss_and_mired(ls)
        st = gear.db()["stands"].get(ls.stand, {})
        name = ob.name.split(" ·")[0]
        rows.append([name, gear.light_name(ld), m.get("name", ""), gear.light_summary(ld, scene),
                     "%s，仰角 %.0f°，距 %.1f m，灯高 %.1f m" % (side, el, dist, ob.matrix_world.translation.z),
                     "%.0f K%s" % (units.shift_kelvin(ls.cct, mired), (" · " + "、".join(gels)) if gels else ""),
                     st.get("name", "")])
        steps.append("%s：%s放在%s，离人 %.1f m，灯头高 %.1f m，对准脸；%s，功率 %s" % (
            name, st.get("name", "灯架"), side, dist, ob.matrix_world.translation.z,
            m.get("name", "裸灯"), gear.light_summary(ld, scene)))
    for ob in gear.reflectors(scene):
        side, el, dist = camera._relative(scene, subj, ob.matrix_world.translation)
        f = gear.db()["reflector_faces"].get(ob.get("lfsim_face", "WHITE"), {})
        rf = gear.db()["reflectors"].get(ob.get("lfsim_reflector", ""), {})
        rows.append(["反光板", rf.get("name", ob.name), f.get("name", ""), "—",
                     "%s，仰角 %.0f°，距 %.1f m，中心高 %.1f m" % (side, el, dist, ob.matrix_world.translation.z),
                     "—", "手持 / 支架"])
        steps.append("反光板（%s面）：%s，离人 %.1f m，中心高 %.1f m，角度对准主光的反射方向" % (
            f.get("name", ""), side, dist, ob.matrix_world.translation.z))
    for ob in scene.objects:
        if ob.get(ROLE) != "PANEL":
            continue
        side, el, dist = camera._relative(scene, subj, ob.matrix_world.translation)
        lab = shaping.PANELS.get(ob.get("lfsim_panel"), (ob.name,))[0]
        rows.append(["控光", lab, ob.get("lfsim_panel_light", ""), "—",
                     "%s，距 %.1f m，中心高 %.1f m" % (side, dist, ob.matrix_world.translation.z), "—", "C 架 / 手持"])
        steps.append("%s：%s，离人 %.1f m，中心高 %.1f m" % (lab, side, dist, ob.matrix_world.translation.z))
    return rows, steps


def exposure_alternatives(scene, samples=64):
    """Meter the first meter point under clear and overcast skies at the
    same time of day. Returns [(label, lux, rec aperture, shutter at the
    planned aperture)]."""
    from ..scene import meter, exposure
    pts = meter.meter_points(scene)
    sk = scene.lfsim_sky
    if not pts or not sk.enabled:
        return []
    mp = pts[0]
    keep = {k: mp.get(k) for k in ("lfsim_amb_lux", "lfsim_flash_lxs", "lfsim_rec_n", "lfsim_dev_stops", "lfsim_nat_lux",
                                   "lfsim_cct", "lfsim_tint_cc", "lfsim_nat_cct", "lfsim_key")}
    cond0 = sk.condition
    n_plan, _bf = exposure.aperture(scene)
    t_plan = expocalc.shutter_seconds(scene.lfsim_exp)
    out = []
    try:
        for cond, lab in (("CLEAR", "晴天"), ("OVERCAST", "阴天")):
            if cond == cond0:
                continue
            sk.condition = cond
            amb, fl, rec = meter.measure_point(scene, mp, samples)
            t_eq = t_plan * (n_plan / rec) ** 2 if rec > 0 else t_plan
            out.append((lab, amb, rec, t_eq, fl > 0))
    finally:
        sk.condition = cond0
        for k, v in keep.items():
            if v is not None:
                mp[k] = v
            elif k in mp:
                del mp[k]
    return out


def table(rows, head=None):
    h = ("<tr>%s</tr>" % "".join("<th>%s</th>" % E(c) for c in head)) if head else ""
    return '<table class="lt">%s%s</table>' % (h, "".join(
        "<tr>%s</tr>" % "".join("<td>%s</td>" % E(str(c)) for c in r) for r in rows))


def kv(rows):
    return "<table>%s</table>" % "".join("<tr><th>%s</th><td>%s</td></tr>" % (E(k), E(str(v))) for k, v in rows)


def risks(scene, alts):
    out = ["%s：%s" % (c, w) for c, w in checks.collect_warnings(scene)]
    sk = scene.lfsim_sky
    if sk.enabled:
        t0, t1, lab = time_window(sk)
        mins = (t1 - t0) * 60
        if lab == "蓝调时刻" or mins < 40:
            out.append("可用时间只有约 %.0f 分钟（%s）：提前 40 分钟到场架好机，先拍一张保底" % (mins, lab))
        rate = light_change_per_10min(sk)
        if abs(rate) >= 0.25:
            out.append("光线每 10 分钟变化 %+.1f 档：每张都重新测光" % rate)
        if sk.condition == "CLEAR":
            out.append("晴天阴影会移动：建筑阴影边界每 10 分钟移动明显，按时间表拍")
    if alts:
        out.append("天气和计划不同时用下面的备选曝光；人造光的比例也会变，阴天时灯显得更亮")
    out.append("出门前：电池充满、片夹装好并编号、黑布、放大镜、测光表、沙袋")
    return out
