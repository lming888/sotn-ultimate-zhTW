// SPDX-License-Identifier: AGPL-3.0-or-later
// Easy commands: a direction tapped twice and one
// button, a button alone, a button pressed twice (no character's table
// has a press twice any more; Alucard's file includes this too, so the kind
// stays); in place of the characters'
// own commands in every zh-TW build (MOD_EASY_CMD, game_mod.h: MOD_ZHTW; no
// switch of its own). Included by the character files' pl_main.c (src/ric: Richter, and with MOD_MARIA_SAT the Saturn Maria;
// src/maria: the PSP Maria), each with its own table of SimpleCmd and its own
// try function, which does the move when the game would let it (the move's
// own conditions, hearts / MP) and returns 1.
//
// The buttons are the functions' (PAD_SQUARE etc.): in play ModPadRemap
// (mods/sotn-ultimate/src/menu/pads_mod_button_setup.h) has already put a
// remapped button back on its function's bit. The single-button
// moves' buttons are named below (SC_PAD_*): each the default button of its
// action (src/dra g_ButtonMask's R2 4, L1 5, R1 6, L2 7; the character
// menu's Commands rows draw that action), the bit ModPadRemap gives a press
// of the button set up for it. A command is judged on the
// frame its button is pressed, before the player's step runs (pl_main.c's
// check_input_combo); when the move is done its button is taken out of
// g_Player.padTapped (the button's own action does not happen), else nothing
// changes and the button's own action happens on the same frame: no delay, no
// press eaten. Only the first row of the table that matches (its kind,
// button, ground / air / other) is asked; its move not done ends it, but for
// CD_TWICE.
//
// The double tap, each direction on its own (another direction between the
// two taps does not matter): pressed and let go within CMD_DTAP frames of the
// press (held 12 frames yes, 13 no; a walk is no tap), pressed
// again within CMD_DTAP frames of the let go; it holds while that second press
// is held (the button on the second press's own frame too) and ends when it
// is let go (held longer than CMD_DTAP: no first tap of another). A single
// press, at once with the button or held before it, is never a command.
//   CD_UP2 / CD_DOWN2: up / down double tapped and, on the button's frame,
//     only it held (no left / right, not the other)
//   CD_LEFT2 / CD_RIGHT2: left / right double tapped, whatever the way the
//     player faced (the PSP Maria's blade dash goes the way tapped);
//     up / down not looked at
// A button on its own:
//   CD_ONE: the button pressed; done, the press is a first press
//   CD_TWICE: the button pressed again within CMD_DTAP frames of a first
//     press (press to press: 12 yes, 13 no). Done: the double press ends (a
//     third is a first again only by its own row or action); not done: the
//     rows after it are asked, as for a first press
// A first press is a CD_ONE row's move done, or the button's own action when
// the file says so (SimpleCmdFirst; the Saturn Maria's shot and kick). Any
// press of the button ends the one before it; a press a direction row was
// met with (done or not) is no first press.
// Where: CW_GROUND PL_S_STAND / WALK / CROUCH / RUN, CW_AIR PL_S_JUMP / FALL,
// CW_OTHER any other step.
//
// Kept free of the game's headers beyond PLAYER, g_Player, PL_S_* and PAD_*.
#define CMD_DTAP 12 // as the game's own run (RicSetWalk's PL_T_8)

// (the direction kinds are g_CmdDir's indices)
enum { CD_UP2, CD_DOWN2, CD_LEFT2, CD_RIGHT2, CD_ONE, CD_TWICE };
enum { CW_GROUND = 1, CW_AIR = 2, CW_OTHER = 4, CW_ANY = 7 };
// the try functions' ids (Richter, the PSP Maria)
enum { SC_BLADE_DASH, SC_HIGH_JUMP, SC_FLAME_WHIP };
// the single-button moves (CD_ONE rows), each one button: Richter's
// 衝天 and 熾炎鞭 (src/ric pl_main.c g_RicSimpleCmd), the Saturn Maria's
// 昇龍拳 and 雷韌拳 (g_MarSatSimpleCmd), the PSP Maria's 流光旋衝 and 昇龍拳
// (src/maria pl_main.c g_MarSimpleCmd)
#define SC_PAD_RIC_HIGH_JUMP PAD_R1
#define SC_PAD_RIC_FLAME_WHIP PAD_L1
#define SC_PAD_MAR_UPPERCUT PAD_R1
#define SC_PAD_MAR_KNUCKLE PAD_L1
#define SC_PAD_MAR2_BLADE_DASH PAD_R2
#define SC_PAD_MAR2_HIGH_JUMP PAD_L2

