"""Build the simulator's Unreal assets from code (run inside the editor's Python).

    UnrealEditor-Cmd.exe Wildfire.uproject -ExecutePythonScript="<project>/Tools/build_assets.py" -unattended -nullrhi -nosplash

Creates (overwrites) in /Game/Wildfire:
    Materials/M_Terrain    ground: sRGB vertex colours + cell states (StateTex) + overlays (OverlayTex)
    Materials/M_Foliage    trees / shrubs / houses: per-instance burn state (0 alive, 1 burning, 2 charred)
    Materials/M_Flame      additive flame cards, flicker in the shader, per-instance intensity
    Materials/M_Smoke      lit translucent smoke puffs, per-instance opacity
    Materials/M_Unit       helicopters, trucks, drones (vertex colours)
    Materials/M_WaterDrop  falling water / hose stream
    Materials/M_Marker     glowing map markers (Color parameter)
    Materials/MPC_Wildfire parameters set by the game each frame (FireGlow: brighter fire in daylight)
    Maps/L_Wildfire        the template's sky level, with WildfireGameMode as its game mode

Why a script: every asset can be rebuilt and reviewed as text, instead of hand-made binary assets.
The shader logic lives in Custom (HLSL) nodes so it reads like code in this file.
"""

import os
import re

import unreal

ROOT = "/Game/Wildfire"
MATERIALS = f"{ROOT}/Materials"
LEVEL = f"{ROOT}/Maps/L_Wildfire"
TEMPLATE_LEVEL = "/Game/SimBlank/Levels/SimBlank"

AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
EAL = unreal.EditorAssetLibrary
F1 = unreal.CustomMaterialOutputType.CMOT_FLOAT1
F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3


# ------------------------------------------------------------------------------------ helpers


def new_material(name):
    """An empty material at Materials/<name>. An existing one is cleared and reused, not deleted:
    other assets reference it, so the editor refuses to delete it on a re-run."""
    path = f"{MATERIALS}/{name}"
    if EAL.does_asset_exist(path):
        mat = EAL.load_asset(path)
        MEL.delete_all_material_expressions(mat)
        return mat
    return AT.create_asset(name, MATERIALS, unreal.Material, unreal.MaterialFactoryNew())


def node(mat, cls, x, y, **props):
    expr = MEL.create_material_expression(mat, cls, x, y)
    for key, value in props.items():
        expr.set_editor_property(key, value)
    return expr


def scalar(mat, name, default, x, y):
    return node(
        mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=default
    )


def custom(mat, description, code, inputs, out_type, x, y):
    """A Custom HLSL node. inputs: list of (pin name, expression, output name)."""
    expr = node(
        mat, unreal.MaterialExpressionCustom, x, y, code=code, output_type=out_type, description=description
    )
    pins = []
    for pin_name, _, _ in inputs:
        pin = unreal.CustomInput()
        pin.set_editor_property("input_name", pin_name)
        pins.append(pin)
    expr.set_editor_property("inputs", pins)
    for pin_name, source, output in inputs:
        if not MEL.connect_material_expressions(source, output, expr, pin_name):
            unreal.log_error(f"{mat.get_name()}: could not connect {pin_name}")
    return expr


def out(mat, expr, prop):
    if not MEL.connect_material_property(expr, "", prop):
        unreal.log_error(f"{mat.get_name()}: could not connect {prop}")


def finish(mat):
    MEL.recompile_material(mat)
    EAL.save_loaded_asset(mat)
    unreal.log(f"built {mat.get_path_name()}")


MPC_PATH = f"{MATERIALS}/MPC_Wildfire"


def build_parameter_collection():
    """MPC_Wildfire: values the game sets every frame for every material at once (FireGlow follows daylight)."""
    if EAL.does_asset_exist(MPC_PATH):
        mpc = EAL.load_asset(MPC_PATH)  # updated in place (materials reference it, so it cannot be deleted)
    else:
        mpc = AT.create_asset(
            "MPC_Wildfire",
            MATERIALS,
            unreal.MaterialParameterCollection,
            unreal.MaterialParameterCollectionFactoryNew(),
        )
    glow = unreal.CollectionScalarParameter()
    glow.set_editor_property("parameter_name", "FireGlow")
    glow.set_editor_property("default_value", 1.0)
    mpc.set_editor_property("scalar_parameters", [glow])
    EAL.save_loaded_asset(mpc)
    unreal.log(f"built {mpc.get_path_name()}")
    return mpc


