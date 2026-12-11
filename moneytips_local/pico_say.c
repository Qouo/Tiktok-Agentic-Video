#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <io.h>
#include <fcntl.h>
#include "picoapi.h"

#define CHECK(call) do { pico_Status result = (call); if (result != PICO_OK) { fprintf(stderr, "%s: %d\n", #call, result); return 1; } } while (0)

/* Read a short UTF8 scene on stdin and write 16 kHz mono PCM on stdout. */
int main(int argc, char **argv) {
    pico_System sys = NULL;
    pico_Engine engine = NULL;
    pico_Resource resources[2];
    pico_Retstring name;
    pico_Char *voice = (pico_Char *)"narrator";
    int size = 5000000;
    void *arena = malloc(size);
    pico_Char input[32001];
    if (argc != 3 || !arena) return 2;
    if (_setmode(_fileno(stdin), _O_BINARY) == -1 || _setmode(_fileno(stdout), _O_BINARY) == -1) return 2;
    size_t length = fread(input, 1, sizeof(input), stdin);
    if (!length || length >= sizeof(input) || ferror(stdin) || memchr(input, 0, length)) return 2;
    input[length] = 0;
    CHECK(pico_initialize(arena, size, &sys));
    CHECK(pico_createVoiceDefinition(sys, voice));
    for (int i = 0; i < 2; i++) {
        CHECK(pico_loadResource(sys, (pico_Char *)argv[i+1], &resources[i]));
        CHECK(pico_getResourceName(sys, resources[i], name));
        CHECK(pico_addResourceToVoiceDefinition(sys, voice, (pico_Char *)name));
    }
    CHECK(pico_newEngine(sys, voice, &engine));
    pico_Char *text = input;
    pico_Int16 remaining = (pico_Int16)(length + 1);
    while (remaining > 0) {
        pico_Int16 sent, count, kind;
        pico_Int16 pcm[1024];
        pico_Status state;
        CHECK(pico_putTextUtf8(engine, text, remaining, &sent));
        text += sent;
        remaining -= sent;
        do {
            state = pico_getData(engine, pcm, sizeof(pcm), &count, &kind);
            if (state != PICO_STEP_BUSY && state != PICO_STEP_IDLE) return 4;
            if (count && (kind != PICO_DATA_PCM_16BIT || fwrite(pcm, 1, count, stdout) != (size_t)count)) return 5;
        } while (state == PICO_STEP_BUSY);
    }
    if (fflush(stdout)) return 6;
    CHECK(pico_disposeEngine(sys, &engine));
    CHECK(pico_terminate(&sys));
    free(arena);
    return 0;
}
