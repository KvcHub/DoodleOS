/* doodle-avscan — Doodle Antivirus's signature engine: ClamAV's libclamav, driven by doodle-avd.
 *
 * Talks over stdin/stdout so it can live in its own locked-down process (see sandbox.h):
 *   out  {"ready":true,"engine":"ClamAV 1.4.2","signatures":8700000,"db_version":27500,"db_time":1765400000}
 *        or {"ready":false,"error":"…"} and exit 2
 *   in   a file path, ended by a NUL byte
 *   out  {"result":"clean"} | {"result":"virus","name":"Win.Trojan.Agent-1"} | {"result":"error","error":"…"}
 * End of input ends the program (doodle-avd closes it after a few idle minutes to give back the memory the
 * signatures take). Definitions come from freshclam in /var/lib/clamav (DOODLE_AV_DB overrides, for tests).
 *
 * ClamAV is © Cisco Systems and its contributors, GPL-2.0; this program links to it and is likewise
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include <clamav.h>
#include <dirent.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include "sandbox.h"

static char scratch[] = "/tmp/doodle-avscan-XXXXXX";

static void json_str(FILE *o, const char *s) {
    fputc('"', o);
    for (const unsigned char *p = (const unsigned char *)(s ? s : ""); *p; p++) {
        if (*p == '"' || *p == '\\') fprintf(o, "\\%c", *p);
        else if (*p < 0x20) fprintf(o, "\\u%04x", *p);
        else fputc(*p, o);
    }
    fputc('"', o);
}

static void fail(const char *what, cl_error_t e) {
    printf("{\"ready\":false,\"error\":");
    char msg[512];
    snprintf(msg, sizeof msg, "%s: %s", what, cl_strerror(e));
    json_str(stdout, msg);
    printf("}\n");
    fflush(stdout);
    rmdir(scratch);
    exit(2);
}

/* Removes whatever libclamav left in the scratch folder (it extracts archives there, including nested ones). */
static void tidy_fd(int dfd, int depth) {
    DIR *d = fdopendir(dfd);
    if (!d) {
        close(dfd);
        return;
    }
    struct dirent *e;
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.' && (!e->d_name[1] || (e->d_name[1] == '.' && !e->d_name[2]))) continue;
        if (unlinkat(dirfd(d), e->d_name, 0) != 0 && (errno == EISDIR || errno == EPERM) && depth < 24) {
            int sub = openat(dirfd(d), e->d_name, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            if (sub >= 0) tidy_fd(sub, depth + 1);
            unlinkat(dirfd(d), e->d_name, AT_REMOVEDIR);
        }
    }
    closedir(d);
}

static void tidy(void) {
    int fd = open(scratch, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
    if (fd >= 0) tidy_fd(fd, 0);
}

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    if (!mkdtemp(scratch)) {
        printf("{\"ready\":false,\"error\":\"no scratch folder\"}\n");
        return 2;
    }
    cl_error_t e = cl_init(CL_INIT_DEFAULT);
    if (e != CL_SUCCESS) fail("init", e);
    struct cl_engine *engine = cl_engine_new();
    if (!engine) fail("engine", CL_EMEM);

    /* Limits as clamd ships them, a little tighter on time so a crafted file can't stall the queue. */
    cl_engine_set_num(engine, CL_ENGINE_MAX_SCANSIZE, 400LL << 20);
    cl_engine_set_num(engine, CL_ENGINE_MAX_FILESIZE, 200LL << 20);
    cl_engine_set_num(engine, CL_ENGINE_MAX_RECURSION, 17);
    cl_engine_set_num(engine, CL_ENGINE_MAX_FILES, 10000);
    cl_engine_set_num(engine, CL_ENGINE_MAX_SCANTIME, 120000);
    cl_engine_set_num(engine, CL_ENGINE_PCRE_MAX_FILESIZE, 100LL << 20);
    cl_engine_set_str(engine, CL_ENGINE_TMPDIR, scratch);

    const char *db = getenv("DOODLE_AV_DB");
    if (!db || !*db) db = cl_retdbdir();
    unsigned int sigs = 0;
    e = cl_load(db, engine, &sigs, CL_DB_STDOPT);
    if (e != CL_SUCCESS) fail("definitions", e);
    e = cl_engine_compile(engine);
    if (e != CL_SUCCESS) fail("compile", e);

    /* Signatures are in memory: from here on nothing but reading files and answering. Without the cage it doesn't
     * open a single file: Doodle Antivirus then shows this engine as off rather than run it unprotected. */
    if (doodle_lockdown(scratch, 0) != 0) {
        printf("{\"ready\":false,\"error\":\"couldn't lock itself down (seccomp), so it won't open files\"}\n");
        fflush(stdout);
        return 2;
    }

    int err = 0;
    long long dbv = (long long)cl_engine_get_num(engine, CL_ENGINE_DB_VERSION, &err);
    long long dbt = (long long)cl_engine_get_num(engine, CL_ENGINE_DB_TIME, &err);
    printf("{\"ready\":true,\"engine\":");
    char ver[96];
    snprintf(ver, sizeof ver, "ClamAV %s", cl_retver());
    json_str(stdout, ver);
    printf(",\"signatures\":%u,\"db_version\":%lld,\"db_time\":%lld}\n", sigs, dbv, dbt);
    fflush(stdout);

    struct cl_scan_options opts;
    memset(&opts, 0, sizeof opts);
    opts.parse = ~0U;                                 /* every format libclamav understands */
    opts.general = CL_SCAN_GENERAL_HEURISTICS;
    opts.heuristic = 0; /* no blanket alarms (every macro, every encrypted zip): doodle-avheur judges those in context */

    char *path = NULL;
    size_t cap = 0;
    ssize_t n;
    while ((n = getdelim(&path, &cap, '\0', stdin)) > 0) {
        if (path[n - 1] == '\0') n--;
        path[n] = '\0';
        const char *virname = NULL;
        unsigned long scanned = 0;
        e = cl_scanfile(path, &virname, &scanned, engine, &opts);
        if (e == CL_VIRUS) {
            printf("{\"result\":\"virus\",\"name\":");
            json_str(stdout, virname);
            printf("}\n");
        } else if (e == CL_CLEAN) {
            printf("{\"result\":\"clean\"}\n");
        } else {
            printf("{\"result\":\"error\",\"error\":");
            json_str(stdout, cl_strerror(e));
            printf("}\n");
        }
        if (fflush(stdout)) break;
        tidy();
    }
    free(path);
    cl_engine_free(engine);
    tidy();
    rmdir(scratch);
    return 0;
}
