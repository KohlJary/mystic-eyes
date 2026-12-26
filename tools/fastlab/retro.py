"""A bare libretro front end: load an emulator core and a game, step frames with no display and no frame limit,
read and write RAM, save and load states in memory. The core and the game are the user's own local files.

    from retro import Core
    c = Core(core_path, rom_path, workdir)
    c.run(60); c.read(0x02068C6C, 2); s = c.save(); c.load(s)
"""
import ctypes as C
import os

ENV_GET_CAN_DUPE, ENV_SET_PIXEL_FORMAT, ENV_GET_SYSTEM_DIRECTORY = 3, 10, 9
ENV_GET_VARIABLE, ENV_GET_SAVE_DIRECTORY, ENV_SET_MEMORY_MAPS = 15, 31, 36 | 0x10000
ENV_GET_LOG_INTERFACE = 27


class GameInfo(C.Structure):
    _fields_ = [("path", C.c_char_p), ("data", C.c_void_p), ("size", C.c_size_t), ("meta", C.c_char_p)]


class MemDesc(C.Structure):
    _fields_ = [("flags", C.c_uint64), ("ptr", C.c_void_p), ("offset", C.c_size_t), ("start", C.c_size_t),
                ("select", C.c_size_t), ("disconnect", C.c_size_t), ("len", C.c_size_t), ("addrspace", C.c_char_p)]


class MemMap(C.Structure):
    _fields_ = [("descriptors", C.POINTER(MemDesc)), ("num", C.c_uint)]


class Variable(C.Structure):
    _fields_ = [("key", C.c_char_p), ("value", C.c_char_p)]


ENV_CB = C.CFUNCTYPE(C.c_bool, C.c_uint, C.c_void_p)
VIDEO_CB = C.CFUNCTYPE(None, C.c_void_p, C.c_uint, C.c_uint, C.c_size_t)
AUDIO_CB = C.CFUNCTYPE(None, C.c_int16, C.c_int16)
AUDIO_BATCH_CB = C.CFUNCTYPE(C.c_size_t, C.c_void_p, C.c_size_t)
POLL_CB = C.CFUNCTYPE(None)
STATE_CB = C.CFUNCTYPE(C.c_int16, C.c_uint, C.c_uint, C.c_uint, C.c_uint)

# RetroPad ids
B, Y, SELECT, START, UP, DOWN, LEFT, RIGHT, A, X, L, R, L2, R2, L3, R3 = range(16)


class Core:
    def __init__(self, core_path, rom_path, workdir, options=None):
        self.lib = C.CDLL(core_path)
        self.workdir = os.path.abspath(workdir)
        os.makedirs(self.workdir, exist_ok=True)
        self._dir = C.c_char_p(self.workdir.encode())
        self.maps = []
        self.options = {k.encode(): C.c_char_p(v.encode()) for k, v in (options or {}).items()}
        self.pad = [set(), set()]                     # held RetroPad ids, per port
        self.frame_px = None
        self.keep_frame, self.frame, self.pixfmt = False, None, 0
        self._cbs = [ENV_CB(self._env), VIDEO_CB(self._video), AUDIO_CB(lambda l, r: None),
                     AUDIO_BATCH_CB(lambda d, n: n), POLL_CB(lambda: None), STATE_CB(self._state)]
        L = self.lib
        L.retro_set_environment(self._cbs[0])
        L.retro_set_video_refresh(self._cbs[1])
        L.retro_set_audio_sample(self._cbs[2])
        L.retro_set_audio_sample_batch(self._cbs[3])
        L.retro_set_input_poll(self._cbs[4])
        L.retro_set_input_state(self._cbs[5])
        L.retro_init()
        self._rom = rom_path.encode()
        info = GameInfo(self._rom, None, 0, None)
        if not L.retro_load_game(C.byref(info)):
            raise RuntimeError("the core would not load the game")
        L.retro_serialize_size.restype = C.c_size_t
        L.retro_serialize.argtypes = [C.c_void_p, C.c_size_t]
        L.retro_unserialize.argtypes = [C.c_void_p, C.c_size_t]
        L.retro_serialize.restype = L.retro_unserialize.restype = C.c_bool

    # ---- callbacks
    def _env(self, cmd, data):
        if cmd in (ENV_GET_SYSTEM_DIRECTORY, ENV_GET_SAVE_DIRECTORY):
            C.cast(data, C.POINTER(C.c_char_p))[0] = self._dir.value
            return True
        if cmd == ENV_SET_PIXEL_FORMAT:
            self.pixfmt = C.cast(data, C.POINTER(C.c_int))[0]
            return True
        if cmd == ENV_GET_CAN_DUPE:
            if cmd == ENV_GET_CAN_DUPE:
                C.cast(data, C.POINTER(C.c_bool))[0] = True
            return True
        if cmd == ENV_GET_VARIABLE:
            v = C.cast(data, C.POINTER(Variable))[0]
            if v.key in self.options:
                C.cast(data, C.POINTER(Variable))[0].value = self.options[v.key]
                return True
            return False
        if cmd == ENV_SET_MEMORY_MAPS:
            m = C.cast(data, C.POINTER(MemMap))[0]
            self.maps = [(m.descriptors[i].start, m.descriptors[i].len, m.descriptors[i].ptr, m.descriptors[i].offset,
                          m.descriptors[i].flags) for i in range(m.num)]
            return True
        return False

    def _video(self, data, w, h, pitch):
        self.frame_px = (w, h)
        if self.keep_frame and data:
            self.frame = (C.string_at(data, pitch * h), w, h, pitch)

    def rgb(self):
        """the last frame as (w, h, RGB bytes), when keep_frame is on: for the scan's local look, never kept"""
        raw, w, h, pitch = self.frame
        out = bytearray(w * h * 3)
        for y in range(h):
            for x in range(w):
                o = y * pitch
                if self.pixfmt == 1:                       # XRGB8888
                    b, g, r = raw[o + x * 4], raw[o + x * 4 + 1], raw[o + x * 4 + 2]
                else:
                    v = raw[o + x * 2] | raw[o + x * 2 + 1] << 8
                    if self.pixfmt == 2:                   # RGB565
                        r, g, b = (v >> 11) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3
                    else:                                  # 0RGB1555
                        r, g, b = ((v >> 10) & 31) << 3, ((v >> 5) & 31) << 3, (v & 31) << 3
                out[(y * w + x) * 3:(y * w + x) * 3 + 3] = bytes((r, g, b))
        return w, h, bytes(out)

    def _state(self, port, device, index, id_):
        return 1 if port < 2 and id_ in self.pad[port] else 0

    # ---- use
    def run(self, n=1):
        for _ in range(n):
            self.lib.retro_run()

    def save(self):
        n = self.lib.retro_serialize_size()
        buf = C.create_string_buffer(n)
        if not self.lib.retro_serialize(buf, n):
            raise RuntimeError("serialize failed")
        return buf

    def load(self, buf):
        if not self.lib.retro_unserialize(buf, len(buf)):
            raise RuntimeError("unserialize failed")


