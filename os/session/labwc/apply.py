"""apply.py LABWC-SOURCE-FOLDER : puts DoodleOS's animations and gestures into labwc 0.8.3. Stops if the source isn't what it expects."""
import shutil
import sys
from pathlib import Path

S, me = Path(sys.argv[1]), Path(__file__).resolve().parent

def change(name, *pairs):
    p = S / name
    t = p.read_text()
    for old, new, *n in pairs:
        if t.count(old) != (n[0] if n else 1):
            sys.exit(f"{name}: {t.count(old)} times: {old[:70]!r}")
        t = t.replace(old, new)
    p.write_text(t)

shutil.copy(me / "anim.c", S / "src/anim.c")
shutil.copy(me / "anim.h", S / "include/anim.h")
change("src/meson.build", ("  'action.c',\n", "  'action.c',\n  'anim.c',\n"))
change("include/config/rcxml.h", ("\tint gap;\n", "\tint gap;\n\tint anim_ms;                 /* DoodleOS: how long windows move, 0 is off */\n\tbool gestures;\n\tchar *gesture_command;\n"))
change("src/config/rcxml.c",
       ('\t\trc.gap = atoi(content);\n', '\t\trc.gap = atoi(content);\n\t} else if (!strcmp(nodename, "duration.animations")) {\n\t\trc.anim_ms = atoi(content);\n'
        '\t} else if (!strcmp(nodename, "enabled.gestures")) {\n\t\tset_bool(content, &rc.gestures);\n'
        '\t} else if (!strcmp(nodename, "command.gestures")) {\n\t\txstrdup_replace(rc.gesture_command, content);\n'),
       ("\trc.gap = 0;\n", "\trc.gap = 0;\n\trc.anim_ms = 0;\n\trc.gestures = false;\n"),
       ("\tzfree(rc.font_activewindow.name);\n", "\tzfree(rc.gesture_command);\n\tzfree(rc.font_activewindow.name);\n"))
change("src/output.c", ("\t\toutput_enable_adaptive_sync(output, true);\n\t}\n\n\toutput_state_commit(output);\n\n\twlr_output_effective_resolution(", "\t\toutput_enable_adaptive_sync(output, true);\n\t}\n\n\tanim_first_picture(output);\n\toutput_state_commit(output);\n\n\twlr_output_effective_resolution("),
       ("\t\tlab_wlr_scene_output_commit(scene_output, pending);\n\t}\n\n\tstruct timespec", "\t\tanim_tick(output->server);\n\t\tlab_wlr_scene_output_commit(scene_output, pending);\n\t}\n\n\tstruct timespec"),
       ('#include "common/macros.h"\n', '#include "anim.h"\n#include "common/macros.h"\n'))
change("src/server.c", ("\tserver->direct_scanout_enabled = server->scene->direct_scanout;\n", "\tserver->direct_scanout_enabled = server->scene->direct_scanout;\n\tanim_backdrop(server);\n"),
       ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'))
change("src/view-impl-common.c", ("\tdesktop_update_top_layer_visibility(view->server);\n\n\twlr_log(WLR_DEBUG, \"[map]", "\tdesktop_update_top_layer_visibility(view->server);\n\tanim_open(view);\n\n\twlr_log(WLR_DEBUG, \"[map]"),
       ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'))
change("src/xdg.c", ("\t\tview->mapped = false;\n\t\twlr_scene_node_set_enabled(", "\t\tanim_close(view, client_request);\n\t\tview->mapped = false;\n\t\twlr_scene_node_set_enabled("),
       ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'))
change("src/xwayland.c", ("\tview->mapped = false;\n\twl_list_remove(&view->commit.link);\n", "\tanim_close(view, client_request);\n\tview->mapped = false;\n\twl_list_remove(&view->commit.link);\n"),
       ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'))
change("src/view.c",
       ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'),
       ("\tset_maximized(view, axis);\n\tif (view_is_floating(view)) {\n\t\tview_apply_natural", "\tanim_resize(view);\n\tset_maximized(view, axis);\n\tif (view_is_floating(view)) {\n\t\tview_apply_natural"),
       ("\tview_set_untiled(view);\n\tview_set_output(view, output);\n\tview->tiled = edge;\n", "\tanim_resize(view);\n\tview_set_untiled(view);\n\tview_set_output(view, output);\n\tview->tiled = edge;\n"),
       ("\tview->tiled_region = region;\n", "\tanim_resize(view);\n\tview->tiled_region = region;\n"),
       ("\tsnap_constraints_invalidate(view);\n\n\tif (view->mappable.connected) {", "\tanim_forget(view);\n\tsnap_constraints_invalidate(view);\n\n\tif (view->mappable.connected) {"))
change("src/workspaces.c",
       ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'),
       ("\t/* Disable the old workspace */\n", "\tstruct workspace *before = server->workspaces.current;\n\tbool by_hand = anim_workspace_dragging();\n\n\t/* Disable the old workspace */\n"),
       ("\tserver->workspaces.current = target;\n\n\t/*\n\t * Make sure we are focusing", "\tserver->workspaces.current = target;\n\tanim_workspace(server, before, target);\n\n\t/*\n\t * Make sure we are focusing"),
       ("\t/* And finally show the OSD */\n\t_osd_show(server);\n", "\t/* And finally show the OSD; who swiped there has seen it */\n\tif (!by_hand) {\n\t\t_osd_show(server);\n\t}\n"),
       ("workspaces_reconfigure(struct server *server)\n{\n", "workspaces_reconfigure(struct server *server)\n{\n\tanim_finish_all(server);\n"),
       ("workspaces_destroy(struct server *server)\n{\n", "workspaces_destroy(struct server *server)\n{\n\tanim_shutdown(server);\n"))
A = "\tcursor_set_visible(seat, /* visible */ true);\n\n\twlr_pointer_gestures_v1_send_"
def ours(call):
    return f"\tcursor_set_visible(seat, /* visible */ true);\n\n\tif ({call}) {{\n\t\treturn;\n\t}}\n\twlr_pointer_gestures_v1_send_"
change("src/input/gestures.c", ('#include "labwc.h"\n', '#include "anim.h"\n#include "labwc.h"\n'),
       *[(A + k, ours(c) + k) for k, c in (("pinch_begin(", "pinch_begin(seat->server, event->fingers)"), ("pinch_update(", "pinch_update(seat->server, event->scale)"),
                                           ("pinch_end(", "pinch_end(seat->server)"), ("swipe_begin(", "swipe_begin(seat->server, event->fingers)"),
                                           ("swipe_update(", "swipe_update(seat->server, event->dx, event->dy, event->time_msec)"), ("swipe_end(", "swipe_end(seat->server, event->cancelled)"))])
print("labwc: animations and gestures are in")
