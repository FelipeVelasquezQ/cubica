# dxf

The only code that touches ezdxf. Services receive a `Drawing` and never open files themselves.

| Module | Responsibility |
|---|---|
| `reader.py` | Open a DXF; if it is malformed, repair it in a temporary copy and recover it. |
| `geometry.py` | Lengths, bounding boxes and outline detection: the single implementation. |
| `extraction.py` | One pass over model space into a `Drawing` (shapes, block inserts, texts, layers). |
