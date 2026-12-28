// Synthetic private X11 display only. No titles, field contents or history.
#include "back52.c"
#include <gdk/x11/gdkx.h>
#include <X11/Xlib.h>
static NuraPage52 page;
static GtkApplicationWindow *window;
static gboolean slot_activated;
static NuraPage52 query(GtkApplicationWindow *w) { return page; }
static void back_slot(GSimpleAction *a, GVariant *p, gpointer data) { slot_activated=TRUE; }

static void settle(void)
{
    for (int i=0; i<60; i++) {
        while (g_main_context_iteration(NULL,FALSE)) {}
        g_usleep(4000);
    }
}

int main(void)
{
    if (g_strcmp0(g_getenv("HOME"),"/tmp/home") || !g_file_test("/fixture/lab.sh",G_FILE_TEST_IS_REGULAR))
        return 2;
    adw_init();
    g_autoptr(GtkApplication) app=gtk_application_new("org.nura.Fixture",G_APPLICATION_DEFAULT_FLAGS);
    g_assert_true(g_application_register(G_APPLICATION(app),NULL,NULL));
    window=GTK_APPLICATION_WINDOW(adw_application_window_new(app));
    GtkWindow *win=GTK_WINDOW(window);
    GtkWidget *box=gtk_box_new(GTK_ORIENTATION_VERTICAL,4);
    adw_application_window_set_content(ADW_APPLICATION_WINDOW(win),box);
    GtkWidget *btn=gtk_button_new_with_label("Button");
    gtk_box_append(GTK_BOX(box),btn);
    GtkWidget *menu=gtk_menu_button_new();
    gtk_box_append(GTK_BOX(box),menu);
    g_autoptr(GMenu) items=g_menu_new();
    g_menu_append(items,"Synthetic","win.fixture");
    gtk_menu_button_set_menu_model(GTK_MENU_BUTTON(menu),G_MENU_MODEL(items));
    GtkWidget *entry=gtk_entry_new();
    gtk_box_append(GTK_BOX(box),entry);
    gtk_editable_set_text(GTK_EDITABLE(entry),"synthetic");
    AdwNavigationView *nav=ADW_NAVIGATION_VIEW(adw_navigation_view_new());
    adw_navigation_view_set_animate_transitions(nav,FALSE);
    gtk_box_append(GTK_BOX(box),GTK_WIDGET(nav));
    adw_navigation_view_add(nav,adw_navigation_page_new(gtk_label_new("A"),"A"));
    adw_navigation_view_push(nav,adw_navigation_page_new(gtk_label_new("B"),"B"));
    AdwNavigationSplitView *split=ADW_NAVIGATION_SPLIT_VIEW(adw_navigation_split_view_new());
    adw_navigation_split_view_set_sidebar(split,adw_navigation_page_new(gtk_label_new("A"),"A"));
    adw_navigation_split_view_set_content(split,adw_navigation_page_new(gtk_label_new("B"),"B"));
    adw_navigation_split_view_set_collapsed(split,TRUE);
    adw_navigation_split_view_set_show_content(split,TRUE);
    gtk_box_append(GTK_BOX(box),GTK_WIDGET(split));
    nura_attach52(window,query);
    gtk_window_present(win);
    settle();
    GdkSurface *s=gtk_native_get_surface(GTK_NATIVE(win));
    Display *d=gdk_x11_display_get_xdisplay(gdk_surface_get_display(s));
    XSetInputFocus(d,gdk_x11_surface_get_xid(s),RevertToParent,CurrentTime);
    XFlush(d);
    settle();
    g_assert_true(gtk_window_is_active(win));
    if (g_getenv("NURA_BUS_FIXTURE")) {
        gtk_widget_grab_focus(btn);
        page=(NuraPage52){.kind=STACK52,.stack=nav};
        g_print("READY\n");
        fflush(stdout);
        for (int i=0; i<25; i++) {
            settle();
            if (adw_navigation_view_get_previous_page(nav,
                      adw_navigation_view_get_visible_page(nav))==NULL) {
                g_print("POP\n");
                return 0;
            }
        }
        return 3;
    }
    gtk_widget_grab_focus(btn);
    page=(NuraPage52){.kind=STACK52,.stack=nav};
    gtk_menu_button_popup(GTK_MENU_BUTTON(menu));
    settle();
    g_assert_cmpint(route52(window,query,TRUE),==,MENU52);
    settle();
    gtk_widget_grab_focus(btn);
    g_assert_cmpint(route52(window,query,TRUE),==,HIDE52);
    g_assert_cmpint(route52(window,query,FALSE),==,POP52);
    settle();
    g_assert_cmpint(route52(window,query,FALSE),==,NONE52);
    page=(NuraPage52){.kind=SPLIT52,.split=split};
    g_assert_cmpint(route52(window,query,FALSE),==,POP52);
    settle();
    g_assert_false(adw_navigation_split_view_get_show_content(split));
    g_assert_cmpint(route52(window,query,FALSE),==,NONE52);
    AdwDialog *about=adw_about_dialog_new();
    adw_dialog_present(about,GTK_WIDGET(win));
    settle();
    g_assert_cmpint(route52(window,query,TRUE),==,ABOUT52);
    settle();
    gtk_widget_grab_focus(btn);
    page=(NuraPage52){.kind=UNKNOWN52};
    g_assert_cmpint(route52(window,query,FALSE),==,NONE52);
    g_autoptr(GSimpleActionGroup) group=g_simple_action_group_new();
    g_autoptr(GSimpleAction) back=g_simple_action_new("back",NULL);
    g_signal_connect(back,"activate",G_CALLBACK(back_slot),NULL);
    g_action_map_add_action(G_ACTION_MAP(group),G_ACTION(back));
    gtk_widget_insert_action_group(btn,"slot",G_ACTION_GROUP(group));
    page=(NuraPage52){.kind=FILES52,.slot=btn};
    g_assert_cmpint(route52(window,query,FALSE),==,POP52);
    g_assert_true(slot_activated);
    page=(NuraPage52){.kind=ROOT52};
    gtk_widget_grab_focus(entry);
    settle();
    g_assert_cmpint(route52(window,query,FALSE),==,NONE52);
    gtk_widget_grab_focus(btn);
    g_assert_cmpint(route52(window,query,FALSE),==,MINIMIZE52);
    g_assert_true(g_str_equal(gtk_editable_get_text(GTK_EDITABLE(entry)),"synthetic"));
    g_assert_true(gtk_window_get_application(win)==app);
    g_print("BACK52 GTK menu about OSK stack split slot draft root PASS\n");
    return 0;
}
