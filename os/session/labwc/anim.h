/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef LABWC_ANIM_H
#define LABWC_ANIM_H
#include <stdbool.h>

struct server;
struct output;
struct view;
struct workspace;

/* DoodleOS: windows that move softly, and workspaces that follow the fingers. All of it is off when rc.anim_ms is 0. */
void anim_open(struct view *view);                          /* just mapped: new, or back from the Dock */
void anim_close(struct view *view, bool client_request);    /* about to be unmapped: closed, or minimized */
void anim_resize(struct view *view);                        /* about to be maximized, snapped or put back */
void anim_forget(struct view *view);
void anim_tick(struct server *server);                      /* before every frame */
void anim_finish_all(struct server *server);
void anim_backdrop(struct server *server);                  /* what's behind everything: DOODLE_BACKGROUND, DOODLE_PICTURE */
void anim_first_picture(struct output *output);             /* call before a screen is turned on */
void anim_shutdown(struct server *server);                  /* logging out: the mouse is gone already */

void anim_workspace(struct server *server, struct workspace *from, struct workspace *to);
bool anim_workspace_dragging(void);
/* how far the fingers went towards the next workspace (negative: the one before), 1 is a whole screen */
void anim_workspace_drag(struct server *server, double amount);
void anim_workspace_drop(struct server *server, double speed, bool cancelled);

/* Three and four fingers. True: it's ours, applications don't get it. */
bool swipe_begin(struct server *server, unsigned int fingers);
bool swipe_update(struct server *server, double dx, double dy, unsigned int msec);
bool swipe_end(struct server *server, bool cancelled);
bool pinch_begin(struct server *server, unsigned int fingers);
bool pinch_update(struct server *server, double scale);
bool pinch_end(struct server *server);
#endif
