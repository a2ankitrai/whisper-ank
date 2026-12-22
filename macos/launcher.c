/*
 * WisperAnk.app's main executable.
 *
 * macOS grants permissions (Accessibility, Input Monitoring, Microphone) to
 * the program a process is running. A shell script that exec's Python would
 * run a *different* program than the one the user allowed in System
 * Settings, so the grant would never apply. Instead this launcher loads
 * Python into its own process: the code listening for the hotkey is
 * WisperAnk itself.
 *
 * build_app.sh compiles it with wisperank_paths.h, which defines REPO,
 * SITE_PACKAGES and LIBPYTHON for this install.
 */
#include <dlfcn.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

#include "wisperank_paths.h"

#define LOG_FILE "dictation.log"
#define LOG_MAX_BYTES 5000000
/* Set for the app; helper processes Python starts from sys.executable
 * (e.g. multiprocessing) inherit it and run as plain Python. */
#define STARTED_ENV "WISPERANK_STARTED"

typedef int (*py_main_fn)(int, char **);

static void repair_alert(void) {
    system("osascript -e 'display alert \"WisperAnk needs a quick repair\" "
           "message \"The Python it uses was updated or removed. Run the "
           "WisperAnk install command again (see the README) to fix it.\"' "
           ">/dev/null 2>&1");
}

int main(int argc, char **argv) {
    int helper = getenv(STARTED_ENV) != NULL;

    if (!helper) {
        if (chdir(REPO) != 0) {
            return 1;
        }
        /* Keep the log from growing forever: start a new one past 5 MB. */
        struct stat st;
        if (stat(LOG_FILE, &st) == 0 && st.st_size > LOG_MAX_BYTES) {
            rename(LOG_FILE, LOG_FILE ".1");
        }
        int fd = open(LOG_FILE, O_WRONLY | O_CREAT | O_APPEND, 0644);
        if (fd >= 0) {
            dup2(fd, STDOUT_FILENO);
            dup2(fd, STDERR_FILENO);
            close(fd);
        }
        setenv("PYTHONPATH", SITE_PACKAGES ":" REPO, 1);
        setenv("PYTHONUNBUFFERED", "1", 1);
        setenv(STARTED_ENV, "1", 1);
    }

    void *lib = dlopen(LIBPYTHON, RTLD_NOW | RTLD_GLOBAL);
    py_main_fn py_main = lib ? (py_main_fn)dlsym(lib, "Py_BytesMain") : NULL;
    if (py_main == NULL) {
        fprintf(stderr, "❌ WisperAnk can't load its Python (%s): %s\n"
                        "   Run the installer again.\n", LIBPYTHON, dlerror());
        if (!helper) {
            repair_alert();
        }
        return 1;
    }

    if (helper) {
        return py_main(argc, argv);
    }

    /* python dictation.py <options passed to the app> */
    char **args = calloc((size_t)argc + 2, sizeof(char *));
    if (args == NULL) {
        return 1;
    }
    args[0] = argv[0];
    args[1] = "dictation.py";
    for (int i = 1; i < argc; i++) {
        args[i + 1] = argv[i];
    }
    return py_main(argc + 1, args);
}