def fire_glow(mat, x, y):
    """The FireGlow value of MPC_Wildfire, as a node."""
    expr = node(mat, unreal.MaterialExpressionCollectionParameter, x, y)
    expr.set_editor_property("collection", unreal.load_asset(MPC_PATH))
    expr.set_editor_property("parameter_name", "FireGlow")
    return expr


def state_texture_param(mat, name, x, y):
    # Runtime textures are 8-bit sRGB (see UWildfireTerrainComponent), so the default is an sRGB black.
    tex = unreal.load_asset("/Engine/EngineResources/Black")
    return node(
        mat,
        unreal.MaterialExpressionTextureObjectParameter,
        x,
        y,
        parameter_name=name,
        texture=tex,
        sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR,
    )


# ------------------------------------------------------------------------------------ materials

TERRAIN_BASE = r"""
float3 col = pow(saturate(VC), 2.2);                     // vertex colours are sRGB
float2 uv = (WP.xy - float2(OX, OY)) / Size;            // window UV (cell states live here)
bool inside = all(uv >= 0.0) && all(uv <= 1.0);
float4 s = inside ? Texture2DSample(StateTex, StateTexSampler, uv) : float4(0, 0, 0, 0);
float4 o = inside ? Texture2DSample(OverlayTex, OverlayTexSampler, uv) : float4(0, 0, 0, 0);
float n = frac(sin(dot(floor(WP.xy / 300.0), float2(12.9898, 78.233))) * 43758.5453);
float3 ash = lerp(float3(0.010, 0.009, 0.008), float3(0.045, 0.042, 0.038), n);
col = lerp(col, ash, saturate(s.g * 1.1));                             // burned: charcoal and ash
col = lerp(col, float3(0.03, 0.012, 0.006), saturate(s.r));            // burning: glowing ground below
col = lerp(col, col * float3(0.45, 0.52, 0.68), saturate(s.b));        // wet: dark, bluish
col = lerp(col, float3(0.16, 0.10, 0.055), saturate(s.a));             // firebreak: scraped soil
// Outside the window nothing (or only trees) is drawn on the ground: fake shrub clumps and bare rock
// with value noise at 60, 26 and 11 m, faded out by 4 km from the camera so wide views do not shimmer.
float near = 1.0 - saturate(distance(WP, Cam) / 400000.0);
if (!inside && near > 0.0)
{
    float2 p = WP.xy / 6000.0;
    float m = 0.0;
    float amp = 0.5;
    [unroll] for (int k = 0; k < 3; k++)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f * f * (3.0 - 2.0 * f);
        float a = frac(sin(dot(i, float2(12.9898, 78.233))) * 43758.5453);
        float b = frac(sin(dot(i + float2(1, 0), float2(12.9898, 78.233))) * 43758.5453);
        float c = frac(sin(dot(i + float2(0, 1), float2(12.9898, 78.233))) * 43758.5453);
        float d = frac(sin(dot(i + float2(1, 1), float2(12.9898, 78.233))) * 43758.5453);
        m += amp * lerp(lerp(a, b, f.x), lerp(c, d, f.x), f.y);
        p *= 2.3;
        amp *= 0.5;
    }
    float3 rock = lerp(col, float3(0.32, 0.30, 0.26), 0.5);               // pale limestone, low m
    float3 clump = col * float3(0.55, 0.62, 0.45);                       // dark shrub clumps, high m
    float3 detail = lerp(rock, col, smoothstep(0.15, 0.35, m));
    detail = lerp(detail, clump, smoothstep(0.45, 0.6, m));
    col = lerp(col, detail, near);
}
if (!inside) { float l = dot(col, float3(0.3, 0.59, 0.11)); col = lerp(col, l.xxx, 0.3) * 0.85; }
col = lerp(col, float3(0.9, 0.08, 0.02), ShowThreat * saturate(o.r) * 0.75);   // threat map overlay
float2 f = abs(frac(uv * 8.0) - 0.5);
float grid = inside ? saturate((max(f.x, f.y) - 0.494) * 200.0) : 0.0;
col = lerp(col, float3(0.9, 0.9, 0.9), ShowSectors * grid * 0.7);              // 8 x 8 command sectors
col = lerp(col, float3(0.15, 0.45, 1.0), ShowSectors * saturate(o.g) * 0.25);  // sectors being worked
float2 e = min(uv, 1.0 - uv);
float edge = (all(uv > -0.003) && all(uv < 1.003)) ? saturate(1.0 - abs(min(e.x, e.y)) * 500.0) : 0.0;
return lerp(col, float3(1.0, 0.75, 0.1), edge * 0.85);                          // simulated window outline
"""

