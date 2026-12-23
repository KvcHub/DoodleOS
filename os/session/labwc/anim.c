// SPDX-License-Identifier: GPL-2.0-only
/*
 * DoodleOS: windows that open, close, minimize and change size softly, and workspaces that slide and follow the
 * fingers on a touchpad.
 *
 * A window is never really scaled. What moves is a "ghost": a copy of the pieces on the screen (they share their
 * buffers, so it costs no memory), while the real window is see-through underneath and keeps working. At the end the
 * ghost is gone and the real window is there, exactly as labwc put it.
 */
#define _POSIX_C_SOURCE 200809L
#include <wlr/backend/headless.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/render/pass.h>
#include <wlr/render/wlr_texture.h>
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_scene.h>
#include "anim.h"
#include "common/mem.h"
#include "common/spawn.h"
#include "buffer.h"
#include "config/rcxml.h"
#include "img/img-png.h"
#include "labwc.h"
#include "session-lock.h"
#include "ssd.h"
#include "view.h"
#include "workspaces.h"

#define MANY 512

enum kind { OPEN, RESTORE, CLOSE, MINIMIZE, RESIZE };

struct piece {
	struct wlr_scene_node *node;     /* in the ghost */
	struct wlr_scene_node *of;       /* in the window; only compared, never followed, once the window may be gone */
	int x, y, w, h;                  /* from the window's corner */
	float color[4];
};

struct ghost {
	struct wl_list link;
	struct view *view;               /* NULL once the window is on its own again */
	enum kind kind;
	struct wlr_scene_tree *tree;
	struct wl_listener destroy;
	struct piece *pieces;
	int count;
	struct wlr_box box;              /* the window with its title bar, when it started */
	double tx, ty;                   /* where a minimized window goes: the middle of the bottom edge, the Dock */
	double start, ms;
};

/* Colours of rectangles that are see-through for a moment (buffers have an opacity of their own) */
struct faded {
	struct wlr_scene_rect *rect;
	float color[4];
};

static struct wl_list ghosts = {&ghosts, &ghosts};   /* usable from the first window on */
static struct faded *faded;
static int faded_count;
static struct wl_event_source *timer;
static bool leaving;

static struct {
	bool active, dragging;
	struct workspace *from, *to;     /* "to" is NULL at either end of the row */
	int dir;
	double p, start_p, end_p, start;
} ws;

static double
now_ms(void)
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000.0 + t.tv_nsec / 1e6;
}

static double
ease(double p)
{
	p = 1 - (p < 0 ? 0 : p > 1 ? 1 : p);
	return 1 - p * p * p;
}

static double
mix(double a, double b, double p)
{
	return a + (b - a) * p;
}

static bool
wanted(struct server *server)
{
	return rc.anim_ms > 0 && !leaving && !(server->session_lock_manager && server->session_lock_manager->locked);
}

static void
want_frames(struct server *server)
{
	struct output *output;
	wl_list_for_each(output, &server->outputs, link) {
		if (output_is_usable(output)) {
			wlr_output_schedule_frame(output->wlr_output);
		}
	}
}

/* ---------------------------------------------------------------- see-through */
static void
fade_node(struct wlr_scene_node *node, float alpha)
{
	if (node->type == WLR_SCENE_NODE_TREE) {
		struct wlr_scene_node *child;
		wl_list_for_each(child, &wlr_scene_tree_from_node(node)->children, link) {
			fade_node(child, alpha);
		}
	} else if (node->type == WLR_SCENE_NODE_BUFFER) {
		wlr_scene_buffer_set_opacity(wlr_scene_buffer_from_node(node), alpha);
	} else {
		struct wlr_scene_rect *rect = wlr_scene_rect_from_node(node);
		int i = 0;
		while (i < faded_count && faded[i].rect != rect) {
			i++;
		}
		if (alpha >= 1) {
			if (i < faded_count) {
				wlr_scene_rect_set_color(rect, faded[i].color);
				faded[i] = faded[--faded_count];
			}
			return;
		}
		if (i == faded_count) {
			faded = xrealloc(faded, (faded_count + 1) * sizeof(*faded));
			faded[i].rect = rect;
			memcpy(faded[i].color, rect->color, sizeof(rect->color));
			faded_count++;
		}
		float c[4];
		for (int k = 0; k < 4; k++) {
			c[k] = faded[i].color[k] * alpha;
		}
		wlr_scene_rect_set_color(rect, c);
	}
}

