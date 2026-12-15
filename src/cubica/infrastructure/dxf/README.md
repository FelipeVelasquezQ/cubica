# dxf

The only code that touches ezdxf. Services receive a `Drawing` and never open files themselves.

| Module | Responsibility |
|---|---|
| `reader.py` | Open a DXF; if it is malformed, repair it in a temporary copy and recover it. |
| `geometry.py` | Lengths, bounding boxes, outline detection, drawn paths (arcs as chords) and the footprints of the 3D model: the single implementation. |
| `demo_plans.py` | Two demonstration plans (a small warehouse, in metres and in millimetres) written for `cubica demo`. |
| `extraction.py` | One pass over model space into a `Drawing` (shapes, block inserts, texts, layers). |