typedef struct {
    u8 dir;     // CD_*
    u8 where;   // CW_*
    u16 button; // the function's bit (PAD_SQUARE etc.)
    u8 id;      // SC_*: what the try function is asked for
} SimpleCmd;
// per direction (up, down, left, right): rel, frames since it was let go
// after a short press (0xFF: long, or let go after a long press); held,
// frames it has been held since its press (0xFF: long); dtap, bit i its
// double tap held. first, the button of the first press pending (0: none),
// age the frames since it; met, the buttons a direction row was met with on
// this frame
typedef struct {
    u8 rel[4];
    u8 held[4];
    u8 dtap;
    u8 age;
    u16 first;
    u16 met;
} CmdTrack;
// a CmdTrack as a file's .data has it at each load (nothing pressed lately; a
// direction held through the load: a long press)
#define CMD_TRACK_INIT                                                         \
    {{0xFF, 0xFF, 0xFF, 0xFF}, {0xFF, 0xFF, 0xFF, 0xFF}, 0, 0, 0, 0}

static const u16 g_CmdDir[4] = {PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT};

// every frame, after g_Player.padTapped is made
static void SimpleCmdTrack(CmdTrack* t) {
    s32 i;

    for (i = 0; i < 4; i++) {
        if (g_Player.padHeld & ~g_Player.padPressed & g_CmdDir[i]) {
            // let go: its double tap (if held) ends; a first tap if short
            t->rel[i] = t->held[i] <= CMD_DTAP ? 0 : 0xFF;
            t->dtap &= ~(1 << i);
        } else if (g_Player.padTapped & g_CmdDir[i]) {
            t->held[i] = 0;
            if (t->rel[i] <= CMD_DTAP) {
                t->dtap |= 1 << i;
            }
        }
        if (t->rel[i] != 0xFF) {
            t->rel[i]++;
        }
        if ((g_Player.padPressed & g_CmdDir[i]) && t->held[i] != 0xFF) {
            t->held[i]++;
        }
    }
    // a first press CMD_DTAP frames old is over (press to press: 12 yes)
    if (t->first && ++t->age > CMD_DTAP) {
        t->first = 0;
    }
    t->met = 0;
}

// the button's own action done as a first press (after the check of its
// frame), unless a direction row was met with it
static void SimpleCmdFirst(CmdTrack* t, s32 button) {
    if (!(t->met & button)) {
        t->first = button;
        t->age = 0;
    }
}

// at check_input_combo: the first of the n commands whose button is pressed
// now, where the player is, asked of tryMove; returns its id when done (its
// button taken out of padTapped), else -1
static s32 SimpleCmdCheck(CmdTrack* t, const SimpleCmd* table, s32 n,
                          s32 (*tryMove)(s32 id)) {
    s32 where, dir, k, done;
    u16 second;

    switch (PLAYER.step) {
    case PL_S_STAND:
    case PL_S_WALK:
    case PL_S_CROUCH:
    case PL_S_RUN:
        where = CW_GROUND;
        break;
    case PL_S_JUMP:
    case PL_S_FALL:
        where = CW_AIR;
        break;
    default:
        where = CW_OTHER;
    }
    // any press of a button ends its first press (a second only now)
    second = t->first & g_Player.padTapped;
    t->first &= ~g_Player.padTapped;
    dir = g_Player.padPressed & (PAD_UP | PAD_DOWN | PAD_LEFT | PAD_RIGHT);
    for (; n > 0; n--, table++) {
        if (!(g_Player.padTapped & table->button) || !(table->where & where)) {
            continue;
        }
        k = table->dir;
        if (k == CD_TWICE) {
            if (!(second & table->button)) {
                continue;
            }
        } else if (k < CD_ONE) {
            // up / down: only it held; left / right: as tapped
            if (!(t->dtap & (1 << k)) || (k < CD_LEFT2 && dir != g_CmdDir[k])) {
                continue;
            }
        }
        done = tryMove(table->id);
        if (k == CD_TWICE && !done) {
            // a first press then: the rows after it
            continue;
        }
        if (k < CD_ONE) {
            t->met |= table->button;
        } else if (k == CD_ONE && done) {
            SimpleCmdFirst(t, table->button);
        }
        // the first command pressed is the one: its move not done (its
        // conditions, too few hearts / MP) leaves the button's own action,
        // not another command of the button
        if (!done) {
            return -1;
        }
        g_Player.padTapped &= ~table->button;
        return table->id;
    }
    return -1;
}
