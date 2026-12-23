"""A camera for other apps, straight through PipeWire (libpipewire, without anything in between).

GStreamer's own way of offering a camera stops when the first app lets go of it. This one stays, for as many apps as like,
and costs nothing while nobody looks. Camera(w, h) appears as "Doodle Camera"; show(picture) gives it the next picture."""
import ctypes as C
import struct
import time

import numpy as np

pw = C.CDLL("libpipewire-0.3.so.0")
P, S, I = C.c_void_p, C.c_char_p, C.c_int

class Chunk(C.Structure):
    _fields_ = [("offset", C.c_uint32), ("size", C.c_uint32), ("stride", C.c_int32), ("flags", C.c_int32)]
class Data(C.Structure):
    _fields_ = [("type", C.c_uint32), ("flags", C.c_uint32), ("fd", C.c_int64), ("mapoffset", C.c_uint32), ("maxsize", C.c_uint32), ("data", P), ("chunk", C.POINTER(Chunk))]
class Meta(C.Structure):
    _fields_ = [("type", C.c_uint32), ("size", C.c_uint32), ("data", P)]
class Buffer(C.Structure):
    _fields_ = [("n_metas", C.c_uint32), ("n_datas", C.c_uint32), ("metas", C.POINTER(Meta)), ("datas", C.POINTER(Data))]
class PwBuffer(C.Structure):
    _fields_ = [("buffer", C.POINTER(Buffer)), ("user", P), ("size", C.c_uint64), ("requested", C.c_uint64), ("time", C.c_uint64)]
class Header(C.Structure):
    _fields_ = [("flags", C.c_uint32), ("offset", C.c_uint32), ("pts", C.c_int64), ("dts", C.c_int64), ("seq", C.c_uint64)]

STATE, PARAM, PROCESS = C.CFUNCTYPE(None, P, I, I, S), C.CFUNCTYPE(None, P, C.c_uint32, P), C.CFUNCTYPE(None, P)
class Events(C.Structure):
    _fields_ = [("version", C.c_uint32), ("destroy", P), ("state", STATE), ("control", P), ("io", P), ("param", PARAM), ("add", P), ("remove", P),
                ("process", PROCESS), ("drained", P), ("command", P), ("trigger", P)]

for name, res, args in (("pw_init", None, [P, P]), ("pw_properties_new_string", P, [S]), ("pw_thread_loop_new", P, [S, P]), ("pw_thread_loop_get_loop", P, [P]), ("pw_thread_loop_start", I, [P]),
                        ("pw_thread_loop_stop", None, [P]), ("pw_thread_loop_destroy", None, [P]), ("pw_thread_loop_lock", None, [P]), ("pw_thread_loop_unlock", None, [P]),
                        ("pw_stream_new_simple", P, [P, S, P, C.POINTER(Events), P]), ("pw_stream_connect", I, [P, I, C.c_uint32, I, C.POINTER(P), C.c_uint32]), ("pw_stream_update_params", I, [P, C.POINTER(P), C.c_uint32]),
                        ("pw_stream_dequeue_buffer", C.POINTER(PwBuffer), [P]), ("pw_stream_queue_buffer", I, [P, C.POINTER(PwBuffer)]), ("pw_stream_trigger_process", I, [P]), ("pw_stream_is_driving", C.c_bool, [P]),
                        ("pw_stream_destroy", None, [P])):
    f = getattr(pw, name)
    f.restype, f.argtypes = res, args
pw.pw_init(None, None)

# ---- PipeWire's little binary notes ("pods"): every value is its size, its kind, and itself, filled up to eight bytes
def pod(kind, body):
    return struct.pack("=II", len(body), kind) + body + b"\0" * (-len(body) % 8)
def ID(v): return pod(3, struct.pack("=I", v))
def INT(v): return pod(4, struct.pack("=i", v))
def TWO(kind, a, b): return pod(kind, struct.pack("=II", a, b))     # 10: width × height, 11: a fraction
def RANGE(v, lo, hi): return pod(19, struct.pack("=IIIIiii", 1, 0, 4, 4, v, lo, hi))
def FLAGS(v): return pod(19, struct.pack("=IIIIi", 4, 0, 4, 4, v))
def obj(kind, about, **props):
    return pod(15, struct.pack("=II", kind, about) + b"".join(struct.pack("=II", int(k[1:]), 0) + v for k, v in props.items()))
def many(*pods):
    keep = [C.create_string_buffer(p, len(p)) for p in pods]
    a = (P * len(keep))(*[C.cast(k, P) for k in keep])
    return a, len(keep), keep

