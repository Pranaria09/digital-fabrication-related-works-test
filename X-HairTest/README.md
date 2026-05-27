# Introduction
 - This repo is a reproducing related research "X-Hair". 
     - paper link: https://dl.acm.org/doi/10.1145/3654777.3676360
     - This research purpose is that control Hair like structures stiffness and length by 3Dprint extrusion and retraction
 - Refer to X-Hair, I made Grasshopper code and Algorithm Python code for additive hair to other base. This code can import base G-code, and additive G-code for printing hair.

# Development
## Material
 - Filament is Polymax PLA.
 - If you change param, you can use TPU for AMS.

## Device
 - bambu lab A1 mini

# How to use
 1. You should download X-Hair.gh.
 2. Setting one mesh (e.g. [Stanford bunny Mesh](https://graphics.stanford.edu/data/3Dscanrep/)).
 3. Setting base G-code Path.
 4. Setting output G-code Path.
 5. Change True "Export G-code" Toggle.
 6. You can get New G-code file that embeded Hair G-code

# Basic Algorithm
 1. Extrude
    - Move nozzle start hair point to "change" point.
 2. String
    - If nozzle move "change" point, stop filament extrude and move fast.
 3. Cut
    - Retract filament (move nozzle little +z direction).
 4. Reload
    - Move next point and reload filament in nozzle.