TERRAIN_GLOW = r"""
float2 uv = (WP.xy - float2(OX, OY)) / Size;
if (any(uv < 0.0) || any(uv > 1.0)) return float3(0, 0, 0);
float4 s = Texture2DSample(StateTex, StateTexSampler, uv);
float n = frac(sin(dot(floor(WP.xy / 200.0), float2(12.9898, 78.233))) * 43758.5453);
float flick = 0.65 + 0.35 * sin(Time * (5.0 + 4.0 * n) + n * 40.0);
float3 hot = lerp(float3(1.0, 0.18, 0.02), float3(1.0, 0.5, 0.08), n);
return hot * saturate(s.r) * flick * Scale * Glow;
"""

TERRAIN_SPECULAR = r"""
float2 uv = (WP.xy - float2(OX, OY)) / Size;
float burned = 0.0;
if (all(uv >= 0.0) && all(uv <= 1.0)) { burned = saturate(Texture2DSample(StateTex, StateTexSampler, uv).g); }
return 0.5 * (1.0 - 0.85 * burned);   // charcoal and ash do not shine
"""


def build_terrain():
    m = new_material("M_Terrain")
    vc = node(m, unreal.MaterialExpressionVertexColor, -900, 0)
    wp = node(m, unreal.MaterialExpressionWorldPosition, -900, 150)
    cam = node(m, unreal.MaterialExpressionCameraPositionWS, -900, 225)
    time = node(m, unreal.MaterialExpressionTime, -900, 300)
    state = state_texture_param(m, "StateTex", -900, 450)
    overlay = state_texture_param(m, "OverlayTex", -900, 650)
    ox, oy = scalar(m, "OriginX", 0.0, -1200, 0), scalar(m, "OriginY", 0.0, -1200, 100)
    size = scalar(m, "SizeCm", 384000.0, -1200, 200)
    threat, sectors = scalar(m, "ShowThreat", 0.0, -1200, 300), scalar(m, "ShowSectors", 0.0, -1200, 400)
    scale = scalar(m, "EmissiveScale", 25.0, -1200, 500)
    base = custom(
        m,
        "Terrain colour",
        TERRAIN_BASE,
        [
            ("VC", vc, ""),
            ("WP", wp, ""),
            ("Cam", cam, ""),
            ("StateTex", state, ""),
            ("OverlayTex", overlay, ""),
            ("OX", ox, ""),
            ("OY", oy, ""),
            ("Size", size, ""),
            ("ShowThreat", threat, ""),
            ("ShowSectors", sectors, ""),
        ],
        F3,
        -400,
        0,
    )
    glow_mpc = fire_glow(m, -1200, 650)
    glow = custom(
        m,
        "Burning glow",
        TERRAIN_GLOW,
        [
            ("WP", wp, ""),
            ("StateTex", state, ""),
            ("OX", ox, ""),
            ("OY", oy, ""),
            ("Size", size, ""),
            ("Time", time, ""),
            ("Scale", scale, ""),
            ("Glow", glow_mpc, ""),
        ],
        F3,
        -400,
        300,
    )
    rough = custom(
        m, "Water is smooth", "return lerp(0.92, 0.06, saturate(VA));", [("VA", vc, "A")], F1, -400, 500
    )
    spec = custom(
        m,
        "Specular",
        TERRAIN_SPECULAR,
        [("WP", wp, ""), ("StateTex", state, ""), ("OX", ox, ""), ("OY", oy, ""), ("Size", size, "")],
        F1,
        -400,
        650,
    )
    out(m, base, unreal.MaterialProperty.MP_BASE_COLOR)
    out(m, glow, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    out(m, rough, unreal.MaterialProperty.MP_ROUGHNESS)
    out(m, spec, unreal.MaterialProperty.MP_SPECULAR)
    finish(m)


FOLIAGE_BASE = r"""
float3 c = pow(saturate(VC), 2.2) * Tint;
float burnt = saturate(Burn - 1.0);
float burning = saturate(Burn) * (1.0 - burnt);
c = lerp(c, c * float3(0.25, 0.12, 0.06), burning);
return lerp(c, float3(0.02, 0.018, 0.016), burnt);
"""

FOLIAGE_GLOW = r"""
float burning = saturate(Burn) * (1.0 - saturate(Burn - 1.0));
float flick = 0.6 + 0.4 * sin(Time * 9.0 + Rand * 60.0);
return float3(1.0, 0.32, 0.05) * burning * flick * Scale * Glow * 0.6;
"""


def build_foliage():
    m = new_material("M_Foliage")
    m.set_editor_property("two_sided", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    vc = node(m, unreal.MaterialExpressionVertexColor, -900, 0)
    burn = node(m, unreal.MaterialExpressionPerInstanceCustomData, -900, 150, data_index=0)
    tint = node(m, unreal.MaterialExpressionPerInstanceCustomData, -900, 250, data_index=1)
    rand = node(m, unreal.MaterialExpressionPerInstanceRandom, -900, 350)
    time = node(m, unreal.MaterialExpressionTime, -900, 450)
    scale = scalar(m, "EmissiveScale", 25.0, -900, 550)
    base = custom(
        m, "Plant colour", FOLIAGE_BASE, [("VC", vc, ""), ("Burn", burn, ""), ("Tint", tint, "")], F3, -400, 0
    )
    glow = custom(
        m,
        "Burning plant",
        FOLIAGE_GLOW,
        [
            ("Burn", burn, ""),
            ("Rand", rand, ""),
            ("Time", time, ""),
            ("Scale", scale, ""),
            ("Glow", fire_glow(m, -900, 650), ""),
        ],
        F3,
        -400,
        300,
    )
    out(m, base, unreal.MaterialProperty.MP_BASE_COLOR)
    out(m, glow, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    out(
        m, node(m, unreal.MaterialExpressionConstant, -400, 500, r=0.85), unreal.MaterialProperty.MP_ROUGHNESS
    )
    finish(m)


FLAME = r"""
float t = Time * (2.2 + Rand);
float h = 1.0 - UV.y;                                    // 0 at the base, 1 at the tip
float wob = sin(UV.y * 9.0 - t * 6.0 + Rand * 20.0) * 0.07 * (1.0 - UV.y);
float x = (UV.x - 0.5 + wob) * 2.0;
float width = (1.0 - h) * (0.75 + 0.25 * sin(t * 3.0 + Rand * 10.0));
float shape = saturate(1.0 - abs(x) / max(width, 0.05));
shape *= saturate((1.0 - h) * 1.3) * saturate(h * 12.0 + 0.3);
float n = sin(UV.y * 23.0 - t * 11.0 + UV.x * 7.0) * 0.5 + 0.5;
shape *= 0.6 + 0.4 * n;
float3 core = lerp(float3(1.0, 0.85, 0.45), float3(1.0, 0.25, 0.03), saturate(h * 1.4));
return core * shape * shape * Intensity * Scale * Glow;
"""


def build_flame():
    m = new_material("M_Flame")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    time = node(m, unreal.MaterialExpressionTime, -900, 120)
    rand = node(m, unreal.MaterialExpressionPerInstanceRandom, -900, 240)
    intensity = node(m, unreal.MaterialExpressionPerInstanceCustomData, -900, 360, data_index=0)
    scale = scalar(m, "FlameScale", 60.0, -900, 480)
    flame = custom(
        m,
        "Flame",
        FLAME,
        [
            ("UV", uv, ""),
            ("Time", time, ""),
            ("Rand", rand, ""),
            ("Intensity", intensity, ""),
            ("Scale", scale, ""),
            ("Glow", fire_glow(m, -900, 600), ""),
        ],
        F3,
        -400,
        0,
    )
    out(m, flame, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(m)


SMOKE_OPACITY = r"""
float2 d = UV - 0.5;
float r = length(d) * 2.0;
float n = sin(UV.x * 13.0 + Rand * 7.0) * sin(UV.y * 11.0 - Rand * 5.0) * 0.5 + 0.5;
float m = saturate(1.0 - r);
return m * m * (0.55 + 0.45 * n) * Opacity * 0.55;
"""


def build_smoke():
    m = new_material("M_Smoke")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    rand = node(m, unreal.MaterialExpressionPerInstanceRandom, -900, 120)
    opacity = node(m, unreal.MaterialExpressionPerInstanceCustomData, -900, 240, data_index=0)
    light = node(m, unreal.MaterialExpressionPerInstanceCustomData, -900, 360, data_index=1)
    colour = custom(
        m,
        "Smoke colour",
        "return lerp(float3(0.06, 0.055, 0.05), float3(0.42, 0.40, 0.37), saturate(Light));",
        [("Light", light, "")],
        F3,
        -400,
        0,
    )
    alpha = custom(
        m,
        "Smoke opacity",
        SMOKE_OPACITY,
        [("UV", uv, ""), ("Rand", rand, ""), ("Opacity", opacity, "")],
        F1,
        -400,
        200,
    )
    out(m, colour, unreal.MaterialProperty.MP_BASE_COLOR)
    out(m, alpha, unreal.MaterialProperty.MP_OPACITY)
    finish(m)


def build_unit():
    m = new_material("M_Unit")
    m.set_editor_property("two_sided", True)
    vc = node(m, unreal.MaterialExpressionVertexColor, -700, 0)
    base = custom(m, "sRGB vertex colour", "return pow(saturate(VC), 2.2);", [("VC", vc, "")], F3, -400, 0)
    out(m, base, unreal.MaterialProperty.MP_BASE_COLOR)
    out(
        m, node(m, unreal.MaterialExpressionConstant, -400, 200, r=0.45), unreal.MaterialProperty.MP_ROUGHNESS
    )
    out(m, node(m, unreal.MaterialExpressionConstant, -400, 300, r=0.15), unreal.MaterialProperty.MP_METALLIC)
    finish(m)


def build_water_drop():
    m = new_material("M_WaterDrop")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    uv = node(m, unreal.MaterialExpressionTextureCoordinate, -900, 0)
    time = node(m, unreal.MaterialExpressionTime, -900, 120)
    opacity = scalar(m, "Opacity", 0.6, -900, 240)
    colour = node(
        m, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(1.6, 1.9, 2.2, 1.0)
    )
    alpha = custom(
        m,
        "Water streaks",
        "return Opacity * (0.55 + 0.45 * sin(UV.x * 60.0 + Time * 20.0));",
        [("UV", uv, ""), ("Time", time, ""), ("Opacity", opacity, "")],
        F1,
        -400,
        200,
    )
    out(m, colour, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    out(m, alpha, unreal.MaterialProperty.MP_OPACITY)
    finish(m)


def build_marker():
    m = new_material("M_Marker")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    colour = node(
        m,
        unreal.MaterialExpressionVectorParameter,
        -700,
        0,
        parameter_name="Color",
        default_value=unreal.LinearColor(1.0, 0.8, 0.2, 1.0),
    )
    glow = custom(m, "Marker glow", "return C * 6.0;", [("C", colour, "")], F3, -400, 0)
    out(m, glow, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    finish(m)


# ------------------------------------------------------------------------------------ level


def build_level():
    """The simulator level: the template's sky (atmosphere, clouds, stars) with our game mode."""
    # Open the level the normal way (never duplicate_asset + load: the in-memory copy trips the editor's
    # world-leak check). First run: open the template and "Save Map As" L_Wildfire.
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    first_run = not EAL.does_asset_exist(LEVEL)
    les.load_level(TEMPLATE_LEVEL if first_run else LEVEL)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    settings = world.get_world_settings()
    settings.set_editor_property(
        "default_game_mode", unreal.load_class(None, "/Script/Wildfire.WildfireGameMode")
    )
    # Helibases and dip sites sit up to 25 km away: no world-bounds kill (GeoReferencing advice).
    settings.set_editor_property("enable_world_bounds_checks", False)

    # The template's floor plane would cut through the terrain; everything else (SunSky, fog, star sphere,
    # post-process volume, GeoReferencing) stays and the sky component drives SunSky's lights at run time.
    actor_subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for actor in actor_subsystem.get_all_level_actors():
        if actor.get_actor_label() == "Floor":
            actor_subsystem.destroy_actor(actor)
    actors = actor_subsystem.get_all_level_actors()
    for actor in actors:
        unreal.log(f"level actor: {actor.get_actor_label()} ({actor.get_class().get_name()})")
    if first_run:
        unreal.EditorLoadingAndSavingUtils.save_map(world, LEVEL)
    else:
        les.save_current_level()
    unreal.log(f"built {LEVEL} with {len(actors)} actors")


def point_config_at_level():
    """Make L_Wildfire the editor and game start-up map."""
    ini = os.path.join(unreal.Paths.project_config_dir(), "DefaultEngine.ini")
    with open(ini, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r"^EditorStartupMap=.*$", f"EditorStartupMap={LEVEL}", text, flags=re.M)
    text = re.sub(r"^GameDefaultMap=.*$", f"GameDefaultMap={LEVEL}", text, flags=re.M)
    with open(ini, "w", encoding="utf-8") as f:
        f.write(text)
    unreal.log("DefaultEngine.ini now starts on L_Wildfire")


def main():
    build_parameter_collection()
    for build in (
        build_terrain,
        build_foliage,
        build_flame,
        build_smoke,
        build_unit,
        build_water_drop,
        build_marker,
    ):
        build()
    build_level()
    point_config_at_level()
    unreal.log("WILDFIRE ASSETS BUILT")


main()
if "-unattended" in unreal.SystemLibrary.get_command_line().lower():
    unreal.SystemLibrary.quit_editor()
