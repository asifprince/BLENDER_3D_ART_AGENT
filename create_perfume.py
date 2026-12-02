import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


OUTPUT = Path(__file__).resolve().parent
SERIF = Path(r"C:\Windows\Fonts\times.ttf")
SANS = Path(r"C:\Windows\Fonts\segoeui.ttf")


def surface(name, color, roughness=0.3, metallic=0.0):
    material = bpy.data.materials.new(name)
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    return material


def dielectric(name, color, ior, absorption_color, density):
    material = surface(name, color, roughness=0.035)
    nodes = material.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["IOR"].default_value = ior
    shader.inputs["Transmission Weight"].default_value = 1.0
    absorption = nodes.new("ShaderNodeVolumeAbsorption")
    absorption.inputs["Color"].default_value = (*absorption_color, 1.0)
    absorption.inputs["Density"].default_value = density
    output = nodes.get("Material Output")
    material.node_tree.links.new(absorption.outputs["Volume"], output.inputs["Volume"])
    return material


def microtexture(material, scale, strength, distance):
    nodes = material.node_tree.nodes
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 2.0
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    links = material.node_tree.links
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], nodes.get("Principled BSDF").inputs["Normal"])


def rounded_outline(width, depth, radius, segments=16):
    points = []
    corners = (
        (width / 2 - radius, depth / 2 - radius, 0),
        (-width / 2 + radius, depth / 2 - radius, 90),
        (-width / 2 + radius, -depth / 2 + radius, 180),
        (width / 2 - radius, -depth / 2 + radius, 270),
    )
    for x, y, start in corners:
        for step in range(segments + 1):
            angle = math.radians(start + step * 90 / segments)
            points.append((x + radius * math.cos(angle), y + radius * math.sin(angle)))
    return points


def profile_mesh(name, profile, material):
    vertices = []
    for z, width, depth, radius in profile:
        vertices.extend((x, y, z) for x, y in rounded_outline(width, depth, radius))
    count = len(rounded_outline(*profile[0][1:]))
    faces = []
    for ring in range(len(profile) - 1):
        for index in range(count):
            following = (index + 1) % count
            faces.append(
                (
                    ring * count + index,
                    ring * count + following,
                    (ring + 1) * count + following,
                    (ring + 1) * count + index,
                )
            )
    faces.append(tuple(reversed(range(count))))
    faces.append(tuple((len(profile) - 1) * count + index for index in range(count)))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    for polygon in mesh.polygons[:-2]:
        polygon.use_smooth = True
    return obj


def rounded_box(name, location, dimensions, bevel, material):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    modifier = obj.modifiers.new("Precision rounded edges", "BEVEL")
    modifier.width = bevel
    modifier.segments = 8
    normals = obj.modifiers.new("Weighted surface normals", "WEIGHTED_NORMAL")
    normals.keep_sharp = True
    obj.data.materials.append(material)
    return obj


def lettering(name, body, location, size, material, font, front=True):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.font = font
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = 0.0005
    curve.bevel_depth = 0.00015
    curve.bevel_resolution = 2
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    if front:
        obj.rotation_euler.x = math.pi / 2
    obj.data.materials.append(material)
    return obj


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def softbox(name, location, target, energy, width, height, color):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = energy
    light.shape = "RECTANGLE"
    light.size = width
    light.size_y = height
    light.color = color
    obj = bpy.data.objects.new(name, light)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    aim(obj, target)
    return obj


