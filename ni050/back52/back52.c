// SPDX-License-Identifier: GPL-2.0-or-later
// Linked at build time only in applications that expose a navigation callback.
#include "back52.h"
#define SAVER "org.gnome.ScreenSaver"
#define OSK "sm.puri.OSK0"
#define SHELL "org.gnome.Shell"
#define PROPS "org.freedesktop.DBus.Properties"
#define FLAGS G_DBUS_CALL_FLAGS_NO_AUTO_START
typedef enum { NONE52, MENU52, ABOUT52, HIDE52, POP52, MINIMIZE52 } Result52;

static gboolean flag52(GDBusConnection *bus, const char *name, const char *path,
                       const char *property, gboolean *out)
{
    g_autoptr(GVariant) result = g_dbus_connection_call_sync(bus, name, path, PROPS, "Get",
        g_variant_new("(ss)", name, property), G_VARIANT_TYPE("(v)"), FLAGS, 180, NULL, NULL);
    if (!result) return FALSE;
    g_autoptr(GVariant) value = NULL;
    g_variant_get(result, "(v)", &value);
    if (!g_variant_is_of_type(value, G_VARIANT_TYPE_BOOLEAN)) return FALSE;
    *out = g_variant_get_boolean(value);
    return TRUE;
}

static gboolean ready52(GDBusConnection *bus, gboolean *keyboard)
{
    if (!bus) return FALSE;
    g_autoptr(GVariant) locked = g_dbus_connection_call_sync(bus, SAVER, "/org/gnome/ScreenSaver",
        SAVER, "GetActive", NULL, G_VARIANT_TYPE("(b)"), FLAGS, 180, NULL, NULL);
    if (!locked) return FALSE;
    gboolean state, overview;
    g_variant_get(locked, "(b)", &state);
    return !state && flag52(bus, SHELL, "/org/gnome/Shell", "OverviewActive", &overview)
        && !overview && flag52(bus, OSK, "/sm/puri/OSK0", "Visible", keyboard);
}

typedef struct {
    GtkPopover *popover;
    int budget;
    gboolean blocked;
} Context52;

static void inspect52(GtkWidget *w, Context52 *ctx)
{
    if (ctx->blocked || !gtk_widget_get_mapped(w)) return;
    if (--ctx->budget < 0 || (GTK_IS_SEARCH_BAR(w) && gtk_search_bar_get_search_mode(GTK_SEARCH_BAR(w)))
        || (ADW_IS_TAB_OVERVIEW(w) && adw_tab_overview_get_open(ADW_TAB_OVERVIEW(w)))) {
        ctx->blocked = TRUE;
        return;
    }
    if (GTK_IS_POPOVER(w)) {
        if (ctx->popover || !GTK_IS_POPOVER_MENU(w)) ctx->blocked = TRUE;
        ctx->popover = GTK_POPOVER(w);
    }
    for (GtkWidget *child=gtk_widget_get_first_child(w); child && !ctx->blocked;
         child=gtk_widget_get_next_sibling(child))
        inspect52(child,ctx);
}

static gboolean belongs52(GtkWidget *widget, GtkApplicationWindow *win)
{
    return widget && gtk_widget_get_root(widget) == GTK_ROOT(win) && gtk_widget_get_mapped(widget)
           && gtk_widget_is_sensitive(widget);
}

static Result52 route52(GtkApplicationWindow *win, NuraQuery52 query, gboolean keyboard)
{
    GtkWindow *window = GTK_WINDOW(win);
    if (!gtk_window_is_active(window) || !gtk_widget_get_mapped(GTK_WIDGET(win))
        || gtk_window_get_transient_for(window) || gtk_window_get_modal(window))
        return NONE52;
    Context52 ctx={.budget=1800};
    inspect52(GTK_WIDGET(win), &ctx);
    if (ctx.blocked) return keyboard ? HIDE52 : NONE52;
    if (ctx.popover) {
        gtk_popover_popdown(ctx.popover);
        return MENU52;
    }
    AdwDialog *dialog = ADW_IS_APPLICATION_WINDOW(win)
        ? adw_application_window_get_visible_dialog(ADW_APPLICATION_WINDOW(win)) : NULL;
    if (dialog && ADW_IS_ABOUT_DIALOG(dialog) && adw_dialog_get_can_close(dialog))
        return adw_dialog_close(dialog) ? ABOUT52 : NONE52;
    if (keyboard) return HIDE52;
    if (dialog) return NONE52;
    GtkWidget *focus = gtk_window_get_focus(window);
    if (focus && (GTK_IS_EDITABLE(focus) || GTK_IS_TEXT_VIEW(focus))) return NONE52;
    NuraPage52 page=query(win);
    if (!gtk_window_is_active(window)) return NONE52;
    switch (page.kind) {
    case STACK52:
        if (belongs52(GTK_WIDGET(page.stack),win)) {
            AdwNavigationPage *current=adw_navigation_view_get_visible_page(page.stack);
            if (current && adw_navigation_page_get_can_pop(current) &&
                adw_navigation_view_get_previous_page(page.stack,current))
                return adw_navigation_view_pop(page.stack) ? POP52 : NONE52;
        }
        break;
    case SPLIT52:
        if (belongs52(GTK_WIDGET(page.split),win)
            && adw_navigation_split_view_get_collapsed(page.split)
            && adw_navigation_split_view_get_show_content(page.split)
            && adw_navigation_split_view_get_sidebar(page.split)
            && adw_navigation_split_view_get_content(page.split)
            && adw_navigation_page_get_can_pop(adw_navigation_split_view_get_content(page.split))) {
            adw_navigation_split_view_set_show_content(page.split,FALSE);
            return POP52;
        }
        break;
    case FILES52:
        if (belongs52(page.slot,win) && gtk_widget_activate_action(page.slot,"slot.back",NULL))
            return POP52;
        break;
    case ROOT52:
        if (page.stack || page.split || page.slot) break;
        gtk_window_minimize(window);
        return MINIMIZE52;
    case UNKNOWN52: break;
    }
    return NONE52;
}

static void activated52(GSimpleAction *action, GVariant *parameter, gpointer data)
{
    GtkApplicationWindow *win = GTK_APPLICATION_WINDOW(data);
    if (!gtk_window_is_active(GTK_WINDOW(win))) return;
    GDBusConnection *bus=g_application_get_dbus_connection(G_APPLICATION(
        gtk_window_get_application(GTK_WINDOW(win))));
    gboolean keyboard;
    if (!ready52(bus,&keyboard)) return;
    NuraQuery52 query=g_object_get_data(G_OBJECT(win),"nura-query52");
    if (query && route52(win,query,keyboard) == HIDE52)
        g_dbus_connection_call(bus,OSK,"/sm/puri/OSK0",OSK,"SetVisible",g_variant_new("(b)",FALSE),
                               NULL,FLAGS,200,NULL,NULL,NULL);
}

void nura_attach52(GtkApplicationWindow *win, NuraQuery52 query)
{
    g_return_if_fail(GTK_IS_APPLICATION_WINDOW(win) && query);
    g_object_set_data(G_OBJECT(win),"nura-query52",query);
    g_autoptr(GSimpleAction) action = g_simple_action_new("nura-back52",NULL);
    g_signal_connect_object(action,"activate",G_CALLBACK(activated52),win,0);
    g_object_bind_property(win,"is-active",action,"enabled",G_BINDING_SYNC_CREATE);
    g_action_map_add_action(G_ACTION_MAP(win),G_ACTION(action));
}
