# gui

Desktop application (`python -m cubica gui`, or `Cubica.exe` when packaged).

| Module | Contents |
|---|---|
| `app.py` | `CubicaApp`: the shell (ink header with the main actions, a rail with the steps and the plans, the views stacked), the application state and its actions: open and analyse plans, answer decisions, save layer answers, compute, 3D model, export. Long work runs on a worker thread. |
| `views/` | One view per step: plans, layers, values not on the plan, quantities. See its README. |
| `presenters.py` | What the views show, computed without Tk: assumption names and values, evidence strength, chapters, origin labels, figures, filters, points to review, double-counted pedestals, changes against the take-off. |
| `model_view.py` | The 3D quantity model window: labelled model, layer list, what came from the plan and what was assumed, line items with their change, what-if values computed again on a worker. |
| `projection.py` | Isometric projection of the model drawn back to front, label points, ground grid and face colours (by material or by origin). No Tk. |
| `widgets.py` | Shared widgets: cards, KPI tiles, step buttons, tables, report text with both scroll bars, scrolled frames, value chips. |
| `styles.py` | The ttk styles, built once from the palette, and window and row sizes scaled to the screen's DPI. |
| `dpi.py` | Declares the process DPI aware on Windows before the window opens, so text is drawn sharp instead of stretched. |
| `theme.py` | Palette, fonts and the isometric cube logo drawn on a canvas. |
