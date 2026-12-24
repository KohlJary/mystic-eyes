// Dump a MBAACC character's sequences from the game's own data (.p pack -> .HA6) as JSON.
// Uses CCCaster's framedisplay parser. Build: tools/build-ha6dump.sh
//   ha6dump <pack.p> <NAME> <moon 0|1|2>    e.g. ha6dump 0002.p SHIKI 1
// Per sequence: id, name and move_name (hex of Shift-JIS bytes), and frames as [duration_ticks, has_attack_box, damage, AFJP (jump)].
// Startup/active/total are left to the analysis (loops and cancels make "total" ambiguous here).
#include "mbaacc_framedisplay.h"
#include "mbaacc_pack.h"
#include <cstdio>
#include <string>

// Names are Shift-JIS, whose trail bytes can be '\\' or '"', so emit them as hex; readers decode cp932.
static void json_str(const std::string &s) {
    putchar('"');
    for (unsigned char c : s) printf("%02x", c);
    putchar('"');
}

int main(int argc, char **argv) {
    if (argc != 4) { fprintf(stderr, "usage: ha6dump <pack.p> <NAME> <moon>\n"); return 2; }
    MBAACC_Pack pack;
    if (!pack.open_pack(argv[1])) { fprintf(stderr, "open_pack failed\n"); return 1; }
    MBAACC_FrameData fd;
    std::string base = argv[2];
    int moon = atoi(argv[3]);
    if (!fd.load(&pack, (base + ".HA6").c_str())) { fprintf(stderr, "load %s.HA6 failed\n", argv[2]); return 1; }
    fd.load(&pack, (base + "_r.HA6").c_str());
    char buf[256];
    snprintf(buf, sizeof buf, "%s_%d.HA6", argv[2], moon); fd.load(&pack, buf);
    snprintf(buf, sizeof buf, "%s_%d_r.HA6", argv[2], moon); fd.load(&pack, buf);
    snprintf(buf, sizeof buf, "%s_%d_C.TXT", argv[2], moon); fd.load_move_list(&pack, buf);

    printf("{\"character\":"); json_str(base); printf(",\"moon\":%d,\"sequences\":[", moon);
    bool first = true;
    for (int i = 0; i < fd.get_sequence_count(); ++i) {
        MBAACC_Sequence *seq = fd.get_sequence(i);
        if (!seq || seq->nframes == 0) continue;
        printf(first ? "\n" : ",\n"); first = false;
        printf("{\"id\":%d,\"name\":", i); json_str(seq->name);
        printf(",\"is_move\":%s,\"move_name\":", seq->is_move ? "true" : "false"); json_str(seq->move_name);
        printf(",\"frames\":[");
        for (unsigned int f = 0; f < seq->nframes; ++f) {
            MBAACC_Frame *fr = &seq->frames[f];
            bool atk = false;
            for (int h = 25; h < 33; ++h) if (fr->hitboxes[h]) atk = true;
            printf("%s[%d,%d,%d,%d]", f ? "," : "", fr->AF.duration, (atk && fr->AT) ? 1 : 0,
                   fr->AT ? fr->AT->damage : 0, fr->AF.AFJP);
        }
        printf("]}");
    }
    printf("\n]}\n");
    return 0;
}
