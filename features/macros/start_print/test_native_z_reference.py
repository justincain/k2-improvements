#!/usr/bin/env python3
"""Render native START_PRINT/mesh branches without contacting a printer."""

import pathlib
import re
import shlex
import unittest
from unittest.mock import Mock

import jinja2

from k2_lcd_mesh import LCDMesh


HERE = pathlib.Path(__file__).resolve().parent
MIGRATION_ID = "prtouch-final-z-after-tilt-v1"


def macro_body(path, name):
    text = path.read_text(encoding="utf-8")
    section = text.split("[gcode_macro %s]" % name, 1)[1]
    section = re.split(r"^\[", section, maxsplit=1, flags=re.MULTILINE)[0]
    return section.split("gcode:", 1)[1]


def context(*, cartographer=False, existing_mesh=False, plate_aware=True):
    printer = {
        "gcode_macro _START_PRINT_VARS": {
            "carto_final_z_mode": "touch", "heat_soak": 0,
            "bed_mesh_soak": 0, "offset_petg": 0, "offset_default": 0,
        },
        "gcode_macro _M191_VARS": {"chamber_fan_margin": 2},
        "toolhead": {"homed_axes": "xyz"},
        "bed_mesh": {"profiles": {}},
        "configfile": {"settings": {"bed_mesh": {
            "adaptive_margin": 0, "mesh_min": [5, 5], "mesh_max": [345, 345],
        }}},
        "k2_prtouch_global_z": {},
        "k2_material_z_offset_editor": {},
    }
    if cartographer:
        printer["cartographer"] = {}
    if plate_aware:
        printer["gcode_macro _PLATE_AWARE_MESH"] = {}
    profile = ("high_temp_" if plate_aware else "") + "70.0c_30.0c"
    if existing_mesh:
        printer["bed_mesh"]["profiles"][profile] = {}
    return {
        "printer": printer,
        "params": {"BED_TEMP": "70", "CHAMBER_TEMP": "30",
                   "EXTRUDER_TEMP": "240", "MATERIAL": "PETG",
                   "SURFACE": "high_temp" if plate_aware else ""},
        "action_raise_error": lambda message: (_ for _ in ()).throw(
            AssertionError(message)),
    }


def render(body, ctx):
    env = jinja2.Environment(variable_start_string="{", variable_end_string="}")
    return [line.split("#", 1)[0].strip()
            for line in env.from_string(body).render(ctx).splitlines()
            if line.split("#", 1)[0].strip()]


def expand_mesh(commands, ctx):
    result = []
    for command in commands:
        parts = shlex.split(command)
        if parts[0] in ("MESH_IF_NEEDED", "_CREATE_MESH"):
            nested = dict(ctx, params=dict(part.split("=", 1) for part in parts[1:]))
            body = macro_body(HERE.parent / "bed_mesh" / "bed_mesh.cfg", parts[0])
            result.extend(expand_mesh(render(body, nested), nested))
        else:
            result.append(command)
    return result


