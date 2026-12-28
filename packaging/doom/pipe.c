// Doom with no window: frames out of stdout, keys in from stdin.
//
// Joins doomgeneric (Doom's C source, GPL 2 or later, fetched by build.py;
// not in this repository) to whatever starts it. In lockstep, a frame at a
// time, so it needs no clock, no threads and nothing of the platform's:
//
//   out: a frame, 320 x 200 x 4 bytes (blue, green, red, unused), row by row
//   in:  a byte, how many keys changed; then for each, two bytes: 1 pressed
//        or 0 let go, and the key (doomkeys.h, or a small letter)
//
// Each answer runs one of Doom's ticks (1/35 s): ask 35 times a second, or
// don't, and it waits. stdin closed (the game's gone): it stops. Doom's own
// messages go to stderr.
//
// Copyright (C) 2026 Nick Harding. GPL 3 or later, as the rest of the game.

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "doomgeneric.h"
#include "doomtype.h"
#include "i_system.h"

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#define dup _dup
#define dup2 _dup2
#define fdopen _fdopen
#else
#include <unistd.h>
#endif

#define WIDTH 320
#define HEIGHT 200

static FILE *frames;
static unsigned char keys[255][2];
static int key_count, key_next;
static uint32_t clock_ms;

static void stop(void) { _Exit(0); }

static void draw(void)
{
    int count;

    if (fwrite(DG_ScreenBuffer, 4, WIDTH * HEIGHT, frames) != WIDTH * HEIGHT || fflush(frames))
        stop();
    count = getchar();
    if (count == EOF || fread(keys, 2, count, stdin) != (size_t)count)
        stop();
    key_count = count;
    key_next = 0;
}

static int get_key(int *pressed, unsigned char *key)
{
    if (key_next >= key_count)
        return 0;
    *pressed = keys[key_next][0];
    *key = keys[key_next][1];
    key_next++;
    return 1;
}

// Doom sleeps till its next tick: time passes at once.
static void sleep_ms(uint32_t ms) { clock_ms += ms; }
static uint32_t get_ticks(void) { return clock_ms; }
static void set_title(const char *title) { (void)title; }

int main(int argc, char **argv)
{
    // stdout is the frames' alone: Doom's printf goes to stderr.
    fflush(stdout);
    frames = fdopen(dup(1), "wb");
    dup2(2, 1);
#ifdef _WIN32
    _setmode(_fileno(frames), _O_BINARY);
    _setmode(_fileno(stdin), _O_BINARY);
#endif
    setvbuf(stdout, NULL, _IONBF, 0);
    if (!frames)
        return 1;
    // doomgeneric's I_Quit returns and its I_Error loops for ever: both run
    // these first.
    I_AtExit(stop, true);
    dg_Create(WIDTH, HEIGHT, draw, sleep_ms, get_ticks, get_key, set_title);
    return dg_main(argc, argv);
}