/* ---------------------------------------------------------------- ghosts of windows */
static void
collect(struct wlr_scene_node *node, int x, int y, struct piece *out, int *n, bool top)
{
	if ((!top && !node->enabled) || *n >= MANY) {
		return;
	}
	if (!top) {
		x += node->x;
		y += node->y;
	}
	if (node->type == WLR_SCENE_NODE_TREE) {
		struct wlr_scene_node *child;
		wl_list_for_each(child, &wlr_scene_tree_from_node(node)->children, link) {
			collect(child, x, y, out, n, false);
		}
		return;
	}
	struct piece p = { .of = node, .x = x, .y = y };
	if (node->type == WLR_SCENE_NODE_RECT) {
		struct wlr_scene_rect *rect = wlr_scene_rect_from_node(node);
		p.w = rect->width;
		p.h = rect->height;
		memcpy(p.color, rect->color, sizeof(p.color));
		for (int i = 0; i < faded_count; i++) {
			if (faded[i].rect == rect) {
				memcpy(p.color, faded[i].color, sizeof(p.color));
			}
		}
	} else {
		struct wlr_scene_buffer *b = wlr_scene_buffer_from_node(node);
		if (!b->buffer) {
			return;
		}
		p.w = b->dst_width;
		p.h = b->dst_height;
		if (!p.w || !p.h) {
			bool turned = b->transform & WL_OUTPUT_TRANSFORM_90;
			p.w = turned ? b->buffer->height : b->buffer->width;
			p.h = turned ? b->buffer->width : b->buffer->height;
		}
	}
	if (p.w > 0 && p.h > 0) {
		out[(*n)++] = p;
	}
}

static bool
no_input(struct wlr_scene_buffer *buffer, double *sx, double *sy)
{
	return false;
}

/* Copies what the window shows now. Most of the time only the buffers are new. */
static void
look(struct ghost *g)
{
	struct piece *now = znew_n(struct piece, MANY);
	int n = 0;
	collect(&g->view->scene_tree->node, 0, 0, now, &n, true);
	bool same = n == g->count;
	for (int i = 0; same && i < n; i++) {
		same = now[i].of == g->pieces[i].of;
	}
	if (same) {
		for (int i = 0; i < n; i++) {
			now[i].node = g->pieces[i].node;
		}
	} else {
		struct wlr_scene_node *child, *tmp;
		wl_list_for_each_safe(child, tmp, &g->tree->children, link) {
			wlr_scene_node_destroy(child);
		}
	}
	for (int i = 0; i < n; i++) {
		struct piece *p = &now[i];
		if (p->of->type == WLR_SCENE_NODE_RECT) {
			if (!same) {
				struct wlr_scene_rect *rect = wlr_scene_rect_create(g->tree, p->w, p->h, p->color);
				p->node = rect ? &rect->node : NULL;
			}
			continue;
		}
		struct wlr_scene_buffer *from = wlr_scene_buffer_from_node(p->of);
		struct wlr_scene_buffer *to = same && p->node ? wlr_scene_buffer_from_node(p->node) : NULL;
		if (!same) {
			to = wlr_scene_buffer_create(g->tree, from->buffer);
			if (to) {
				to->point_accepts_input = no_input;
			}
		} else if (to && to->buffer != from->buffer) {
			wlr_scene_buffer_set_buffer(to, from->buffer);
		}
		p->node = to ? &to->node : NULL;
		if (to) {
			wlr_scene_buffer_set_source_box(to, &from->src_box);
			wlr_scene_buffer_set_transform(to, from->transform);
			wlr_scene_buffer_set_filter_mode(to, WLR_SCALE_FILTER_BILINEAR);
		}
	}
	free(g->pieces);
	g->pieces = now;
	g->count = n;
}