def create_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 6
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.028
    scene.cycles.adaptive_min_samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 16
    scene.cycles.transmission_bounces = 12
    scene.cycles.glossy_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.transparent_max_bounces = 12
    scene.cycles.seed = 17
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 1500
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 30
    scene.render.film_transparent = False
    scene.render.filepath = str(OUTPUT / "perfume_studio.png")
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.1
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.04

    world = bpy.data.worlds.new("Warm neutral studio environment")
    world.use_nodes = True
    world.node_tree.nodes.get("Background").inputs["Color"].default_value = (
        0.68, 0.61, 0.52, 1.0
    )
    world.node_tree.nodes.get("Background").inputs["Strength"].default_value = 0.22
    scene.world = world

    glass = dielectric(
        "Optical bottle glass - IOR 1.46",
        (0.99, 0.997, 1.0), 1.46, (0.78, 0.92, 0.88), 0.055,
    )
    perfume = dielectric(
        "Amber perfume - dielectric with volumetric absorption",
        (1.0, 0.95, 0.78), 1.335, (0.97, 0.64, 0.18), 0.95,
    )
    gold = surface("Satin champagne gold", (0.68, 0.43, 0.17), 0.23, 0.92)
    dark = surface("Obsidian satin cap", (0.012, 0.014, 0.016), 0.25, 0.18)
    dark.node_tree.nodes.get("Principled BSDF").inputs["Coat Weight"].default_value = 0.2
    microtexture(dark, 210, 0.1, 0.007)
    paper = surface("Warm ivory cotton label", (0.82, 0.76, 0.64), 0.65)
    microtexture(paper, 240, 0.11, 0.003)
    ink = surface("Deep umber letterpress ink", (0.055, 0.035, 0.018), 0.48)
    studio = surface("Warm greige seamless backdrop", (0.43, 0.36, 0.29), 0.78)
    stone = surface("Ivory limestone display plinth", (0.57, 0.49, 0.39), 0.52)
    microtexture(stone, 125, 0.08, 0.006)

    profile_mesh(
        "Bottle - watertight glass shell with inner cavity and thick base",
        [
            (0.12, 2.24, 1.18, 0.22),
            (0.16, 2.38, 1.30, 0.24),
            (0.24, 2.46, 1.36, 0.25),
            (0.34, 2.46, 1.36, 0.25),
            (2.60, 2.46, 1.36, 0.25),
            (2.72, 2.43, 1.34, 0.25),
            (2.86, 2.25, 1.25, 0.26),
            (3.00, 1.78, 1.03, 0.27),
            (3.10, 1.03, 0.74, 0.28),
            (3.16, 0.68, 0.62, 0.28),
            (3.31, 0.66, 0.60, 0.28),
            (3.31, 0.46, 0.40, 0.19),
            (3.17, 0.46, 0.40, 0.19),
            (3.08, 0.86, 0.53, 0.20),
            (2.98, 1.60, 0.80, 0.21),
            (2.83, 2.05, 1.04, 0.21),
            (2.68, 2.22, 1.12, 0.20),
            (0.43, 2.22, 1.12, 0.20),
            (0.32, 2.13, 1.04, 0.20),
        ],
        glass,
    )
    profile_mesh(
        "Perfume fill - amber liquid with curved edge meniscus",
        [
            (0.335, 2.10, 1.01, 0.19),
            (0.44, 2.19, 1.09, 0.20),
            (2.31, 2.19, 1.09, 0.20),
            (2.295, 2.15, 1.05, 0.19),
        ],
        perfume,
    )
    tube = dielectric(
        "Transparent dip tube", (0.98, 0.99, 1.0), 1.46, (1.0, 1.0, 1.0), 0.0
    )
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48, radius=0.028, depth=2.70, location=(0.0, 0.08, 1.78)
    )
    bpy.context.object.name = "Sprayer dip tube"
    bpy.context.object.data.materials.append(tube)

    rounded_box("Gold neck collar", (0, 0, 3.30), (1.15, 0.98, 0.13), 0.045, gold)
    rounded_box("Obsidian rounded cap", (0, 0, 3.68), (1.20, 1.02, 0.66), 0.11, dark)
    rounded_box("Cap gold reveal", (0, 0, 3.367), (1.204, 1.024, 0.025), 0.011, gold)
    rounded_box("Ivory front label", (0, -0.690, 1.64), (1.46, 0.022, 1.36), 0.035, paper)

    serif = bpy.data.fonts.load(str(SERIF))
    sans = bpy.data.fonts.load(str(SANS))
    front = -0.704
    lettering("Brand - AUREL", "A U R E L", (0, front, 2.10), 0.186, ink, serif)
    lettering(
        "Atelier signature", "ATELIER DE PARFUM", (0, front, 1.91), 0.061, ink, sans
    )
    lettering("Fragrance number", "N O .  0 1", (0, front, 1.65), 0.118, ink, serif)
    lettering("Fragrance notes", "AMBRE & IRIS", (0, front, 1.44), 0.080, ink, sans)
    lettering("Concentration", "EAU DE PARFUM", (0, front, 1.22), 0.064, ink, sans)
    lettering("Bottle volume", "50 ML / 1.7 FL. OZ.", (0, front, 1.08), 0.054, ink, sans)
    lettering("Cap monogram", "A", (0, 0, 4.012), 0.26, gold, serif, front=False)
    for z in (1.80, 1.33):
        rounded_box("Fine gold label rule", (0, -0.705, z), (0.91, 0.002, 0.004), 0.0, gold)

    border = bpy.data.curves.new("Fine champagne-gold label border", "CURVE")
    border.dimensions = "3D"
    border.bevel_depth = 0.0028
    border.bevel_resolution = 3
    points = rounded_outline(1.37, 1.27, 0.027)
    spline = border.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, (x, z) in zip(spline.points, points):
        point.co = (x, -0.704, 1.64 + z, 1.0)
    spline.use_cyclic_u = True
    border_obj = bpy.data.objects.new("Fine champagne-gold label border", border)
    bpy.context.collection.objects.link(border_obj)
    border_obj.data.materials.append(gold)

    sweep_profile = [(-25.0, -0.012), (4.0, -0.012)]
    for step in range(1, 65):
        angle = -math.pi / 2 + step * math.pi / 128
        sweep_profile.append((4 + 4 * math.cos(angle), 3.988 + 4 * math.sin(angle)))
    sweep_profile.append((8.0, 16.0))
    sweep_vertices = [
        (x, y, z) for y, z in sweep_profile for x in (-30.0, 30.0)
    ]
    sweep_faces = [
        (2 * index, 2 * index + 1, 2 * index + 3, 2 * index + 2)
        for index in range(len(sweep_profile) - 1)
    ]
    sweep_mesh = bpy.data.meshes.new("Continuous curved cyclorama")
    sweep_mesh.from_pydata(sweep_vertices, [], sweep_faces)
    sweep_mesh.update()
    sweep = bpy.data.objects.new("Seamless studio sweep", sweep_mesh)
    bpy.context.collection.objects.link(sweep)
    sweep.data.materials.append(studio)
    for polygon in sweep_mesh.polygons:
        polygon.use_smooth = True
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=192, radius=1.88, depth=0.12, location=(0, 0, 0.05)
    )
    plinth = bpy.context.object
    plinth.name = "Low limestone display plinth"
    plinth.data.materials.append(stone)
    bevel = plinth.modifiers.new("Soft stone edge", "BEVEL")
    bevel.width = 0.035
    bevel.segments = 6
    plinth.modifiers.new("Weighted stone normals", "WEIGHTED_NORMAL")

    softbox(
        "Key - large warm left softbox", (-3.8, -4.0, 5.8), (0, 0, 1.8),
        750, 2.5, 4.7, (1.0, 0.91, 0.79),
    )
    softbox(
        "Rim - tall right strip reflection", (3.3, -1.8, 4.3), (0, 0, 2.0),
        500, 0.7, 4.4, (0.89, 0.94, 1.0),
    )
    softbox(
        "Rear diffusion - amber illumination", (-0.8, 3.2, 4.2), (0, 0, 1.7),
        1000, 3.0, 3.7, (1.0, 0.92, 0.80),
    )
    softbox(
        "Overhead softbox", (0.0, 0.5, 7.0), (0, 0, 0),
        400, 3.5, 3.5, (1.0, 0.97, 0.91),
    )
    softbox(
        "Front label fill", (0.5, -5.0, 3.5), (0, 0, 1.9),
        100, 3.0, 3.0, (1.0, 0.97, 0.93),
    )

    black = surface("Black studio flag", (0.003, 0.003, 0.003), 1.0)
    flag = rounded_box(
        "Negative fill - reflection definition", (3.0, 2.0, 2.7),
        (0.04, 2.0, 5.0), 0.0, black,
    )
    flag.visible_camera = False

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, -0.35, 1.95))
    focus = bpy.context.object
    focus.name = "Camera focus - bottle front"
    bpy.ops.object.camera_add(location=(4.0, -8.0, 4.25))
    camera = bpy.context.object
    camera.name = "Portrait product camera - 78 mm"
    aim(camera, (0, 0, 1.97))
    camera.data.lens = 78
    camera.data.sensor_width = 36
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.dof.use_dof = True
    camera.data.dof.focus_object = focus
    camera.data.dof.aperture_fstop = 8.0
    scene.camera = camera

    bpy.ops.object.select_all(action="DESELECT")
    bottle = bpy.data.objects["Bottle - watertight glass shell with inner cavity and thick base"]
    bottle.select_set(True)
    bpy.context.view_layer.objects.active = bottle
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                area.spaces.active.region_3d.view_perspective = "CAMERA"
    scene["design"] = "AUREL No. 01 - amber perfume, optical glass, obsidian cap, ivory studio"
    scene["render_notes"] = "Cycles CPU, 64 samples, adaptive sampling, denoising, packed fonts"
    bpy.ops.file.pack_all()
    bpy.context.preferences.filepaths.save_version = 0
    project = OUTPUT / "perfume_studio.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(project), compress=True, check_existing=False)
    print("PROJECT_SAVED=" + str(project), flush=True)
    print(
        "SCENE_FACTS=" + json.dumps(
            {
                "objects": len(scene.objects),
                "engine": scene.render.engine,
                "resolution": [scene.render.resolution_x, scene.render.resolution_y],
                "samples": scene.cycles.samples,
                "packed_fonts": [
                    font.name for font in bpy.data.fonts if font.packed_file is not None
                ],
            }
        ),
        flush=True,
    )
    return scene


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", type=Path)
    arguments = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    options = parser.parse_args(arguments)
    scene = create_scene()
    if options.preview is not None:
        scene.render.resolution_x = 480
        scene.render.resolution_y = 600
        scene.cycles.samples = 16
        scene.cycles.adaptive_min_samples = 8
        scene.cycles.adaptive_threshold = 0.045
        scene.render.filepath = str(options.preview)
        bpy.ops.render.render(write_still=True)
        print("PREVIEW_SAVED=" + str(options.preview), flush=True)


if __name__ == "__main__":
    main()
