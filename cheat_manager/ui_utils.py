"""Shared Tk helpers for manager and tool windows."""


def watch_input(window, variable, callback):
    """Release the Tcl trace when its window closes, even if the callback captures it."""
    token = variable.trace_add("write", callback)

    def release(event):
        # A toplevel binding also receives events from its child widgets.
        if event.widget is window:
            variable.trace_remove("write", token)

    window.bind("<Destroy>", release, add="+")