/* Puts every piece where it belongs when the window's middle is at cx, cy */
static void
draw(struct ghost *g, double cx, double cy, double sx, double sy, float alpha)
{
	double mx = g->box.x + g->box.width / 2.0, my = g->box.y + g->box.height / 2.0;
	for (int i = 0; i < g->count; i++) {
		struct piece *p = &g->pieces[i];
		if (!p->node) {
			continue;
		}
		/* both edges are rounded, so neighbours keep touching */
		int x0 = round(cx + (p->x - mx) * sx), x1 = round(cx + (p->x + p->w - mx) * sx);
		int y0 = round(cy + (p->y - my) * sy), y1 = round(cy + (p->y + p->h - my) * sy);
		int w = x1 - x0 > 0 ? x1 - x0 : 1, h = y1 - y0 > 0 ? y1 - y0 : 1;
		wlr_scene_node_set_position(p->node, x0, y0);
		if (p->node->type == WLR_SCENE_NODE_RECT) {
			float c[4];
			for (int k = 0; k < 4; k++) {
				c[k] = p->color[k] * alpha;
			}
			wlr_scene_rect_set_size(wlr_scene_rect_from_node(p->node), w, h);
			wlr_scene_rect_set_color(wlr_scene_rect_from_node(p->node), c);
		} else {
			wlr_scene_buffer_set_dest_size(wlr_scene_buffer_from_node(p->node), w, h);
			wlr_scene_buffer_set_opacity(wlr_scene_buffer_from_node(p->node), alpha);
		}
	}
}

static void
ghost_gone(struct wl_listener *listener, void *data)
{
	struct ghost *g = wl_container_of(listener, g, destroy);
	if (g->view) {
		fade_node(&g->view->scene_tree->node, 1);
	}
	wl_list_remove(&g->destroy.link);
	wl_list_remove(&g->link);
	free(g->pieces);
	free(g);
}

static void
ghost_end(struct ghost *g)
{
	wlr_scene_node_destroy(&g->tree->node);              /* calls ghost_gone */
}

static void
end_for(struct view *view)
{
	struct ghost *g, *tmp;
	wl_list_for_each_safe(g, tmp, &ghosts, link) {
		if (g->view == view) {
			ghost_end(g);
		}
	}
}

static int
too_long(void *data)
{
	anim_finish_all(data);                               /* a screen that's off draws no frames */
	return 0;
}

static void
alarm_in(struct server *server, int ms)
{
	if (!timer) {
		timer = wl_event_loop_add_timer(server->wl_event_loop, too_long, server);
	}
	wl_event_source_timer_update(timer, ms);
}

static bool
on_screen(struct view *view)
{
	return view->workspace == view->server->workspaces.current || view->visible_on_all_workspaces
		|| view_is_always_on_top(view);
}

static struct ghost *
ghost_new(struct view *view, enum kind kind, double ms)
{
	struct server *server = view->server;
	if (!ghosts.next) {
		wl_list_init(&ghosts);
	}
	end_for(view);
	if (!wanted(server) || !output_is_usable(view->output) || !on_screen(view)) {
		return NULL;
	}
	struct ghost *g = znew(*g);
	g->view = view;
	g->kind = kind;
	g->tree = wlr_scene_tree_create(view->scene_tree->node.parent);
	if (!g->tree) {
		free(g);
		return NULL;
	}
	wl_list_insert(&ghosts, &g->link);
	g->destroy.notify = ghost_gone;
	wl_signal_add(&g->tree->node.events.destroy, &g->destroy);
	wlr_scene_node_place_above(&g->tree->node, &view->scene_tree->node);
	wlr_scene_node_set_position(&g->tree->node, view->scene_tree->node.x, view->scene_tree->node.y);
	struct border m = ssd_thickness(view);
	int h = view_effective_height(view, /* use_pending */ false);
	g->box = (struct wlr_box){ -m.left, -m.top, view->current.width + m.left + m.right, h + m.top + m.bottom };
	struct wlr_box screen;
	wlr_output_layout_get_box(server->output_layout, view->output->wlr_output, &screen);
	g->tx = screen.x + screen.width / 2.0 - g->tree->node.x;
	g->ty = screen.y + screen.height - 30.0 - g->tree->node.y;
	g->start = now_ms();
	g->ms = ms * rc.anim_ms / 180.0;
	look(g);
	want_frames(server);
	alarm_in(server, 1500);
	return g;
}