class RAM:
    """The game's work RAM, live, as the core holds it (libretro's SYSTEM_RAM): reads and writes go straight to the
    emulated memory, with no savestate copy. Cores keep it in host byte order per bus word, so a guest address maps to
    (a - base) ^ xor: 3 for CPS3's 32-bit words, 1 for a 68000's 16-bit words, 0 for byte buses. The xor comes from
    the game's profile (games/<id>/fastlab.json), and the scan finds it by watching a counter carry."""

    def __init__(self, core, base=0x02000000, xor=3):
        self.core, self.BASE, self.xor = core, base, xor
        L = core.lib
        L.retro_get_memory_data.restype = C.c_void_p
        L.retro_get_memory_size.restype = C.c_size_t
        ptr, self.size = L.retro_get_memory_data(2), L.retro_get_memory_size(2)
        if not ptr or not self.size:
            raise RuntimeError("the core doesn't expose system RAM for this game")
        self.mem = memoryview((C.c_ubyte * self.size).from_address(ptr)).cast("B")

    def snap(self):                     # kept for callers from the savestate days: reads are live now
        return self

    def commit(self):
        pass

    def _i(self, a):
        return (a - self.BASE) ^ self.xor

    def rb(self, a):
        return self.mem[self._i(a)]

    def rbs(self, a):
        v = self.rb(a)
        return v - 256 if v > 127 else v

    def rw(self, a):
        return (self.rb(a) << 8) | self.rb(a + 1)

    def rws(self, a):
        v = self.rw(a)
        return v - 65536 if v > 32767 else v

    def rd(self, a):
        return (self.rw(a) << 16) | self.rw(a + 2)

    def wb(self, a, v):
        self.mem[self._i(a)] = v & 0xFF


class ROM:
    """CPS3 game ROM (0x06000000) as the core holds it decrypted in its own memory, as little-endian 32-bit words.
    The core doesn't say where, so it's found by a fingerprint the Fightcade engine wrote from the same ROM
    (games/sfiii3/romprint.lua: 256 bytes at each of a few addresses, generated locally, never committed)."""
    BASE = 0x06000000

    def __init__(self, fingerprint_file):
        import re
        fp = {}
        for line in open(fingerprint_file):
            p = line.split()
            if len(p) == 2:
                fp[int(p[0], 16)] = bytes.fromhex(p[1])
        sw = lambda b: b"".join(b[i:i + 4][::-1] for i in range(0, len(b), 4))
        key = max(fp)
        pat = sw(fp[key])[:64]
        self.host = None
        for line in open("/proc/self/maps"):
            f = line.split()
            a, b = (int(x, 16) for x in f[0].split("-"))
            if "r" not in f[1] or len(f) > 5 or not 0x100000 <= b - a <= 0x40000000:
                continue
            try:
                data = C.string_at(a, b - a)
            except Exception:
                continue
            for m in re.finditer(re.escape(pat), data):
                base = a + m.start() - (key - self.BASE)
                if all(C.string_at(base + (k - self.BASE), len(v)) == sw(v) for k, v in fp.items()):
                    self.host = base
                    break
            if self.host:
                break
        if not self.host:
            raise RuntimeError("the ROM fingerprint wasn't found in the core's memory")

    def rb(self, a):
        return C.string_at(self.host + ((a - self.BASE) ^ 3), 1)[0]

    def rws(self, a):
        v = (self.rb(a) << 8) | self.rb(a + 1)
        return v - 65536 if v > 32767 else v
