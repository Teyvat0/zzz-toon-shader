# SPDX-License-Identifier: MIT
"""Small helpers for building cleanly structured node groups by script (Blender 5.3 native NPR)."""
import bpy

# Deterministic node size heuristics (headless Blender reports dimensions == (0, 0)).
_TALL_NODES = {
    'ShaderNodeMix',
    'ShaderNodeMixRGB',
    'ShaderNodeMapRange',
    'ShaderNodeBsdfGlossy',
    'ShaderNodeHueSaturation',
    'ShaderNodeValToRGB',
    'ShaderNodeLightEvaluation',
    'ShaderNodeLightInfo',
    'ShaderNodeShadowRaycast',
    'ShaderNodeLightAccumulation',
    'ShaderNodeAmbientOcclusion',
    'ShaderNodeLayerWeight',
    'ShaderNodeNormalMap',
    'ShaderNodeVectorTransform',
}


_MATH_LABELS = {
    'ADD': '相加', 'SUBTRACT': '相减', 'MULTIPLY': '相乘', 'DIVIDE': '相除',
    'MULTIPLY_ADD': '乘加', 'POWER': '幂运算', 'SQRT': '开平方', 'ABSOLUTE': '绝对值',
    'MINIMUM': '取较小值', 'MAXIMUM': '取较大值', 'LESS_THAN': '小于判定',
    'GREATER_THAN': '大于判定', 'COMPARE': '近似相等', 'FLOOR': '向下取整',
}
_VMATH_LABELS = {
    'ADD': '向量相加', 'SUBTRACT': '向量相减', 'MULTIPLY': '向量逐项相乘',
    'DOT_PRODUCT': '点积', 'CROSS_PRODUCT': '叉积', 'SCALE': '向量缩放',
    'NORMALIZE': '向量归一化', 'LENGTH': '向量长度', 'MINIMUM': '向量取较小', 'MAXIMUM': '向量取较大',
}


def _auto_label_shader_nodes(nt):
    for n in nt.nodes:
        if n.bl_idname in ('NodeFrame', 'NodeGroupInput', 'NodeGroupOutput', 'NodeReroute'):
            continue
        if (getattr(n, 'label', '') or '').strip():
            continue
        if n.bl_idname == 'ShaderNodeMath':
            n.label = _MATH_LABELS.get(n.operation, n.operation)
        elif n.bl_idname == 'ShaderNodeVectorMath':
            n.label = _VMATH_LABELS.get(n.operation, n.operation)
        elif n.bl_idname in ('ShaderNodeMix', 'ShaderNodeMixRGB'):
            n.label = '混合'
        elif n.bl_idname == 'ShaderNodeNewGeometry':
            n.label = '几何表面信息'
        elif n.bl_idname == 'ShaderNodeSeparateColor':
            n.label = '拆解色彩通道'
        elif n.bl_idname == 'ShaderNodeCombineColor':
            n.label = '合成色彩通道'
        elif n.bl_idname == 'ShaderNodeSeparateXYZ':
            n.label = '拆解 XYZ 分量'
        elif n.bl_idname == 'ShaderNodeCombineXYZ':
            n.label = '合成 XYZ 向量'
        elif n.bl_idname == 'ShaderNodeShaderToRGB':
            n.label = '着色转 RGB'
        elif n.bl_idname == 'ShaderNodeRGBToBW':
            n.label = '色彩转灰度'


def estimate_node_size(node):
    """估算节点在编辑器中的像素宽高 (width, height)，兼容无头模式。"""
    if node.bl_idname == 'NodeReroute':
        return (28.0, 28.0)
    vis_in = sum(1 for s in node.inputs if not s.hide and s.enabled)
    vis_out = sum(1 for s in node.outputs if not s.hide and s.enabled)
    raw_w = float(getattr(node, 'width', 140.0) or 140.0)
    if node.bl_idname in ('ShaderNodeTexImage', 'ShaderNodeValToRGB'):
        return (max(raw_w, 248.0), max(240.0, 56.0 + 24.0 * max(vis_in, vis_out, 1)))
    width = max(raw_w, 210.0 if node.bl_idname == 'ShaderNodeGroup' else 165.0)
    base_h = 128.0 if node.bl_idname in _TALL_NODES else (112.0 if node.bl_idname == 'ShaderNodeGroup' else 92.0)
    height = max(base_h, 54.0 + 24.0 * max(vis_in, vis_out, 1))
    return (width, height)


