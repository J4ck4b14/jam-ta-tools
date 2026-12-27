"""Real Blender integration tests. Run in background on generated fixtures only."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import bpy

ROOT = Path(__file__).resolve().parents[2]
# JAM_BLENDER_PACKAGE can point at an extracted distribution, not just source.
sys.path.insert(0, os.environ.get("JAM_BLENDER_PACKAGE", str(ROOT / "Blender")))
import ta_tools as ta
from jam_ta_core import write_report_json, write_export_sidecar

ta.register()


def clear_scene():
    if bpy.context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.ta_profile_id = "GENERIC_GAME"
    bpy.context.scene.ee_count_modifiers = False
    bpy.context.scene.ee_auto_poly_prefix = False
    bpy.context.scene.ee_validate_export = True
    bpy.context.scene.ee_block_export = True
    bpy.context.scene.ee_write_sidecar = True
    bpy.context.scene.ee_overwrite_existing = False
    bpy.context.scene.ee_batch_export = False


def cube(name):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj = bpy.context.object
    obj.name = name
    return obj


def report(obj):
    return ta.ta_asset_doctor_analyze_object(bpy.context, obj)


class AssetDoctor(unittest.TestCase):
    def setUp(self):
        clear_scene()

    def test_clean_cube_has_known_geometry(self):
        obj = cube("SM_Clean")
        result = report(obj)
        self.assertEqual(result.status, "CLEAN")
        self.assertEqual(result.metrics["model_vertices"], 8)
        self.assertEqual(result.metrics["triangles"], 12)
        self.assertEqual(result.metrics["uv_channels"], 1)

    def test_negative_scale_and_missing_uv_fail(self):
        obj = cube("SM_Broken")
        obj.scale.x = -1
        obj.data.uv_layers.remove(obj.data.uv_layers.active)
        result = report(obj)
        errors = {i.rule_id for i in result.issues if i.is_blocking}
        self.assertTrue({"transform.negative_scale", "uv.missing"} <= errors)

    def test_missing_texture_serializes_real_issue(self):
        obj = cube("SM_MissingTexture")
        material = bpy.data.materials.new("M_Missing")
        material.use_nodes = True
        node = material.node_tree.nodes.new("ShaderNodeTexImage")
        image = bpy.data.images.new("Missing_BaseColor", width=16, height=16)
        image.source = "FILE"
        image.filepath = "/JAM_fixture/nonexistent_BaseColor.png"
        node.image = image
        material.node_tree.links.new(node.outputs["Color"], material.node_tree.nodes.get("Principled BSDF").inputs["Base Color"])
        obj.data.materials.append(material)
        result = report(obj)
        self.assertIn("texture.missing_source", {i.rule_id for i in result.issues})
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / "report.json")
            write_report_json(filename, [result])
            data = json.loads(Path(filename).read_text())
            self.assertEqual(data["error_count"], result.error_count)
            self.assertIn("texture.missing_source", {i["rule_id"] for i in data["assets"][0]["issues"]})

    def test_scene_audit_leaves_selection(self):
        first = cube("SM_First")
        first.scale.x = -1
        second = cube("SM_Second")
        selected = {o.name for o in bpy.context.selected_objects}
        results = ta.ta_analyze_scene(bpy.context)
        self.assertEqual([r.object_name for r in results], [first.name, second.name])
        self.assertEqual({o.name for o in bpy.context.selected_objects}, selected)
        self.assertEqual(bpy.context.object, second)

    def test_scale_fix_preserves_world_geometry_and_selection(self):
        obj = cube("SM_Scaled")
        obj.scale = (2, 3, 4)
        other = cube("SM_Other")
        bpy.context.view_layer.update()
        before = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
        issue = next(i for i in report(obj).issues if i.rule_id == "transform.non_unit_scale")
        self.assertTrue(ta.ta_apply_safe_issue_fix(bpy.context, report(obj), issue))
        bpy.context.view_layer.update()
        self.assertEqual(tuple(obj.scale), (1, 1, 1))
        self.assertEqual([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices], before)
        self.assertEqual(bpy.context.object, other)
        self.assertNotIn("transform.non_unit_scale", {i.rule_id for i in report(obj).issues})

    def test_scale_fix_refuses_shared_mesh_and_modifier(self):
        obj = cube("SM_Shared")
        duplicate = obj.copy()
        bpy.context.collection.objects.link(duplicate)
        obj.scale.x = 2
        self.assertFalse(ta.ta_can_apply_scale_safely(obj))
        bpy.data.objects.remove(duplicate, do_unlink=True)
        obj.modifiers.new("Bevel", "BEVEL")
        self.assertFalse(ta.ta_can_apply_scale_safely(obj))

    def test_fbx_export_import_and_sidecar(self):
        obj = cube("SM_RoundTrip")
        result = report(obj)
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / "SM_RoundTrip.fbx")
            ta.ta_export_selected_file(filename, "GENERIC_FBX")
            sidecar = write_export_sidecar(filename, [result], "Blender", "GENERIC_GAME")
            data = json.loads(Path(sidecar).read_text())
            bpy.data.objects.remove(obj, do_unlink=True)
            self.assertIn("FINISHED", bpy.ops.import_scene.fbx(filepath=filename))
            meshes = [o for o in bpy.context.selected_objects if o.type == "MESH"]
            self.assertEqual(len(meshes), 1)
            meshes[0].data.calc_loop_triangles()
            self.assertEqual(len(meshes[0].data.loop_triangles), data["assets"][0]["metrics"]["triangles"])
            self.assertEqual(len(meshes[0].data.uv_layers), data["assets"][0]["metrics"]["uv_channels"])

    def test_batch_export_restores_matrices_and_selection(self):
        first = cube("SM_First")
        first.location = (3, 2, 1)
        second = cube("SM_Second")
        second.location = (-1, 5, 2)
        first.select_set(True)
        bpy.context.view_layer.update()
        scene = bpy.context.scene
        scene.ee_batch_export = True
        scene.ee_move_to_origin = True
        scene.ta_export_profile = "GENERIC_FBX"
        original = {o.name: o.matrix_world.copy() for o in (first, second)}
        with tempfile.TemporaryDirectory() as folder:
            scene.ee_export_path = folder
            self.assertIn("FINISHED", bpy.ops.ta.export_selected())
            bpy.context.view_layer.update()
            self.assertEqual({o.name for o in bpy.context.selected_objects}, set(original))
            self.assertEqual(bpy.context.object, second)
            for obj in (first, second):
                self.assertEqual(obj.matrix_world, original[obj.name])
                self.assertTrue((Path(folder) / (obj.name + ".fbx")).stat().st_size)
                self.assertTrue((Path(folder) / (obj.name + ".jammeta.json")).is_file())

    def test_texel_density_and_overlap_on_known_quads(self):
        mesh = bpy.data.meshes.new("TwoQuads")
        mesh.from_pydata([(0,0,0),(1,0,0),(1,1,0),(0,1,0),
                          (2,0,0),(3,0,0),(3,1,0),(2,1,0)], [], [(0,1,2,3),(4,5,6,7)])
        mesh.update()
        uv = mesh.uv_layers.new(name="UV0")
        for face in mesh.polygons:
            for loop, coord in zip(face.loop_indices, [(0,0),(1,0),(1,1),(0,1)]):
                uv.data[loop].uv = coord
        obj = bpy.data.objects.new("SM_Quads", mesh)
        bpy.context.collection.objects.link(obj)
        bpy.context.scene.ta_td_texture_size = 1024
        bpy.context.scene.unit_settings.scale_length = 1.0
        bpy.context.scene.ta_profile_id = "STRICT_01_STATIC"
        bpy.context.view_layer.update()
        result = report(obj)
        self.assertAlmostEqual(result.metrics["texel_density_px_per_m"], 1024.0)
        self.assertEqual(result.metrics["uv_overlap_faces"], 2)
        self.assertIn("uv.overlap", {i.rule_id for i in result.issues if i.is_blocking})

    def test_modular_grid_distinguishes_size_from_position(self):
        obj = cube("SM_Module")
        bpy.context.scene.unit_settings.scale_length = 1.0
        obj.location = (0.75, 0.5, 0.5)
        bpy.context.view_layer.update()
        result = ta.ta_modular_analysis_for_object(bpy.context, obj, 100, 0.1, True)
        self.assertTrue(result["dimensions_on_grid"])
        self.assertFalse(result["position_on_grid"])
        self.assertEqual(result["position_error_axes"], ["X"])

    def test_asset_set_tracks_roles_and_bad_lod(self):
        render = cube("SM_Crate")
        lod = cube("SM_Crate_LOD1")
        ta.ta_set_asset_membership(render, "SM_Crate")
        ta.ta_set_asset_membership(lod, "SM_Crate")
        result = ta.ta_build_asset_set_analysis(bpy.context, "SM_Crate")
        self.assertEqual(result["metrics"]["lod_count"], 2)
        self.assertIn("asset_set.lod_not_reduced", {i.rule_id for i in result["issues"]})
        self.assertEqual(ta.ta_collision_quality(render), (True, True))

    def test_batch_duplicate_prefix_is_blocked_before_writes(self):
        a = cube("Crate")
        b = cube("LP_Crate")
        a.select_set(True)
        scene = bpy.context.scene
        scene.ee_batch_export = True
        scene.ee_auto_poly_prefix = True
        scene.ee_lp_prefix = "LP"
        scene.ee_hp_prefix = "HP"
        scene.ee_poly_budget = 10000
        scene.ee_overwrite_existing = True
        scene.ta_export_profile = "GENERIC_FBX"
        with tempfile.TemporaryDirectory() as folder:
            scene.ee_export_path = folder
            try:
                self.assertIn("CANCELLED", bpy.ops.ta.export_selected())
            except RuntimeError as exc:
                self.assertIn("Duplicate target", str(exc))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_invalid_asset_blocks_export(self):
        obj = cube("SM_Invalid")
        obj.scale.x = -1
        scene = bpy.context.scene
        scene.ta_export_profile = "GENERIC_FBX"
        with tempfile.TemporaryDirectory() as folder:
            scene.ee_export_path = folder
            try:
                self.assertIn("CANCELLED", bpy.ops.ta.export_selected())
            except RuntimeError as exc:
                self.assertIn("Export blocked by Asset Doctor", str(exc))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_existing_export_is_not_replaced(self):
        obj = cube("SM_Protected")
        scene = bpy.context.scene
        scene.ta_export_profile = "GENERIC_FBX"
        with tempfile.TemporaryDirectory() as folder:
            scene.ee_export_path = folder
            target = Path(folder) / (obj.name + ".fbx")
            target.write_bytes(b"sentinel")
            # Blender operators with an ERROR report raise RuntimeError in Python.
            try:
                outcome = bpy.ops.ta.export_selected()
                self.assertIn("CANCELLED", outcome)
            except RuntimeError as exc:
                self.assertIn("exists", str(exc).lower())
            self.assertEqual(target.read_bytes(), b"sentinel")

    def test_obj_glb_roundtrip(self):
        cube("SM_Interchange")
        with tempfile.TemporaryDirectory() as folder:
            for preset, suffix in (("GENERIC_OBJ", "obj"), ("GENERIC_GLTF", "glb")):
                with self.subTest(preset=preset):
                    filename = Path(folder) / ("asset." + suffix)
                    ta.ta_export_selected_file(str(filename), preset)
                    self.assertGreater(filename.stat().st_size, 0)
                    # Verify importability and explicit geometry, not only file extension.
                    clear_scene()
                    importer = {"obj": bpy.ops.wm.obj_import, "glb": bpy.ops.import_scene.gltf}[suffix]
                    self.assertIn("FINISHED", importer(filepath=str(filename)))
                    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
                    self.assertEqual(len(meshes), 1)
                    meshes[0].data.calc_loop_triangles()
                    self.assertEqual(len(meshes[0].data.loop_triangles), 12)
                    ta.ta_select_only(bpy.context, meshes, meshes[0])


    def test_usd_if_available(self):
        cube("SM_USD")
        with tempfile.TemporaryDirectory() as folder:
            filename = Path(folder) / "asset.usd"
            if not ta.ta_operator_available(bpy.ops.wm.usd_export):
                with self.assertRaisesRegex(RuntimeError, "USD exporter is unavailable"):
                    ta.ta_export_selected_file(str(filename), "GENERIC_USD")
                self.assertFalse(filename.exists())
                self.skipTest("USD roundtrip unavailable in this Blender build; rejection checked")
            ta.ta_export_selected_file(str(filename), "GENERIC_USD")
            clear_scene()
            self.assertIn("FINISHED", bpy.ops.wm.usd_import(filepath=str(filename)))
            meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
            self.assertEqual(len(meshes), 1)
            meshes[0].data.calc_loop_triangles()
            self.assertEqual(len(meshes[0].data.loop_triangles), 12)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(AssetDoctor)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    ta.unregister()
    if not result.wasSuccessful():
        raise RuntimeError("Blender integration suite failed")
