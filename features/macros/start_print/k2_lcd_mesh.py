"""Detect the K2 Plus LCD's pre-print mesh without replacing the probe command."""

import logging


class LCDMesh:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.gcode = self.printer.lookup_object("gcode")
        self.bed_temp = None
        self.previous_default = None
        self.printer.register_event_handler("klippy:ready", self._ready)
        self.gcode.register_command("K2_LCD_MESH_CLEAR", self.clear)

    def _ready(self):
        lookup = self.printer.lookup_object
        if (lookup("prtouch_v3", None) is None
                or lookup("cartographer", None) is not None
                or lookup("gcode_macro _K2_PRO_STOCK_START_PRINT", None) is not None
                or lookup("gcode_macro _PLATE_AWARE_MESH", None) is None):
            return
        self.mesh = lookup("bed_mesh")
        # These are existing stock macros. Repeating their config sections
        # with rename_existing would replace their bodies before registration.
        self.temp_set = self.gcode.register_command("PRINT_TEMP_SET", None)
        self.prepare_clear = self.gcode.register_command("PRINT_PREPARE_CLEAR", None)
        if self.temp_set is None or self.prepare_clear is None:
            if self.temp_set is not None:
                self.gcode.register_command("PRINT_TEMP_SET", self.temp_set)
            if self.prepare_clear is not None:
                self.gcode.register_command("PRINT_PREPARE_CLEAR", self.prepare_clear)
            logging.warning("LCD mesh handoff inactive: missing stock preparation macro")
            return
        self.gcode.register_command("PRINT_TEMP_SET", self.cmd_temp_set)
        self.gcode.register_command("PRINT_PREPARE_CLEAR", self.cmd_prepare_clear)

    def clear(self, gcmd):
        self.bed_temp = None
        self.previous_default = None

    def cmd_prepare_clear(self, gcmd):
        self.clear(gcmd)
        self.prepare_clear(gcmd)

    def cmd_temp_set(self, gcmd):
        self.clear(gcmd)
        self.temp_set(gcmd)
        if gcmd.get_int("WAIT_TEMP", 0) == 1:
            self.bed_temp = gcmd.get_float("BED_TEMP", 0.)
            self.previous_default = self.mesh.get_status()["profiles"].get("default")

    def get_status(self, eventtime):
        # K2 1.1.8.0 replaces the profile object on save. Homing and loading
        # default reuse it, and two successive probes can have identical points.
        fresh_bed = None
        if self.bed_temp is not None:
            profile = self.mesh.get_status(eventtime)["profiles"].get("default")
            if profile is not None and profile is not self.previous_default:
                fresh_bed = self.bed_temp
        return {"fresh_bed": fresh_bed}


def load_config(config):
    return LCDMesh(config)