def hide_unused_group_inputs(nt):
    """Hide unlinked sockets on every NodeGroupInput and drop completely unused copies."""
    inputs = [n for n in nt.nodes if n.bl_idname == 'NodeGroupInput']
    linked = [n for n in inputs if any(s.is_linked for s in n.outputs)]
    for node in inputs:
        if node not in linked and len(linked) > 0:
            nt.nodes.remove(node)
            continue
        for sock in node.outputs:
            if sock.bl_idname == 'NodeSocketVirtual':
                continue
            sock.hide = not sock.is_linked
        node.width = max(float(node.width or 140.0), 175.0)


def layout_group(nt, *, frame_order=None, x_gap=110.0, y_pad=64.0, frame_gap=160.0,
                 origin_x=0.0, origin_y=0.0):
    """确定性 DAG 分列防重叠排版，并自动为未标注节点补充中文标签。"""
    hide_unused_group_inputs(nt)
    _auto_label_shader_nodes(nt)
    y_pad = max(float(y_pad), 64.0)
    frame_gap = max(float(frame_gap), 160.0)

    for fr in nt.nodes:
        if fr.bl_idname == 'NodeFrame':
            fr.location = (0.0, 0.0)
            fr.shrink = True

    nodes = [n for n in nt.nodes if n.bl_idname != 'NodeFrame']
    if not nodes:
        return

    index_of = {n: idx for idx, n in enumerate(nodes)}
    preds = {n: [] for n in nodes}
    succs = {n: [] for n in nodes}
    for link in nt.links:
        fn, tn = link.from_node, link.to_node
        if fn in preds and tn in preds and fn is not tn:
            if fn not in preds[tn]:
                preds[tn].append(fn)
                succs[fn].append(tn)

    frame_rank = {}
    if frame_order:
        for r, fr in enumerate(frame_order):
            if fr is not None:
                frame_rank[fr] = r

    def stage_of(n):
        if n.bl_idname == 'NodeGroupOutput':
            return (len(frame_order) if frame_order else 0) + 1
        p = n.parent
        while p is not None and p not in frame_rank:
            p = p.parent
        if p in frame_rank:
            return frame_rank[p]
        return len(frame_order) if frame_order else 0

    # Topological order via Kahn's algorithm (deterministic tie-break by creation order)
    in_deg = {n: len(set(preds[n])) for n in nodes}
    queue = sorted([n for n, d in in_deg.items() if d == 0], key=lambda n: index_of[n])
    topo = []
    while queue:
        cur = queue.pop(0)
        topo.append(cur)
        for nxt in succs[cur]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                queue.append(nxt)
                queue.sort(key=lambda n: index_of[n])
    for n in nodes:
        if n not in topo:
            topo.append(n)

    # Assign relative column inside each stage, then pack stages sequentially
    stage_groups = {}
    for n in topo:
        st = stage_of(n)
        stage_groups.setdefault(st, []).append(n)

    col = {}
    global_col_offset = 0
    stage_starts = {}
    for st in sorted(stage_groups):
        stage_starts[st] = global_col_offset
        st_nodes = stage_groups[st]
        local_col = {}
        for n in st_nodes:
            same_stage_preds = [p for p in preds[n] if stage_of(p) == st]
            if not same_stage_preds or n.bl_idname == 'NodeGroupInput':
                local_col[n] = 0
            else:
                local_col[n] = max(local_col[p] for p in same_stage_preds) + 1
        max_lc = max(local_col.values()) if local_col else 0
        for n, lc in local_col.items():
            col[n] = global_col_offset + lc
        global_col_offset += max_lc + 1

    # Compute X coordinate per column based on max node width in that column + gap
    cols = {}
    for n, c in col.items():
        cols.setdefault(c, []).append(n)

    stage_by_col = {}
    for st, start_c in stage_starts.items():
        stage_by_col[start_c] = st

    col_x = {}
    cur_x = float(origin_x)
    sorted_cols = sorted(cols)
    prev_stage = None
    for c in sorted_cols:
        st = stage_of(cols[c][0])
        if prev_stage is not None and st != prev_stage:
            cur_x += frame_gap
        col_x[c] = cur_x
        max_w = max(estimate_node_size(n)[0] for n in cols[c])
        cur_x += max_w + x_gap
        prev_stage = st

    # Assign Y coordinates column by column, ordering by upstream barycenter Y
    node_y = {}
    for c in sorted_cols:
        c_nodes = cols[c]

        def sort_key(n):
            p_ys = [node_y[p] for p in preds[n] if p in node_y]
            if p_ys:
                return (-sum(p_ys) / len(p_ys), index_of[n])
            return (-float(n.location.y), index_of[n])

        c_nodes.sort(key=sort_key)
        total_h = sum(estimate_node_size(n)[1] for n in c_nodes) + y_pad * max(len(c_nodes) - 1, 0)
        cur_y = float(origin_y) + total_h * 0.5
        for n in c_nodes:
            _, h = estimate_node_size(n)
            n.location = (col_x[c], cur_y)
            node_y[n] = cur_y - h * 0.5
            cur_y -= (h + y_pad)


