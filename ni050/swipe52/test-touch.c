// SPDX-License-Identifier: GPL-3.0-only
/* Test only, in a fresh mount and X11 namespace without the host session.
 * No Phosh, unlock signal, PAM, input files, or actual desktop interaction.
 */
#include <math.h>
#include <gtk/gtk.h>
#include <handy.h>

typedef GtkWidget PhoshLockscreen;
typedef struct {
  HdyDeck *deck;
  GtkWidget *box_info, *sw_notifications, *carousel, *extra_page;
  GtkGesture *keypad_drag;
  double keypad_drag_distance;
  gboolean require_unlock;
} PhoshLockscreenPrivate;

static PhoshLockscreenPrivate state;
static unsigned int requests;
static gboolean dispatch;
static GtkWidget *window, *placeholder;

static PhoshLockscreenPrivate *
phosh_lockscreen_get_instance_private (PhoshLockscreen *self)
{
  g_assert_true (self == window);
  return &state;
}

static void
show_unlock_page (PhoshLockscreen *self)
{
  g_assert_true (state.require_unlock);
  g_assert_true (self == window);
  requests++;
  hdy_carousel_scroll_to_full (HDY_CAROUSEL (state.carousel), placeholder, 0);
}

#include "gesture.c.inc"

static void
send_touch (GdkEventType type, int x, int y, int finger)
{
  static guint clock_ms = 100;
  static int contacts[2];
  GdkEvent *event = gdk_event_new (type);
  GdkDisplay *dpy = gtk_widget_get_display (window);
  GdkDevice *device = gdk_seat_get_pointer (gdk_display_get_default_seat (dpy));
  event->touch.window = g_object_ref (gtk_widget_get_window (dispatch ? state.box_info : window));
  event->touch.send_event = TRUE;
  event->touch.sequence = (GdkEventSequence *) &contacts[finger];
  event->touch.x = x;
  event->touch.y = y;
  event->touch.time = (clock_ms += 40);
  event->touch.emulating_pointer = finger == 0;
  gdk_event_set_device (event, device);
  gdk_event_set_source_device (event, device);
  if (dispatch)
    gtk_main_do_event (event);
  else
    gtk_event_controller_handle_event (GTK_EVENT_CONTROLLER (state.keypad_drag), event);
  gdk_event_free (event);
}

static void
drag (int x, int y, int dx, int dy, gboolean expect)
{
  unsigned int before = requests;
  send_touch (GDK_TOUCH_BEGIN, x, y, 0);
  send_touch (GDK_TOUCH_UPDATE, x + dx / 2, y + dy / 2, 0);
  g_assert_cmpuint (requests, ==, before);
  send_touch (GDK_TOUCH_END, x + dx, y + dy, 0);
  g_assert_cmpuint (requests, ==, before + expect);
  hdy_carousel_scroll_to_full (HDY_CAROUSEL (state.carousel), GTK_WIDGET (state.deck), 0);
}