class LCDMeshTests(unittest.TestCase):
    def setUp(self):
        self.ctx = context()
        self.ctx["params"].update(SURFACE="textured_pei", CHAMBER_TEMP="35")
        self.status = self.ctx["printer"]
        self.status["gcode_macro START_PRINT"] = {"prepare": 1}
        self.status["configfile"]["save_config_pending"] = False
        self.profile = "textured_pei_70.0c_35.0c"
        self.profiles = self.status["bed_mesh"]["profiles"]
        self.profiles.update({"default": {"points": [[0.1]]},
                              self.profile: {"points": [[-0.1]]}})
        self.stock_temp = Mock()
        self.stock_clear = Mock()
        self.commands = {"PRINT_TEMP_SET": self.stock_temp,
                         "PRINT_PREPARE_CLEAR": self.stock_clear}
        gcode = Mock()
        gcode.register_command.side_effect = self.register
        self.objects = {"gcode": gcode, "prtouch_v3": object(), "bed_mesh": Mock(),
                        "gcode_macro _PLATE_AWARE_MESH": object()}
        self.objects["bed_mesh"].get_status.return_value = self.status["bed_mesh"]
        config = Mock()
        config.get_printer.return_value.lookup_object.side_effect = self.objects.get
        self.helper = LCDMesh(config)

    def register(self, name, handler):
        if handler is None:
            return self.commands.pop(name, None)
        self.assertNotIn(name, self.commands)
        self.commands[name] = handler

    def prepare(self, bed=70):
        self.helper._ready()
        wait = Mock()
        wait.get_int.return_value = 1
        wait.get_float.return_value = bed
        self.commands["PRINT_TEMP_SET"](wait)
        self.stock_temp.assert_called_once_with(wait)

    def start(self):
        self.status["k2_lcd_mesh"] = self.helper.get_status(0)
        commands = render(macro_body(HERE / "start_print.cfg", "START_PRINT"), self.ctx)
        if "K2_LCD_MESH_CLEAR" in commands:
            self.commands["K2_LCD_MESH_CLEAR"](None)
        return expand_mesh(commands, self.ctx)

    def test_fresh_default_replaces_only_selected_profile_after_final_home(self):
        for existing in (True, False):
            with self.subTest(existing=existing):
                self.setUp()
                if not existing:
                    del self.profiles[self.profile]
                self.prepare()
                # A successful re-probe can return precisely the same points.
                self.profiles["default"] = {"points": [[0.1]]}
                commands = self.start()
                home = max(i for i, cmd in enumerate(commands) if cmd == "G28 Z")
                self.assertEqual(commands[home+1], "BED_MESH_CLEAR")
                self.assertLess(home, commands.index("BED_MESH_PROFILE LOAD=default"))
                save = commands.index("_K2_SAVE_LCD_MESH PROFILE=" + self.profile)
                self.assertLess(commands.index("BED_MESH_PROFILE LOAD=default"), save)
                self.assertLess(save, commands.index("BED_MESH_PROFILE LOAD=" + self.profile))
                self.assertFalse(any(cmd.startswith(("BED_MESH_CALIBRATE", "M221",
                                                      "SET_PRESSURE_ADVANCE")) for cmd in commands))
                self.assertNotIn("_K2_SAVE_LCD_MESH PROFILE=" + self.profile, self.start())

    def test_save_requires_loaded_default_and_persists_without_restart(self):
        body = macro_body(HERE / "start_print.cfg", "_K2_SAVE_LCD_MESH")
        self.ctx["params"]["PROFILE"] = self.profile
        self.status["bed_mesh"]["profile_name"] = ""
        with self.assertRaisesRegex(AssertionError, "Could not load"):
            render(body, self.ctx)
        self.status["bed_mesh"]["profile_name"] = "default"
        self.assertEqual(render(body, self.ctx), [
            "BED_MESH_PROFILE SAVE=" + self.profile, "CXSAVE_CONFIG"])

    def test_no_promotion_for_unchecked_cancelled_or_unrelated_preparation(self):
        for case in ("unchecked", "cancel", "temperature", "pending", "standalone",
                     "no_surface", "unprepared", "missing_default"):
            with self.subTest(case=case):
                self.setUp()
                if case != "standalone":
                    self.prepare(bed=60 if case == "temperature" else 70)
                if case != "unchecked":
                    self.profiles["default"] = {"points": [[0.2]]}
                if case == "cancel":
                    self.commands["PRINT_PREPARE_CLEAR"](None)
                    self.stock_clear.assert_called_once_with(None)
                elif case == "pending":
                    self.status["configfile"]["save_config_pending"] = True
                elif case == "unprepared":
                    self.status["gcode_macro START_PRINT"]["prepare"] = 0
                elif case == "no_surface":
                    self.ctx["params"].pop("SURFACE")
                elif case == "missing_default":
                    del self.profiles["default"]
                commands = self.start()
                self.assertFalse(any(cmd.startswith("_K2_SAVE_LCD_MESH") for cmd in commands))
                if case != "no_surface":
                    self.assertIn("BED_MESH_PROFILE LOAD=" + self.profile, commands)

    def test_other_probes_and_missing_stock_commands_retain_original_handlers(self):
        for disabled in ("cartographer", "gcode_macro _K2_PRO_STOCK_START_PRINT",
                         "no_plate", "missing_command"):
            with self.subTest(disabled=disabled):
                self.setUp()
                if disabled == "no_plate":
                    del self.objects["gcode_macro _PLATE_AWARE_MESH"]
                elif disabled == "missing_command":
                    del self.commands["PRINT_PREPARE_CLEAR"]
                else:
                    self.objects[disabled] = object()
                self.helper._ready()
                self.assertIs(self.commands["PRINT_TEMP_SET"], self.stock_temp)
                self.assertIsNone(self.helper.get_status(0)["fresh_bed"])


