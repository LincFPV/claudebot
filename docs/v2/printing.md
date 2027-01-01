# Print the body

Five files, each ready to slice as it is. Nothing needs supports.

> [!IMPORTANT]
> This design hasn't been built and driven yet. Have someone qualified check it before you use it.

| | File | What's on it | Walls | Infill | Time |
| --- | --- | --- | --- | --- | --- |
| <img src="../images/v2/plate-1.jpg" width="200" alt="Deck and small parts on the plate"> | [`1-deck-and-small-parts.stl`](../../print/1-deck-and-small-parts.stl) | Deck, neck ring, nose pad, four motor posts, one screen clip | 5 | 60% | 8 h |
| <img src="../images/v2/plate-2.jpg" width="200" alt="Lower body on the plate"> | [`2-lower-body.stl`](../../print/2-lower-body.stl) | Lower body | 4 | 20% | 18 h |
| <img src="../images/v2/plate-3.jpg" width="200" alt="Wheels and small parts on the plate"> | [`3-wheels-and-small-parts.stl`](../../print/3-wheels-and-small-parts.stl) | Two wheels, neck, camera cradle, rear door, sensor keeper, rear skid, the other screen clip | 5 | 60% | 12 h |
| <img src="../images/v2/plate-4.jpg" width="200" alt="Lid on the plate"> | [`4-lid.stl`](../../print/4-lid.stl) | Lid. It has one bridge of about 50 mm | 4 | 20% | 12½ h |
| <img src="../images/v2/plate-5.jpg" width="200" alt="Latch on the plate"> | [`5-latch.stl`](../../print/5-latch.stl) | Rear door latch. It bends a little each time, so print it solid | 5 | 100% | 25 min |

**For all of them:** PLA or PETG, 0.2 mm layers, four solid layers top and bottom, supports off. They were laid out for a 280 × 250 mm bed. Times are estimates at 60 mm/s.

The colours in the pictures are only a suggestion. Printing each file in one colour won't quite match the renders, because some files mix parts.

## Measure first

The body is shaped around particular parts. Measure yours before you print, because some of these sizes are guesses:

| Part | Size the body expects |
| --- | --- |
| Power bank | 98 × 52 × 26 mm |
| Webcam body | 73 × 31 × 22 mm, without its clip (a Logitech Brio 100) |
| Radio stick | 69 × 27 × 13 mm (a Nooelec NESDR SMArt) |
| Motor driver boards | 35 × 32 mm |

If anything is over 1 mm bigger, change the design before you print.

## Change the design

- [`claudebot-v2.step`](../../hardware/claudebot-v2.step) opens in Fusion, FreeCAD, Onshape and most other CAD programs. It has every part in place, including stand-ins for the electronics.
- [`hardware/source/`](../../hardware/source) is the source the design was made from, as text. It was made with 3D Builds in Claude.
