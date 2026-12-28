// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <adwaita.h>

/* Only an opted-in application can certify the end of its own history.
 * Leave kind UNKNOWN during transitions, search, editing and pending changes. */
typedef enum { UNKNOWN52, ROOT52, STACK52, SPLIT52, FILES52 } NuraKind52;
typedef struct {
    NuraKind52 kind;
    AdwNavigationView *stack;
    AdwNavigationSplitView *split;
    GtkWidget *slot;
} NuraPage52;
typedef NuraPage52 (*NuraQuery52)(GtkApplicationWindow *window);
void nura_attach52(GtkApplicationWindow *window, NuraQuery52 query);