class NativeZReferenceTests(unittest.TestCase):
    def start_commands(self, **options):
        ctx = context(**options)
        return expand_mesh(render(macro_body(HERE / "start_print.cfg", "START_PRINT"),
                                  ctx), ctx)

    def test_tilt_guard_reads_the_result_after_each_adjustment(self):
        guard = macro_body(HERE / "start_print.cfg", "_K2_REQUIRE_TILT_SUCCESS")
        for cartographer in (False, True):
            for existing_mesh in (False, True):
                with self.subTest(cartographer=cartographer, existing_mesh=existing_mesh):
                    ctx = context(cartographer=cartographer, existing_mesh=existing_mesh)
                    ctx["printer"]["z_tilt"] = {"applied": True}
                    ctx["action_emergency_stop"] = Mock(return_value="")
                    start = macro_body(HERE / "start_print.cfg", "START_PRINT")
                    commands = expand_mesh(render(start, ctx), ctx)
                    # Cartographer startup probes directly instead of calling _CREATE_MESH.
                    expected = 1 if cartographer or existing_mesh else 2
                    self.assertEqual(commands.count("Z_TILT_ADJUST"), expected)
                    self.assertEqual(commands.count("_K2_REQUIRE_TILT_SUCCESS"), expected)
                    for index, command in enumerate(commands):
                        if command != "Z_TILT_ADJUST":
                            continue
                        self.assertEqual(commands[index + 1], "_K2_REQUIRE_TILT_SUCCESS")
                        # A previous success must not mask a new key349 warning.
                        ctx["printer"]["z_tilt"]["applied"] = False
                        with self.assertRaisesRegex(AssertionError, "Bed tilt did not succeed"):
                            render(guard, ctx)
                        ctx["action_emergency_stop"].assert_called_once()
                        ctx["action_emergency_stop"].reset_mock()
                        ctx["printer"]["z_tilt"]["applied"] = True
                        self.assertEqual(render(guard, ctx), [])
                        ctx["action_emergency_stop"].assert_not_called()

    def test_tilt_guard_stops_on_missing_or_invalid_status(self):
        guard = macro_body(HERE / "start_print.cfg", "_K2_REQUIRE_TILT_SUCCESS")
        for status in (None, {}, {"applied": None}, {"applied": "false"}):
            with self.subTest(status=status):
                ctx = context()
                if status is not None:
                    ctx["printer"]["z_tilt"] = status
                ctx["action_emergency_stop"] = Mock(return_value="")
                with self.assertRaisesRegex(AssertionError, "Bed tilt did not succeed"):
                    render(guard, ctx)
                ctx["action_emergency_stop"].assert_called_once()

    def test_saved_and_new_native_meshes_both_finish_with_clean_home(self):
        for plate_aware in (False, True):
            for existing_mesh in (False, True):
                with self.subTest(plate_aware=plate_aware, existing_mesh=existing_mesh):
                    commands = self.start_commands(plate_aware=plate_aware,
                                                   existing_mesh=existing_mesh)
                    home = max(i for i, cmd in enumerate(commands) if cmd == "G28 Z")
                    self.assertEqual(commands[home-2:home+2], [
                        "BOX_NOZZLE_CLEAN", "M109 S140", "G28 Z", "BED_MESH_CLEAR",
                    ])
                    self.assertLess(max(i for i, cmd in enumerate(commands)
                                        if cmd == "Z_TILT_ADJUST"), home)
                    load = next(i for i, cmd in enumerate(commands)
                                if cmd.startswith("BED_MESH_PROFILE LOAD="))
                    apply = next(i for i, cmd in enumerate(commands)
                                 if cmd.startswith("K2_PRTOUCH_GLOBAL_Z_APPLY"))
                    self.assertLess(home, load)
                    self.assertLess(load, apply)
                    self.assertLess(apply, commands.index("M109 S240.0"))
                    self.assertEqual(commands.count("K2_MATERIAL_Z_APPLY MATERIAL=\"PETG\""), 1)
                    calibration = [cmd for cmd in commands
                                   if cmd.startswith("BED_MESH_CALIBRATE")]
                    self.assertEqual(len(calibration), 0 if existing_mesh else 1)
                    profile = ("high_temp_" if plate_aware else "") + "70.0c_30.0c"
                    self.assertIn("BED_MESH_PROFILE LOAD=" + profile, commands)

    def test_native_first_post_soak_home_waits_for_140_and_clears_default(self):
        commands = self.start_commands(existing_mesh=True)
        home = commands.index("G28 Z")
        self.assertEqual(commands[home-1:home+2], [
            'STATUS_MSG PREFIX="[START_PRINT]:" MSG="Rehoming Z after reaching bedtemp/soak"',
            "G28 Z", "BED_MESH_CLEAR",
        ])
        self.assertIn("M109 S140", commands[:home])
        self.assertLess(home, commands.index("Z_TILT_ADJUST"))

    def test_standalone_native_mesh_creation_clears_mesh_before_tilt(self):
        commands = render(macro_body(HERE.parent / "bed_mesh" / "bed_mesh.cfg",
                                     "_CREATE_MESH"), context())
        tilt = commands.index("Z_TILT_ADJUST")
        self.assertEqual(commands[tilt-1:tilt+6], [
            "BED_MESH_CLEAR", "Z_TILT_ADJUST", "_K2_REQUIRE_TILT_SUCCESS", "BOX_NOZZLE_CLEAN",
            "M109 S140", "G28 Z", "BED_MESH_CLEAR",
        ])
        self.assertLess(tilt + 6, next(i for i, cmd in enumerate(commands)
                                     if cmd.startswith("BED_MESH_CALIBRATE")))

    def test_cartographer_startup_keeps_its_existing_homing_sequence(self):
        for mode in ("touch", "scan"):
            with self.subTest(mode=mode):
                ctx = context(cartographer=True)
                ctx["printer"]["gcode_macro _START_PRINT_VARS"]["carto_final_z_mode"] = mode
                commands = render(macro_body(HERE / "start_print.cfg", "START_PRINT"), ctx)
                home = commands.index("G28 Z")
                self.assertNotIn("M109 S140", commands[:home])
                self.assertEqual(commands.count("G28 Z"), 1)
                self.assertNotIn("BED_MESH_CLEAR", commands)
                self.assertEqual(commands.count("BOX_NOZZLE_CLEAN"), 1)
                final_home = "_CARTOGRAPHER_%s_HOME_WITH_TEMPS" % mode.upper()
                clean = commands.index("BOX_NOZZLE_CLEAN")
                self.assertEqual(commands[clean+1], final_home)
                self.assertIn("Z_TILT_ADJUST", commands[:clean])
                self.assertEqual(commands[commands.index("M109 S240.0")+1], "G0 Y350")
                self.assertFalse(any(cmd.startswith("K2_PRTOUCH_GLOBAL_Z_APPLY")
                                     for cmd in commands))

    def test_cartographer_create_mesh_retains_its_old_order(self):
        commands = render(macro_body(HERE.parent / "bed_mesh" / "bed_mesh.cfg",
                                     "_CREATE_MESH"), context(cartographer=True))
        tilt = commands.index("Z_TILT_ADJUST")
        self.assertEqual(commands[tilt:tilt+4], [
            "Z_TILT_ADJUST", "_K2_REQUIRE_TILT_SUCCESS", "G28 Z", "BOX_NOZZLE_CLEAN",
        ])
        self.assertNotIn("BED_MESH_CLEAR", commands)

    def test_fix_has_one_macros_migration_independent_of_atc(self):
        catalog = (HERE.parents[2] / "installer" / "migrations" / "catalog.sh").read_text(
            encoding="utf-8")
        entries = [line for line in catalog.splitlines()
                   if line.startswith(MIGRATION_ID + "|")]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].split("|", 3)[1:3], ["macros", "is_macros"])
        self.assertIn("recheck plate Z offsets", entries[0])