/* True: it's over */
static bool
ghost_tick(struct ghost *g, double now)
{
	double t = (now - g->start) / g->ms, p = ease(t);
	if (t >= 1) {
		return true;
	}
	if (g->kind == OPEN || g->kind == RESTORE) {
		struct view *v = g->view;                    /* it may still be finding its place and size */
		wlr_scene_node_set_position(&g->tree->node, v->scene_tree->node.x, v->scene_tree->node.y);
		struct border m = ssd_thickness(v);
		g->box = (struct wlr_box){ -m.left, -m.top, v->current.width + m.left + m.right,
			view_effective_height(v, false) + m.top + m.bottom };
		look(g);
		fade_node(&v->scene_tree->node, 0);
	}
	double cx = g->box.x + g->box.width / 2.0, cy = g->box.y + g->box.height / 2.0;
	switch (g->kind) {
	case OPEN: {
		double s = mix(0.92, 1, p);
		draw(g, cx, cy, s, s, p);
		break;
	}
	case CLOSE: {
		double s = mix(1, 0.94, p);
		draw(g, cx, cy, s, s, 1 - p);
		break;
	}
	case RESTORE:
	case MINIMIZE: {
		double q = g->kind == MINIMIZE ? p : 1 - p, s = mix(1, 0.12, q);
		draw(g, mix(cx, g->tx, q), mix(cy, g->ty, q), s, s, q < 0.5 ? 1 : 2 - 2 * q);
		break;
	}
	case RESIZE: {
		struct view *v = g->view;
		struct border m = ssd_thickness(v);
		double w = v->pending.width + m.left + m.right, h = v->pending.height + m.top + m.bottom;
		double x = v->pending.x - m.left - g->tree->node.x, y = v->pending.y - m.top - g->tree->node.y;
		draw(g, mix(cx, x + w / 2, p), mix(cy, y + h / 2, p), mix(1, w / g->box.width, p),
			mix(1, h / g->box.height, p), p < 0.6 ? 1 : (1 - p) / 0.4);
		fade_node(&v->scene_tree->node, p < 0.6 ? p / 0.6 : 1);   /* one of the two is always solid: nothing shines through */
		break;
	}
	}
	return false;
}

void
anim_open(struct view *view)
{
	bool back = view->been_mapped;
	struct ghost *g = ghost_new(view, back ? RESTORE : OPEN, back ? 220 : 180);
	if (g) {
		ghost_tick(g, g->start);
	}
}

void
anim_close(struct view *view, bool client_request)
{
	struct ghost *g = ghost_new(view, client_request ? CLOSE : MINIMIZE, client_request ? 140 : 240);
	if (g) {
		g->view = NULL;
		ghost_tick(g, g->start);
	}
}

void
anim_resize(struct view *view)
{
	if (!view->mapped || view->server->input_mode != LAB_INPUT_STATE_PASSTHROUGH || view->shaded) {
		end_for(view);
		return;
	}
	struct ghost *g = ghost_new(view, RESIZE, 200);
	if (g && (g->box.width < 1 || g->box.height < 1)) {
		ghost_end(g);
	}
}

void
anim_forget(struct view *view)
{
	if (ghosts.next) {
		end_for(view);
	}
}

/* ---------------------------------------------------------------- workspaces */
static void
place_tree(struct workspace *w, double x, float alpha)
{
	if (!w) {
		return;
	}
	wlr_scene_node_set_position(&w->tree->node, (int)round(x), 0);
	if (alpha < 1 || faded_count) {
		fade_node(&w->tree->node, alpha);
	}
}