int main (int argc, char **argv)
{
  if (!g_file_test ("/tmp/nura-swipe-test", G_FILE_TEST_IS_REGULAR))
    return 2;
  gtk_init (&argc, &argv);
  hdy_init ();
  window = gtk_window_new (GTK_WINDOW_TOPLEVEL);
  gtk_window_set_default_size (GTK_WINDOW (window), 432, 960);
  state.carousel = hdy_carousel_new ();
  gtk_orientable_set_orientation (GTK_ORIENTABLE (state.carousel), GTK_ORIENTATION_VERTICAL);
  state.deck = HDY_DECK (hdy_deck_new ());
  state.require_unlock = TRUE;
  state.box_info = gtk_box_new (GTK_ORIENTATION_VERTICAL, 0);
  gtk_widget_set_vexpand(GTK_WIDGET(state.deck),TRUE);
  gtk_widget_set_vexpand(state.box_info,TRUE);
  gtk_widget_set_hexpand(state.box_info,TRUE);
  gtk_container_add (GTK_CONTAINER (window), state.carousel);
  gtk_container_add (GTK_CONTAINER (state.carousel), GTK_WIDGET (state.deck));
  gtk_container_add (GTK_CONTAINER (state.deck), state.box_info);
  GtkWidget *other = gtk_label_new ("Other page");
  gtk_container_add (GTK_CONTAINER (state.deck), other);
  placeholder = gtk_label_new ("Inert placeholder");
  gtk_container_add (GTK_CONTAINER (state.carousel), placeholder);
  GtkWidget *label = gtk_label_new ("Clock");
  gtk_box_pack_start (GTK_BOX (state.box_info), label, TRUE, TRUE, 0);
  state.sw_notifications = gtk_scrolled_window_new (NULL, NULL);
  gtk_widget_set_size_request (state.sw_notifications, -1, 120);
  gtk_box_pack_start (GTK_BOX (state.box_info), state.sw_notifications, FALSE, FALSE, 0);
  gtk_box_pack_start (GTK_BOX (state.box_info), gtk_label_new ("Arrow"), TRUE, TRUE, 0);
  install_keypad_drag (window);
  gtk_widget_show_all (window);
  while (gtk_events_pending ()) gtk_main_iteration ();
  g_assert_true (can_request_keypad (window));
  int nx, ny;
  g_assert_true (gtk_widget_translate_coordinates (state.sw_notifications,window,0,0,&nx,&ny));
  g_assert_cmpint (ny, >, 320);
  for (int x=4; x<=428; x+=106) {
    drag (x, 40, 0, -32, TRUE);
    drag (x, 190, 0, -48, TRUE);
    drag (x, 360, 0, -68, TRUE);
    drag (x, 600, 0, -90, TRUE);
    drag (x, 935, 0, -90, TRUE);
  }
  drag (210, 620, 25, -86, TRUE);
  drag (200, ny+10, 0, -95, FALSE);
  drag (200, ny+100, 0, -95, FALSE);
  drag (120, 20, 0, -25, FALSE);
  drag (170, 230, 0, 0, FALSE);
  drag (120, 350, 0, -20, FALSE);
  drag (210, 600, 80, 0, FALSE);
  drag (210, 600, 10, 100, FALSE);
  drag (210, 600, 60, -80, FALSE);
  state.require_unlock = FALSE;
  drag (120, 350, 0, -140, FALSE);
  state.require_unlock = TRUE;
  state.extra_page = placeholder;
  drag (120, 350, 0, -140, FALSE);
  state.extra_page = NULL;
  gtk_widget_set_sensitive (state.box_info, FALSE);
  drag (120, 350, 0, -140, FALSE);
  gtk_widget_set_sensitive (state.box_info, TRUE);
  hdy_carousel_set_interactive (HDY_CAROUSEL (state.carousel), FALSE);
  drag (120, 350, 0, -140, FALSE);
  hdy_carousel_set_interactive (HDY_CAROUSEL (state.carousel), TRUE);
  hdy_carousel_scroll_to_full (HDY_CAROUSEL (state.carousel), placeholder, 0);
  drag (120, 350, 0, -140, FALSE);
  send_touch (GDK_TOUCH_BEGIN, 200, 312, 0);
  send_touch (GDK_TOUCH_UPDATE, 200, 246, 0);
  send_touch (GDK_TOUCH_CANCEL, 200, 210, 0);
  send_touch (GDK_TOUCH_BEGIN, 200, 312, 0);
  send_touch (GDK_TOUCH_UPDATE, 200, 246, 0);
  state.require_unlock = FALSE;
  send_touch (GDK_TOUCH_END, 200, 210, 0);
  state.require_unlock = TRUE;
  send_touch (GDK_TOUCH_BEGIN, 200, 312, 0);
  send_touch (GDK_TOUCH_BEGIN, 180, 320, 1);
  send_touch (GDK_TOUCH_UPDATE, 200, 246, 0);
  send_touch (GDK_TOUCH_END, 180, 240, 1);
  send_touch (GDK_TOUCH_END, 200, 210, 0);
  g_assert_cmpuint (requests, ==, 26);
  dispatch = TRUE;
  drag (200, 360, 0, -68, TRUE);
  drag (200, 600, 0, -80, TRUE);
  dispatch = FALSE;
  hdy_deck_set_visible_child (state.deck, other);
  drag (120, 350, 0, -140, FALSE);
  g_clear_object (&state.keypad_drag);
  gtk_widget_destroy (window);
  puts ("PASS GTK 3 capture controller, 28 keypad requests, 17 negative cases, isolated Xvfb");
}
