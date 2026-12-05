# SPDX-License-Identifier: MIT
"""Rebuild ZZZ_Toon_Core.blend (node groups ZZZ_Toon_Core, ZZZ_Toon_Maps, ZZZ_Toon_Outline).

    blender --factory-startup -b --python export.py
"""
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from zzz_toon import __version__, toon_build, toon_maps, toon_outline, toon_surface


def _verify_group(ng):
    """Topology self-check: no undefined nodes, outputs linked, and no dead compute nodes."""
    undefined = [n.name for n in ng.nodes if n.bl_idname == 'NodeUndefined']
    assert not undefined, f'{ng.name}: Undefined nodes found: {undefined}'

    group_out = next((n for n in ng.nodes if n.bl_idname == 'NodeGroupOutput'), None)
    assert group_out is not None, f'{ng.name}: Missing NodeGroupOutput'

    unlinked_out = [
        s.name for s in group_out.inputs
        if s.bl_idname != 'NodeSocketVirtual' and not s.is_linked
    ]
    assert not unlinked_out, f'{ng.name}: Unlinked group outputs: {unlinked_out}'

    # Check backward reachability from NodeGroupOutput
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


def main():
    toon_build.ensure_goo_nodes()
    core = toon_build.build(reuse_existing=True)
    maps = toon_maps.build(reuse_existing=True)
    outline = toon_outline.shader_group('zzz_toon')
    groups = {core, maps, outline}

    for ng in groups:
        ng['zzz_toon_role'] = ng.name
        ng['zzz_toon_version'] = toon_surface.VERSION
        ng['zzz_toon_package_version'] = __version__
        ng.use_fake_user = True
        _verify_group(ng)

    out = os.path.join(HERE, 'ZZZ_Toon_Core.blend')
    tmp = os.path.join(HERE, '.ZZZ_Toon_Core.blend.tmp')
    if os.path.exists(tmp):
        os.remove(tmp)
    bpy.data.libraries.write(tmp, groups, fake_user=True, compress=True)
    os.replace(tmp, out)
    size_kb = os.path.getsize(out) / 1024.0
    print('EXPORT', out, f'{size_kb:.1f} KB', {ng.name: len(ng.nodes) for ng in groups})


if __name__ == '__main__':
    main()