class ProStockProfileTests(unittest.TestCase):
    def test_carto_home_uses_the_reference_in_machine_coordinates(self):
        path = HERE.parents[1] / "cartographer" / "home_z_pro.cfg"
        ctx = context(cartographer=True)
        ctx["printer"].update({
            "gcode_macro xyz_ready": {"x_ready": 1, "y_ready": 1},
            "print_stats": {"z_pos": 265},
            "toolhead": {"position": {"x": 124.25, "y": 329.5}},
        })
        ctx["printer"]["configfile"]["settings"]["bed_mesh"]["zero_reference_position"] = [150, 150]
        commands = render(macro_body(path, "_HOME_Z"), ctx)
        self.assertEqual(commands, [
            "_IF_HOME_Z", "FORCE_MOVE STEPPER=stepper_z DISTANCE=-8 VELOCITY=10",
            "G91", "M204 S2000", "G1 X25.75 Y-179.5 F12000", "G90", "M204 S500",
            "G28 Z", "SET_GCODE_VARIABLE MACRO=xyz_ready VARIABLE=z_ready VALUE=1", "G1 Z5 F600",
        ])

    def pro_context(self, saved, prepared, axes):
        ctx = context(existing_mesh=saved, plate_aware=False)
        ctx["printer"].update({
            "prtouch_v3": {}, "gcode_macro _K2_PRO_FINAL_Z_HOME": {},
            "gcode_macro _K2_PRO_STOCK_START_PRINT": {},
            "gcode_macro START_PRINT": {"prepare": prepared},
            "toolhead": {"homed_axes": axes, "axis_maximum": [302, 302, 303, 0]},
        })
        return ctx

    def test_stock_preparation_and_chute_handoff(self):
        pro = HERE / "start_print_pro.cfg"
        for saved in (True, False):
            for prepared, axes in ((0, ""), (0, "xyz"), (1, "xyz"), (1, "")):
                with self.subTest(saved=saved, prepared=prepared, axes=axes):
                    ctx = self.pro_context(saved, prepared, axes)
                    ctx["rawparams"] = 'MATERIAL="Hyper-PLA" BED_TEMP=70'
                    public = macro_body(HERE / "start_print.cfg", "START_PRINT")
                    self.assertEqual(render(public, ctx), ["_K2_PRO_STOCK_START_PRINT " + ctx["rawparams"]])
                    commands = expand_mesh(render(macro_body(pro, "_K2_PRO_STOCK_START_PRINT"), ctx), ctx)
                    skip = bool(prepared and axes == "xyz")
                    self.assertEqual("NOZZLE_CLEAR" in commands, not skip)
                    self.assertEqual("PRINT_PREPARE_CLEAR" in commands, bool(prepared))
                    if not skip:
                        self.assertLess(commands.index("G28"), commands.index("NOZZLE_CLEAR"))
                    self.assertEqual(commands.count("_K2_PRO_FINAL_Z_HOME"), int(not (saved and skip)))
                    self.assertEqual(commands.count("BED_MESH_CALIBRATE PROFILE=70.0c_30.0c"), int(not saved))
                    profile = "70.0c_30.0c"
                    lookup = commands.index(f'RESPOND MSG="Looking for {profile} ..."')
                    result = "exists ..." if saved else "does not exist, creating ..."
                    self.assertEqual(commands[lookup + 1], f'RESPOND MSG="{profile} {result}"')
                    load = commands.index("BED_MESH_PROFILE LOAD=" + profile)
                    self.assertLess(lookup + 1, load)
                    self.assertEqual(commands[load - 1],
                                     f'STATUS_MSG PREFIX="[START_PRINT]:" MSG="Loading bed mesh: {profile}..."')
                    self.assertEqual(commands[commands.index("M104 S240.0") - 1],
                                     'STATUS_MSG PREFIX="[START_PRINT]:" MSG="Setting extruder to 240.0°C..."')
                    self.assertEqual(commands[-1],
                                     'STATUS_MSG PREFIX="[START_PRINT]:" MSG="Start_Print macro has finished"')
                    self.assertNotIn("Z_TILT_ADJUST", commands)
                    self.assertNotIn("_K2_REQUIRE_TILT_SUCCESS", commands)
                    self.assertFalse(any(re.match(r"G[01]\s+.*[XY]", cmd) for cmd in commands))
                    park = commands.index("BOX_GO_TO_EXTRUDE_POS")
                    self.assertLess(park, commands.index("M109 S240.0"))
                    self.assertIn("BOX_NOZZLE_CLEAN", commands[park:])
                    self.assertIn("SET_PIN PIN=board_dissipation_fan VALUE=1", commands[park:])
        self.assertEqual(render(macro_body(pro, "_K2_PRO_FINAL_Z_HOME"), ctx), [
            'STATUS_MSG PREFIX="[START_PRINT]:" MSG="Cleaning nozzle for final native Z home..."',
            "BOX_NOZZLE_CLEAN", "M109 S140",
            'STATUS_MSG PREFIX="[START_PRINT]:" MSG="Setting final native Z..."',
            "NEXT_HOMEZ_NACCU", "G28 Z", "BED_MESH_CLEAR",
        ])

    def test_pro_cartographer_preparation_and_purge_return(self):
        for mode in ("touch", "scan"):
            for chamber in (40.5, 41):
                ctx = self.pro_context(False, 1, "xyz")
                del ctx["printer"]["prtouch_v3"]
                ctx["printer"]["cartographer"] = {}
                ctx["printer"]["gcode_macro _START_PRINT_VARS"]["carto_final_z_mode"] = mode
                ctx["params"]["CHAMBER_TEMP"] = chamber
                commands = render(macro_body(HERE / "start_print.cfg", "START_PRINT"), ctx)
                self.assertIn("PRINT_PREPARE_CLEAR", commands)
                self.assertNotIn("Z_TILT_ADJUST", commands)
                self.assertNotIn("_K2_REQUIRE_TILT_SUCCESS", commands)
                self.assertNotIn("_K2_PRO_FINAL_Z_HOME", commands)
                self.assertEqual("M191 S41.0" in commands, chamber == 41)
                mesh = next(i for i, cmd in enumerate(commands) if cmd.startswith("BED_MESH_CALIBRATE"))
                final_z = commands.index("_CARTOGRAPHER_%s_HOME_WITH_TEMPS" % mode.upper())
                self.assertEqual(final_z > mesh, mode == "touch")
                self.assertEqual(commands[final_z-1], "BOX_NOZZLE_CLEAN")
                self.assertEqual(commands[commands.index("M109 S240.0")+1], "G0 Y300")
                standalone = render(macro_body(HERE.parent / "bed_mesh" / "bed_mesh.cfg", "_CREATE_MESH"), ctx)
                self.assertNotIn("Z_TILT_ADJUST", standalone)
                self.assertNotIn("_K2_REQUIRE_TILT_SUCCESS", standalone)
                self.assertIn("G28 Z", standalone)

    def test_m191_respects_each_models_chamber_and_z_limits(self):
        path = HERE.parent / "m191" / "m191.cfg"
        defaults = dict(re.findall(r"^variable_(\w+): ([\d.]+)$",
                                   path.read_text(), re.MULTILINE))
        for pro, threshold, maximum in ((True, 40, 303), (False, 35, 330)):
            ctx = self.pro_context(True, 0, "xyz") if pro else context()
            ctx["printer"].update({
                "gcode_macro _M191_VARS": defaults.copy(),
                "temperature_sensor chamber_temp": {"temperature": 25},
                "heater_bed": {"temperature": 60, "target": 60},
            })
            for target in (35, 35.5, 36, 40, 40.5, 41):
                ctx["params"] = {"S": target}
                commands = render(macro_body(path, "M191"), ctx)
                waits = any(c.startswith("K2_M191_CIRCULATION_WAIT") for c in commands)
                self.assertEqual(waits, (int(target) if pro else target) > threshold, (pro, target))
            for key in ("bed_assist_z_height", "bed_restore_z_height"):
                values = ctx["printer"]["gcode_macro _M191_VARS"]
                values[key] = maximum
                render(macro_body(path, "M191"), ctx)
                values[key] = maximum + 1
                with self.assertRaisesRegex(AssertionError, key):
                    render(macro_body(path, "M191"), ctx)
                values[key] = defaults[key]


if __name__ == "__main__":
    unittest.main()
