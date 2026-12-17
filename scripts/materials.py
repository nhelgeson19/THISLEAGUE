"""Material library. Phase 2: simple placeholder shaders (upgraded in phase 3)."""
import bpy


def _principled(name, color, rough=0.5, metal=0.0):
    m = bpy.data.materials.new(name)
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    return m


def _glass(name):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    glass = nt.nodes.new("ShaderNodeBsdfGlass")
    glass.inputs["Color"].default_value = (0.96, 0.98, 0.97, 1)
    glass.inputs["IOR"].default_value = 1.45
    glass.inputs["Roughness"].default_value = 0.0
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    lp = nt.nodes.new("ShaderNodeLightPath")
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
    nt.links.new(lp.outputs["Is Diffuse Ray"], mx.inputs[1])
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(mx.outputs[0], mix.inputs["Fac"])
    nt.links.new(glass.outputs[0], mix.inputs[1])
    nt.links.new(transp.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    return m


def build_all():
    return {
        "plaster": _principled("Plaster", (0.80, 0.78, 0.74), 0.9),
        "ceiling": _principled("Ceiling", (0.82, 0.81, 0.78), 0.95),
        "concrete_floor": _principled("ConcreteFloor", (0.42, 0.41, 0.39), 0.3),
        "roof_membrane": _principled("RoofMembrane", (0.35, 0.35, 0.34), 0.8),
        "soffit": _principled("Soffit", (0.55, 0.40, 0.26), 0.6),
        "fascia": _principled("Fascia", (0.10, 0.08, 0.065), 0.4, 0.8),
        "bronze": _principled("Bronze", (0.10, 0.08, 0.065), 0.35, 0.85),
        "glass": _glass("Glass"),
        "oak": _principled("Oak", (0.58, 0.43, 0.28), 0.45),
        "oak_exterior": _principled("OakExterior", (0.50, 0.38, 0.26), 0.6),
        "ground": _principled("Ground", (0.30, 0.28, 0.22), 0.95),
        "gravel": _principled("Gravel", (0.62, 0.58, 0.51), 0.9),
        "paver": _principled("Paver", (0.55, 0.54, 0.51), 0.75),
    }
