# SPDX-License-Identifier: GPL-3.0-or-later
"""libcamera tuning files of the three cameras, generated from the camera HAL APEX of the factory image."""
from . import gn1, proto, yaml


class Tuning:
    """Decodes the HAL's tuning once and writes the YAML file of each sensor."""

    def __init__(self, factory, log=print):
        self.factory, self.log = factory, log
        self._schema = self._cc = self._basic = None

    def _prepare(self):
        if self._schema is not None:
            return
        f = self.factory
        self.log('reading the protobuf schemas of the camera HAL ...')
        files = []
        for d in ('/lib64', '/bin/hw'):
            for rel, kind, data in f.tree('camera:' + d):
                if kind == 'file' and (d != '/lib64' or rel.endswith('.so')) and '/' not in rel:
                    files.append((d + '/' + rel, data))
        self._schema = proto.Schema(proto.descriptor_set(files))
        g3a = f.read('camera:/lib64/libg3a.so')
        self._cc = proto.carve_color_control(g3a)
        self._basic = proto.carve_basic(g3a)
        self._gaf = proto.carve_gaf(g3a)

    def decode(self, data, msgtype):
        return proto.parse_text(self._schema.decode(data, msgtype))

    def generator_output(self, sensor):
        """Lines of the generator (k5a_yaml.py) for a sensor."""
        self._prepare()
        prof = yaml.SENSORS[sensor]
        name = 'ghawb_tuning_%s_snapshot_' % prof['awb']
        cc = self.decode(self._cc[name + 'color_control'], '.ghawb.tuning.ColorControlTuningTable')
        basic = self.decode(self._basic[name + 'basic'], '.ghawb.tuning.BasicTuningTable')
        full = self.decode(self.factory.read('camera:/etc/lib64/camera/' + prof['tuning']),
                           '.apcamera.TuningUsecaseData')
        lines = yaml.generate(sensor, cc, basic, yaml.lsc_tables(full), yaml.look(full))
        return lines, full

    def yaml(self, sensor):
        """Contents of <sensor>.yaml as installed by the package."""
        self.log('generating %s.yaml ...' % sensor)
        lines, full = self.generator_output(sensor)
        if sensor == 's5kgn1':
            gaf = self.decode(self._gaf['gaf_rear_normal_preview'], '.gaf_proto.GAfTuning')
            actuator = self.decode(self._gaf['actuator_tuning_rear_normal'], '.actuator.ActuatorTuning')
            lines = gn1.finish(lines, full, gn1.af_parameters(gaf, actuator))
        return ('\n'.join(lines) + '\n').encode()
