"""Runs a VST2 plugin on arrays, without Carla, JACK or any live sound. Used for the IEM plugins."""
import ctypes as C

import numpy as np

HOST = C.CFUNCTYPE(C.c_ssize_t, C.c_void_p, C.c_int32, C.c_int32, C.c_ssize_t, C.c_void_p, C.c_float)
FLOATS = C.POINTER(C.c_float)


class AEffect(C.Structure):
    pass


DISPATCH = C.CFUNCTYPE(C.c_ssize_t, C.POINTER(AEffect), C.c_int32, C.c_int32, C.c_ssize_t, C.c_void_p, C.c_float)
PROCESS = C.CFUNCTYPE(None, C.POINTER(AEffect), C.POINTER(FLOATS), C.POINTER(FLOATS), C.c_int32)
AEffect._fields_ = [
    ("magic", C.c_int32), ("dispatcher", DISPATCH), ("process", C.c_void_p),
    ("setParameter", C.CFUNCTYPE(None, C.POINTER(AEffect), C.c_int32, C.c_float)),
    ("getParameter", C.CFUNCTYPE(C.c_float, C.POINTER(AEffect), C.c_int32)),
    ("numPrograms", C.c_int32), ("numParams", C.c_int32), ("numInputs", C.c_int32), ("numOutputs", C.c_int32), ("flags", C.c_int32),
    ("resvd1", C.c_ssize_t), ("resvd2", C.c_ssize_t), ("initialDelay", C.c_int32), ("realQualities", C.c_int32),
    ("offQualities", C.c_int32), ("ioRatio", C.c_float), ("object", C.c_void_p), ("user", C.c_void_p),
    ("uniqueID", C.c_int32), ("version", C.c_int32), ("processReplacing", PROCESS), ("processDoubleReplacing", C.c_void_p),
    ("future", C.c_char * 56)]


class Plugin:
    def __init__(self, path, rate=48000, block=512):
        self.rate, self.block = rate, block
        self.host = HOST(self.answer)
        self.lib = C.CDLL(path)
        main = self.lib.VSTPluginMain
        main.restype, main.argtypes = C.POINTER(AEffect), [HOST]
        self.e = main(self.host)
        if not self.e or self.e.contents.magic != 0x56737450:
            raise RuntimeError(f"{path} did not load")
        self.call(0)
        self.call(10, opt=rate)
        self.call(11, value=block)
        self.names = [self.text(8, i) for i in range(self.e.contents.numParams)]

    def answer(self, _e, opcode, _i, _v, _p, _o):
        return {1: 2400, 16: self.rate, 17: self.block}.get(opcode, 0)

    def call(self, opcode, index=0, value=0, data=None, opt=0.0):
        return self.e.contents.dispatcher(self.e, opcode, index, value, data, opt)

    def text(self, opcode, index):
        b = C.create_string_buffer(512)
        self.call(opcode, index, 0, C.cast(b, C.c_void_p))
        return b.value.decode(errors="replace")

    def set(self, name, value):
        """value is 0 to 1. Returns the plugin's own text for it."""
        i = self.names.index(name)
        self.e.contents.setParameter(self.e, i, value)
        return self.text(7, i)

    def run(self, x):
        """x: (frames, inputs) -> (frames, outputs)."""
        e = self.e.contents
        n = len(x)
        a = np.zeros((e.numInputs, -(-n // self.block) * self.block), "f4")
        a[:x.shape[1], :n] = x.T
        y = np.zeros((e.numOutputs, a.shape[1]), "f4")
        self.call(12, value=1)
        for s in range(0, a.shape[1], self.block):
            at = lambda m: (FLOATS * len(m))(*[C.cast(m[k].ctypes.data + 4 * s, FLOATS) for k in range(len(m))])
            e.processReplacing(self.e, at(a), at(y), self.block)
        self.call(12, value=0)
        return y[:, :n].T
