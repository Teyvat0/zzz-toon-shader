# SPDX-License-Identifier: MIT
"""Rebuild ZZZ_Toon_Core.blend (node groups ZZZ_Toon_Core, ZZZ_Toon_Maps, ZZZ_Toon_Outline).

    blender --factory-startup -b --python export.py
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from zzz_toon import __version__, toon_build, toon_lib, toon_maps, toon_outline, toon_surface


def _verify_group(ng, visited_groups=None):
    """Recursive topology self-check: no undefined nodes, outputs linked, and no dead nodes."""
    if visited_groups is None:
        visited_groups = set()
    if ng.name in visited_groups:
        return
    visited_groups.add(ng.name)

    undefined = [n.name for n in ng.nodes if n.bl_idname == 'NodeUndefined']
    assert not undefined, f'{ng.name}: Undefined nodes found: {undefined}'

    group_out = next((n for n in ng.nodes if n.bl_idname == 'NodeGroupOutput'), None)
    assert group_out is not None, f'{ng.name}: Missing NodeGroupOutput'

    unlinked_out = [
        s.name for s in group_out.inputs
        if s.bl_idname != 'NodeSocketVirtual' and not s.is_linked
    ]
    assert not unlinked_out, f'{ng.name}: Unlinked group outputs: {unlinked_out}'

    visited = set()
    stack = [group_out]
    while stack:
        node = stack.pop()
        if node in visited:
            continue
        visited.add(node)
        for sock in node.inputs:
            for link in sock.links:
                stack.append(link.from_node)

    dead = [
        f'{n.name} ({n.bl_idname})'
        for n in ng.nodes
        if n not in visited and n.bl_idname not in {'NodeFrame', 'NodeReroute'}
    ]
    assert not dead, f'{ng.name}: Dead/unreachable nodes detected: {dead}'

    for n in ng.nodes:
        if n.bl_idname == 'ShaderNodeGroup' and n.node_tree is not None:
            _verify_group(n.node_tree, visited_groups)


def _node_box(node):
    w, h = toon_lib.estimate_node_size(node)
    return (node.location.x, node.location.y - h, node.location.x + w, node.location.y)


def _verify_no_overlap(ng, visited_groups=None):
    """Recursive layout check: zero overlapping nodes and zero colliding frames."""
    if visited_groups is None:
        visited_groups = set()
    if ng.name in visited_groups:
        return
    visited_groups.add(ng.name)

    nodes = [n for n in ng.nodes if n.bl_idname != 'NodeFrame']
    boxes = [(n, _node_box(n)) for n in nodes]
    overlaps = []
    for idx, (na, ba) in enumerate(boxes):
        for nb, bb in boxes[idx + 1:]:
            ix = min(ba[2], bb[2]) - max(ba[0], bb[0])
            iy = min(ba[3], bb[3]) - max(ba[1], bb[1])
            if ix > 1.0 and iy > 1.0:
                overlaps.append(f'{na.name} vs {nb.name} ({ix:.0f}x{iy:.0f})')
    assert not overlaps, f'{ng.name}: Node overlaps detected: {overlaps[:5]}'

    # Check frame bounding boxes do not overlap each other
    frame_boxes = {}
    for n, box in boxes:
        if n.parent is not None and n.parent.bl_idname == 'NodeFrame':
            cur = frame_boxes.get(n.parent)
            if cur is None:
                frame_boxes[n.parent] = list(box)
            else:
                cur[0] = min(cur[0], box[0])
                cur[1] = min(cur[1], box[1])
                cur[2] = max(cur[2], box[2])
                cur[3] = max(cur[3], box[3])
    f_list = list(frame_boxes.items())
    frame_overlaps = []
    for idx, (fa, ba) in enumerate(f_list):
        for fb, bb in f_list[idx + 1:]:
            ix = min(ba[2], bb[2]) - max(ba[0], bb[0])
            iy = min(ba[3], bb[3]) - max(ba[1], bb[1])
            if ix > 1.0 and iy > 1.0:
                frame_overlaps.append(f'{fa.label} vs {fb.label}')
    assert not frame_overlaps, f'{ng.name}: Frame overlaps detected: {frame_overlaps[:5]}'

    for n in ng.nodes:
        if n.bl_idname == 'ShaderNodeGroup' and n.node_tree is not None:
            _verify_no_overlap(n.node_tree, visited_groups)


def main():
    toon_build.ensure_npr53_nodes()
    core = toon_build.build(reuse_existing=True)
    maps = toon_maps.build(reuse_existing=True)
    outline = toon_outline.shader_group('zzz_toon')
    groups = {core, maps, outline}

    all_trees = set()
    for ng in groups:
        ng['zzz_toon_role'] = ng.name
        ng['zzz_toon_version'] = toon_surface.VERSION
        ng['zzz_toon_package_version'] = __version__
        ng.use_fake_user = True
        _verify_group(ng, all_trees)
        _verify_no_overlap(ng)

    out = os.path.join(HERE, 'ZZZ_Toon_Core.blend')
    tmp = os.path.join(HERE, '.ZZZ_Toon_Core.blend.tmp')
    if os.path.exists(tmp):
        os.remove(tmp)
    bpy.data.libraries.write(tmp, groups, fake_user=True, compress=True)
    os.replace(tmp, out)
    size_kb = os.path.getsize(out) / 1024.0
    sub_count = len(all_trees) - len(groups)
    print(
        'EXPORT', out, f'{size_kb:.1f} KB',
        {'top_groups': {ng.name: len(ng.nodes) for ng in groups}, 'sub_groups': sub_count, 'total_trees': len(all_trees)},
    )


if __name__ == '__main__':
    main()
