# Day 18 — Flappy Bird

A Flappy Bird game built with `pygame` that you play by clapping. It listens to your microphone with `sounddevice`, and every loud clap makes the bird flap.

1. Clap (or press Space) to start, and clap again each time you want the bird to flap
2. The bar in the top-left corner shows how loud the room is. A clap only counts when it goes past the red line
3. After a clap there is a short pause before the next one counts, so one clap doesn't turn into two flaps
4. Fly through the gaps between the pipes. You get a point for every pipe you pass
5. Hitting a pipe, the ground, or the top of the screen ends the game. Clap or press Space to try again

The first time you run it, your computer may ask for permission to use the microphone — allow it, or the clapping won't work. If no microphone is found, the game still runs and you play with Space only.

## How to run

Make sure you've completed the [setup steps](../README.md#setup) in the root folder first, then:

```
python3 main.py
```