static void
ws_draw(struct server *server)
{
	struct wlr_box all;
	wlr_output_layout_get_box(server->output_layout, NULL, &all);
	if (wl_list_length(&server->outputs) > 1) {          /* sliding would cross the other screens */
		if (ws.to) {
			place_tree(ws.from, 0, 1 - ws.p);
			place_tree(ws.to, 0, ws.p);
		}
		return;
	}
	place_tree(ws.from, -ws.dir * all.width * ws.p, 1);
	place_tree(ws.to, ws.dir * all.width * (1 - ws.p), 1);
}

static void
ws_show(struct workspace *w, double x, bool on)
{
	if (w) {
		wlr_scene_node_set_position(&w->tree->node, x, 0);
		struct wlr_scene_node *child;
		wl_list_for_each(child, &w->tree->children, link) {
			fade_node(child, 1);
		}
		wlr_scene_node_set_enabled(&w->tree->node, on);
	}
}

static void
ws_end(struct server *server)
{
	if (!ws.active) {
		return;
	}
	ws.active = ws.dragging = false;
	ws_show(ws.from, 0, ws.from == server->workspaces.current);
	ws_show(ws.to, 0, ws.to == server->workspaces.current);
	ws.from = ws.to = NULL;
	if (!leaving) {
		cursor_update_focus(server);
	}
}

static void
ws_run(struct server *server, double to)
{
	ws.dragging = false;
	ws.start_p = ws.p;
	ws.end_p = to;
	ws.start = now_ms();
	want_frames(server);
	alarm_in(server, 1500);
}

static int
place_of(struct server *server, struct workspace *w)
{
	struct workspace *o;
	int i = 0;
	wl_list_for_each(o, &server->workspaces.all, link) {
		if (o == w) {
			return i;
		}
		i++;
	}
	return -1;
}

void
anim_workspace(struct server *server, struct workspace *from, struct workspace *to)
{
	if (ws.active && ws.from == from && ws.to == to) {   /* the fingers brought it here, it only has to arrive */
		wlr_scene_node_set_enabled(&from->tree->node, true);
		return;
	}
	ws_end(server);
	if (!wanted(server)) {
		return;
	}
	ws.active = true;
	ws.from = from;
	ws.to = to;
	ws.dir = place_of(server, to) > place_of(server, from) ? 1 : -1;
	ws.p = 0;
	wlr_scene_node_set_enabled(&from->tree->node, true);
	ws_draw(server);
	ws_run(server, 1);
}

bool
anim_workspace_dragging(void)
{
	return ws.active;
}

void
anim_workspace_drag(struct server *server, double amount)
{
	struct workspace *current = server->workspaces.current;
	if (ws.active && !ws.dragging) {
		ws_end(server);
	}
	int dir = amount < 0 ? -1 : 1;
	if (!ws.active || dir != ws.dir) {
		ws_end(server);
		struct wl_list *l = dir > 0 ? current->link.next : current->link.prev;
		struct workspace *next = wl_container_of(l, next, link);
		ws.active = ws.dragging = true;
		ws.dir = dir;
		ws.from = current;
		ws.to = l == &server->workspaces.all ? NULL : next;
		if (ws.to) {
			wlr_scene_node_set_enabled(&ws.to->tree->node, true);
		}
	}
	double p = fabs(amount);
	ws.p = ws.to ? (p > 1 ? 1 : p) : 0.08 * (1 - exp(-3 * p));       /* nothing there: it gives a little */
	ws_draw(server);
	want_frames(server);
}

void
anim_workspace_drop(struct server *server, double speed, bool cancelled)
{
	if (!ws.active || !ws.dragging) {
		return;
	}
	bool go = ws.to && !cancelled && (speed * ws.dir > 0.4 || (ws.p > 0.35 && speed * ws.dir > -0.4));
	struct workspace *to = ws.to;
	ws_run(server, go ? 1 : 0);
	if (go) {
		workspaces_switch_to(to, /* update_focus */ true);
	}
}

/* ---------------------------------------------------------------- every frame */
/*
 * The screen is black until something is on it. DoodleOS starts with a light screen and its logo in the middle, so the
 * same is behind everything here: from the start-up picture to the desktop nothing flashes.
 */
static struct wlr_scene_buffer *picture;
static struct wlr_scene_tree *backdrop;
static float backdrop_color[4];

