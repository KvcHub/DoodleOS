/* A small module for gtklock, the lock screen: one line of text under the password field, taken from a file doodled
 * writes ($XDG_RUNTIME_DIR/doodle/lock-hint). It only adds a label; unlocking isn't its business.
 * MIT license, copyright 2026 KVC899.
 * Build: cc -shared -fPIC $(pkg-config --cflags gtk+-3.0 gmodule-export-2.0) lock-hint.c -o lock-hint.so */
#include <gtk/gtk.h>

const gchar module_name[] = "doodle-lock-hint";
const guint module_major_version = 4, module_minor_version = 0;

static GFileMonitor *monitor;
static gchar *file, *text;

static GtkWidget *find(GtkWidget *w, const gchar *name) {
	if (g_strcmp0(gtk_widget_get_name(w), name) == 0) return w;
	if (!GTK_IS_CONTAINER(w)) return NULL;
	GtkWidget *got = NULL;
	GList *all = gtk_container_get_children(GTK_CONTAINER(w));
	for (GList *l = all; l && !got; l = l->next) got = find(l->data, name);
	g_list_free(all);
	return got;
}

static void show(GtkWidget *window) {
	GtkWidget *label = g_object_get_data(G_OBJECT(window), "doodle-hint");
	if (!label) {
		GtkWidget *field = find(window, "input-field"), *box = field;
		while (box && !(GTK_IS_BOX(box) && gtk_orientable_get_orientation(GTK_ORIENTABLE(box)) == GTK_ORIENTATION_VERTICAL)) box = gtk_widget_get_parent(box);
		if (!box) return;
		label = gtk_label_new("");
		gtk_widget_set_name(label, "doodle-hint");
		gtk_label_set_line_wrap(GTK_LABEL(label), TRUE);
		gtk_label_set_justify(GTK_LABEL(label), GTK_JUSTIFY_CENTER);
		gtk_widget_set_halign(label, GTK_ALIGN_CENTER);
		gtk_box_pack_end(GTK_BOX(box), label, FALSE, FALSE, 0);
		gtk_widget_show(label);
		g_object_set_data(G_OBJECT(window), "doodle-hint", label);
	}
	gtk_label_set_text(GTK_LABEL(label), text ? text : "");
}

static gboolean all(gpointer again) {
	GList *l = gtk_window_list_toplevels();
	for (GList *i = l; i; i = i->next) if (gtk_widget_get_mapped(i->data)) show(i->data);
	g_list_free(l);
	return GPOINTER_TO_INT(again);                               /* a screen that's plugged in later gets its line too */
}

static void changed(void) {
	g_clear_pointer(&text, g_free);
	gsize n = 0;
	if (!g_file_get_contents(file, &text, &n, NULL) || n > 400 || !g_utf8_validate(text, n, NULL)) g_clear_pointer(&text, g_free);
	all(GINT_TO_POINTER(FALSE));
}

G_MODULE_EXPORT void on_activation(gpointer gtklock, int id) {
	(void)gtklock; (void)id;
	file = g_build_filename(g_get_user_runtime_dir(), "doodle", "lock-hint", NULL);
	GFile *f = g_file_new_for_path(file);
	monitor = g_file_monitor_file(f, G_FILE_MONITOR_WATCH_MOVES, NULL, NULL);
	g_object_unref(f);
	if (monitor) g_signal_connect(monitor, "changed", G_CALLBACK(changed), NULL);
	changed();
	g_timeout_add(700, all, GINT_TO_POINTER(TRUE));
}