class G:
    """Thin wrapper over a node tree: add nodes, frames, local inputs, and link by socket or value."""

    def __init__(self, nt):
        self.nt = nt
        self.x = 0
        self.parent_frame = None
        self._group_inputs = []

    def frame(self, label, x=0, y=0, color=None, label_size=22):
        """Create a NodeFrame at (0, 0) so child locations stay exact world coordinates."""
        fr = self.nt.nodes.new('NodeFrame')
        fr.label = label
        fr.location = (0, 0)
        fr.shrink = True
        fr.label_size = label_size
        if color is not None:
            fr.use_custom_color = True
            fr.color = color
        return fr

    def sub_input(self, x=0, y=0, label='Inputs', parent=None, width=175):
        """Create a localized NodeGroupInput copy whose unused sockets can be hidden later."""
        gi = self.n('NodeGroupInput', x, y, label=label, parent=parent, width=width)
        self._group_inputs.append(gi)
        return gi

    def hide_unused_inputs(self):
        """Hide all unlinked sockets on NodeGroupInput nodes inside this tree."""
        hide_unused_group_inputs(self.nt)

    def reroute(self, sock, x=0, y=0, label=None, parent=None):
        """Insert a NodeReroute fed by `sock` and return its output socket."""
        rr = self.n('NodeReroute', x, y, label=label, parent=parent)
        self.L(sock, rr.inputs[0])
        return rr.outputs[0]

    def n(self, idname, x=0, y=0, label=None, parent=None, **props):
        node = self.nt.nodes.new(idname)
        node.location = (x, y)
        if label:
            node.label = label
        frame = parent if parent is not None else self.parent_frame
        if frame is not None and idname != 'NodeFrame':
            node.parent = frame
        for k, v in props.items():
            setattr(node, k, v)
        return node

    def L(self, a, b):
        """Link output socket `a` to input socket `b`."""
        self.nt.links.new(a, b)

    def set(self, sock, v):
        """Set a socket constant or link a socket."""
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        else:
            sock.default_value = v

    def math(self, op, a, b=None, c=None, x=0, y=0, clamp=False, label=None):
        m = self.n('ShaderNodeMath', x, y, label=label, operation=op,
                   use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.set(m.inputs[i], v)
        return m.outputs[0]

    def vmath(self, op, a, b=None, c=None, x=0, y=0, label=None):
        m = self.n('ShaderNodeVectorMath', x, y, label=label, operation=op)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self.set(m.inputs[3 if (op == 'SCALE' and i == 1) else i], v)
        return m

    def mix(self, fac, a, b, x=0, y=0, kind='RGBA', clamp_factor=True, label=None):
        m = self.n('ShaderNodeMix', x, y, label=label, data_type=kind, clamp_factor=clamp_factor)
        i = {'RGBA': (6, 7, 2), 'FLOAT': (2, 3, 0), 'VECTOR': (4, 5, 1)}[kind]
        self.set(m.inputs[0], fac)
        self.set(m.inputs[i[0]], a)
        self.set(m.inputs[i[1]], b)
        return m.outputs[i[2]]

    def smooth(self, v, lo, hi, x=0, y=0, label=None):
        """smoothstep(lo, hi, v) via Map Range (float)."""
        m = self.n('ShaderNodeMapRange', x, y, label=label,
                   interpolation_type='SMOOTHSTEP', data_type='FLOAT',
                   clamp=True)
        self.set(m.inputs[0], v)
        self.set(m.inputs[1], lo)
        self.set(m.inputs[2], hi)
        return m.outputs[0]