void
anim_backdrop(struct server *server)
{
	const char *color = getenv("DOODLE_BACKGROUND"), *file = getenv("DOODLE_PICTURE");
	unsigned int r, g, b;
	if (!color || sscanf(color, "#%2x%2x%2x", &r, &g, &b) != 3) {
		return;
	}
	float c[4] = { r / 255.0f, g / 255.0f, b / 255.0f, 1 };
	memcpy(backdrop_color, c, sizeof(c));
	backdrop = wlr_scene_tree_create(&server->scene->tree);
	if (!backdrop) {
		return;
	}
	struct wlr_scene_rect *paper = wlr_scene_rect_create(backdrop, 60000, 60000, c);
	if (paper) {
		wlr_scene_node_set_position(&paper->node, -30000, -30000);
	}
	struct lab_data_buffer *image = file ? img_png_load(file) : NULL;
	if (image) {
		picture = wlr_scene_buffer_create(backdrop, &image->base);
		wlr_buffer_drop(&image->base);
	}
}

/* Turning a screen on shows an empty, black picture until the first real one is ready. This makes the first one real. */
void
anim_first_picture(struct output *output)
{
	struct wlr_output *screen = output->wlr_output;
	/* Not for screens that exist only in memory (Second Screen, labwc's VirtualOutputAdd): nobody sees their first frame */
	if (!backdrop || wlr_output_is_headless(screen) || !screen->renderer || !screen->allocator) {
		return;
	}
	struct wlr_render_pass *pass = wlr_output_begin_render_pass(screen, &output->pending, NULL, NULL);
	if (!pass) {
		return;
	}
	int w, h;
	if (output->pending.committed & WLR_OUTPUT_STATE_MODE) {
		bool listed = output->pending.mode_type == WLR_OUTPUT_STATE_MODE_FIXED;
		w = listed ? output->pending.mode->width : output->pending.custom_mode.width;
		h = listed ? output->pending.mode->height : output->pending.custom_mode.height;
	} else {
		w = screen->width;
		h = screen->height;
	}
	wlr_render_pass_add_rect(pass, &(struct wlr_render_rect_options){
		.box = { 0, 0, w, h },
		.color = { backdrop_color[0], backdrop_color[1], backdrop_color[2], 1 },
	});
	struct wlr_texture *texture = picture ? wlr_texture_from_buffer(screen->renderer, picture->buffer) : NULL;
	if (texture) {
		wlr_render_pass_add_texture(pass, &(struct wlr_render_texture_options){
			.texture = texture,
			.dst_box = { (w - (int)texture->width) / 2, (int)(h * 0.42) - (int)texture->height / 2, texture->width, texture->height },
		});
	}
	if (!wlr_render_pass_submit(pass) || !wlr_output_test_state(screen, &output->pending)) {
		wlr_buffer_unlock(output->pending.buffer);           /* then black, as always */
		output->pending.buffer = NULL;
		output->pending.committed &= ~WLR_OUTPUT_STATE_BUFFER;
	}
	if (texture) {
		wlr_texture_destroy(texture);
	}
}

static void
place_picture(struct server *server)
{
	struct output *output;
	wl_list_for_each(output, &server->outputs, link) {
		if (output_is_usable(output)) {
			struct wlr_box box;
			wlr_output_layout_get_box(server->output_layout, output->wlr_output, &box);
			wlr_scene_node_set_position(&picture->node, box.x + (box.width - picture->buffer->width) / 2,
				box.y + (int)(box.height * 0.42) - picture->buffer->height / 2);   /* like the start-up screen */
			return;
		}
	}
}

void
anim_tick(struct server *server)
{
	if (backdrop) {
		wlr_scene_node_lower_to_bottom(&backdrop->node);     /* each new screen puts its wallpaper lowest */
	}
	if (picture) {
		place_picture(server);
	}
	double now = now_ms();
	bool more = false;
	if (ghosts.next) {
		struct ghost *g, *tmp;
		wl_list_for_each_safe(g, tmp, &ghosts, link) {
			if (ghost_tick(g, now)) {
				ghost_end(g);
			} else {
				more = true;
			}
		}
	}
	if (ws.active && !ws.dragging) {
		double t = (now - ws.start) / (230.0 * (rc.anim_ms > 0 ? rc.anim_ms : 1) / 180.0);
		ws.p = mix(ws.start_p, ws.end_p, ease(t));
		if (t >= 1) {
			ws_end(server);
		} else {
			ws_draw(server);
			more = true;
		}
	}
	if (more) {
		want_frames(server);
	}
}