class Camera:
    def __init__(self, w, h):
        self.size, self.streaming, self.error, self.seq = (w, h), False, None, 0
        self.yuy2 = np.zeros((h, w * 2), np.uint8)
        self.yuy2[:, 0::2], self.yuy2[:, 1::2] = 16, 128
        self.events = Events(version=2, state=STATE(self._state), param=PARAM(self._param), process=PROCESS(self._process))   # kept: PipeWire calls into it
        self.loop = pw.pw_thread_loop_new(b"doodle-camera", None)
        props = pw.pw_properties_new_string(b'{ media.type = Video, media.category = Capture, media.role = Camera, media.class = Video/Source, node.name = doodle-camera, node.description = "Doodle Camera", node.nick = "Doodle Camera" }')
        pw.pw_thread_loop_lock(self.loop)
        pw.pw_thread_loop_start(self.loop)
        self.stream = pw.pw_stream_new_simple(pw.pw_thread_loop_get_loop(self.loop), b"doodle-camera", props, C.byref(self.events), None)
        # raw video, YUY2 (the one every app understands), this size, 30 pictures a second
        a, n, _keep = many(obj(0x40003, 3, _1=ID(2), _2=ID(1), _131073=ID(4), _131075=TWO(10, w, h), _131076=TWO(11, 30, 1)))
        r = pw.pw_stream_connect(self.stream, 1, 0xffffffff, 1 << 2 | 1 << 3, a, n) if self.stream else -1    # output; map the memory, we set the pace
        pw.pw_thread_loop_unlock(self.loop)
        if r < 0:
            self.error = "PipeWire isn't there."

    def _state(self, _d, _old, new, error):
        self.streaming = new == 3
        if new == -1:
            self.error = (error or b"").decode(errors="replace") or "PipeWire stopped."

    def _param(self, _d, what, value):
        if what == 4 and value:                              # an app agreed on the picture: say how much memory one needs
            w, h = self.size
            a, n, _keep = many(obj(0x40004, 5, _1=RANGE(8, 2, 64), _2=INT(1), _3=INT(w * h * 2), _4=INT(w * 2), _6=FLAGS(1 << 2)),
                               obj(0x40005, 6, _1=ID(1), _2=INT(C.sizeof(Header))))
            pw.pw_stream_update_params(self.stream, a, n)

    def _process(self, _d):
        b = pw.pw_stream_dequeue_buffer(self.stream)
        if not b:
            return
        buf = b.contents.buffer.contents
        d, (w, h) = buf.datas[0], self.size
        if d.data and d.maxsize >= w * h * 2:
            C.memmove(d.data, self.yuy2.ctypes.data, w * h * 2)
            c = d.chunk.contents
            c.offset, c.size, c.stride, c.flags = 0, w * h * 2, w * 2, 0
            for i in range(buf.n_metas):
                m = buf.metas[i]
                if m.type == 1 and m.size >= C.sizeof(Header):
                    self.seq += 1
                    k = C.cast(m.data, C.POINTER(Header)).contents
                    k.flags, k.offset, k.pts, k.dts, k.seq = 0, 0, time.monotonic_ns(), 0, self.seq
        pw.pw_stream_queue_buffer(self.stream, b)

    def show(self, rgb):
        if not self.streaming:
            return                                           # nobody looks
        y = yuy2(rgb)
        pw.pw_thread_loop_lock(self.loop)
        self.yuy2 = y
        if self.streaming:
            pw.pw_stream_trigger_process(self.stream)
        pw.pw_thread_loop_unlock(self.loop)

    def broken(self):
        return self.error is not None

    def stop(self):
        pw.pw_thread_loop_lock(self.loop)
        s, self.stream = self.stream, None
        if s:
            pw.pw_stream_destroy(s)
        pw.pw_thread_loop_unlock(self.loop)
        pw.pw_thread_loop_stop(self.loop)
        pw.pw_thread_loop_destroy(self.loop)

def yuy2(a):
    """RGB (height, width, 3) as YUY2, BT.601 as webcams have it. In 16 bits everything just fits, and that's quick."""
    r, g, b = (a[..., i].astype(np.uint16) for i in range(3))
    out = np.empty((a.shape[0], a.shape[1] * 2), np.uint8)
    out[:, 0::2] = (r * 66 + g * 129 + b * 25 + 4224) >> 8
    r, g, b = (x[:, 0::2].astype(np.int16) for x in (r, g, b))
    out[:, 1::4] = ((b * 112 - r * 38 - g * 74 + 128) >> 8) + 128
    out[:, 3::4] = ((r * 112 - g * 94 - b * 18 + 128) >> 8) + 128
    return out
