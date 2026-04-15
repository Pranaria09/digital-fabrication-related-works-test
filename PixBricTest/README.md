# Introduction
 - This repo is a reproducing related research "PixBric". 
     - paper link: https://dl.acm.org/doi/epdf/10.1145/3746058.3758421
     - This research purpose is that control morphing and multistabality of self-shaping textiles using by pre-stretched textile and primitive 3D printed shape.
 - Refer to PixBric paper, I made Grasshopper code and Data for making frame and 3D printed pixel.

# Development
## Material
 - Frame and Pixel are generating by 3D Printer. Material is PLA (Polymax PLA).
 - Textile is T6008, 2 way stretchable nylon fabric.

## Frame for pre-stretched textile
 - Frame stop textile's elastic recovery power with using magnet.
 - Making Grasshopper nodes.
 ![Figure 1.Grasshopper Node](https://github.com/Pranaria09/digital-fabrication-related-works-test/blob/main/PixBricTest/GrasshopperNodesPixBricFrame.png)
 - In Grasshopper Python module, coded [GeneratePixBricFrame.py](https://github.com/Pranaria09/digital-fabrication-related-works-test/blob/main/PixBricTest/GeneratePixBricFrame.py).

## Code for generating pixel tessellation patterns
 - tessellation pattern can control textile shape and stability.
 - Making Grasshopper nodes.
 ![Figure 2.Grasshopper Node](https://github.com/Pranaria09/digital-fabrication-related-works-test/blob/main/PixBricTest/GrasshopperNodesPixBricPixel.png)
 - In Grasshopper Python module, coded [GeneratePixBricPixel.py](https://github.com/Pranaria09/digital-fabrication-related-works-test/blob/main/PixBricTest/GeneratePixBricPixel.py).