void
anim_finish_all(struct server *server)
{
	if (ghosts.next) {
		struct ghost *g, *tmp;
		wl_list_for_each_safe(g, tmp, &ghosts, link) {
			ghost_end(g);
		}
	}
	ws_end(server);
}

void
anim_shutdown(struct server *server)
{
	leaving = true;
	anim_finish_all(server);
	if (timer) {
		wl_event_source_remove(timer);
		timer = NULL;
	}
}

/* ---------------------------------------------------------------- fingers */
static struct {
	bool ours, pinch, fired;
	unsigned int fingers;
	int axis;                        /* 0: don't know yet, 1: sideways, 2: up or down */
	double dx, dy, speed;
	unsigned int at;
} f;

static void
tell(const char *what)
{
	if (rc.gesture_command) {
		char command[256];
		snprintf(command, sizeof(command), "%s %s %u", rc.gesture_command, what, f.fingers);
		spawn_async_no_shell(command);
	}
}

static bool
may(struct server *server)
{
	return rc.gestures && server->input_mode == LAB_INPUT_STATE_PASSTHROUGH
		&& !(server->session_lock_manager && server->session_lock_manager->locked);
}

bool
swipe_begin(struct server *server, unsigned int fingers)
{
	memset(&f, 0, sizeof(f));
	f.ours = fingers >= 3 && may(server);
	f.fingers = fingers;
	return f.ours;
}

bool
swipe_update(struct server *server, double dx, double dy, unsigned int msec)
{
	if (!f.ours || f.pinch) {
		return false;
	}
	f.dx += dx;
	f.dy += dy;
	double dt = f.at && msec > f.at ? msec - f.at : 8;
	f.speed = 0.6 * f.speed + 0.4 * (-dx / 550.0) * (1000.0 / dt);   /* screens a second */
	f.at = msec;
	if (!f.axis && hypot(f.dx, f.dy) > 16) {
		f.axis = fabs(f.dx) > fabs(f.dy) ? 1 : 2;
		f.dx = f.dy = 0;
	}
	if (f.axis == 1) {
		if (rc.anim_ms > 0) {
			anim_workspace_drag(server, -f.dx / 550.0);
		} else if (!f.fired && fabs(f.dx) > 120) {
			struct wl_list *c = &server->workspaces.current->link, *l = f.dx < 0 ? c->next : c->prev;
			f.fired = true;
			if (l != &server->workspaces.all) {
				struct workspace *to = wl_container_of(l, to, link);
				workspaces_switch_to(to, true);
			}
		}
	} else if (f.axis == 2 && !f.fired && fabs(f.dy) > 70) {
		f.fired = true;
		tell(f.dy < 0 ? "up" : "down");
	}
	return true;
}

bool
swipe_end(struct server *server, bool cancelled)
{
	if (!f.ours || f.pinch) {
		return false;
	}
	f.ours = false;
	anim_workspace_drop(server, f.speed, cancelled);
	return true;
}

bool
pinch_begin(struct server *server, unsigned int fingers)
{
	memset(&f, 0, sizeof(f));
	f.pinch = f.ours = fingers >= 4 && may(server);
	f.fingers = fingers;
	return f.ours;
}

bool
pinch_update(struct server *server, double scale)
{
	if (!f.ours || !f.pinch) {
		return false;
	}
	if (!f.fired && (scale < 0.75 || scale > 1.3)) {
		f.fired = true;
		tell(scale < 1 ? "pinch" : "spread");
	}
	return true;
}

bool
pinch_end(struct server *server)
{
	bool ours = f.ours && f.pinch;
	f.ours = f.pinch = false;
	return ours;
}
