# SPDX-License-Identifier: MIT
"""ZZZ_Toon: code-built toon shader node groups for Blender 5.3 native NPR.

Python source code is MIT licensed; exported .blend node assets are CC BY 4.0.
"""

__version__ = '0.5.0'


def build_all(owner='zzz_toon', reuse_existing=True):
    """Build ZZZ_Toon_Core, ZZZ_Toon_Maps, and ZZZ_Toon_Outline node groups."""
    from . import toon_build, toon_maps, toon_outline
    core = toon_build.build(reuse_existing=reuse_existing)
    maps = toon_maps.build(reuse_existing=reuse_existing)
    outline = toon_outline.shader_group(owner)
    return core, maps, outline
