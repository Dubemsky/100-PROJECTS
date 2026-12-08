import random

import numpy as np
import pygame
import sounddevice as sd

pygame.init()

WIDTH = 600
HEIGHT = 640
FPS = 60
SKY = (112, 197, 232)

BIRD_X = 150
BIRD_RADIUS = 20
HITBOX = 14

CLAP_LEVEL = 0.3
CLAP_PAUSE = 15
CRASH_PAUSE = 60
GRAVITY = 0.5
JUMP = -9

PIPE_WIDTH = 70
PIPE_SPEED = 3
PIPE_SPACING = 260
GAP = 200

BODY = (240, 90, 70)
WING = (200, 60, 50)
WHITE = (255, 255, 255)
BLACK = (30, 30, 30)
BEAK = (250, 190, 40)
PIPE = (96, 190, 70)
PIPE_DARK = (60, 140, 45)
TEXT = (255, 255, 255)
SHADOW = (40, 40, 40)

screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Flappy Bird")
clock = pygame.time.Clock()
font = pygame.font.SysFont("arial", 48, bold=True)
small_font = pygame.font.SysFont("arial", 26, bold=True)

bird_y = HEIGHT // 2
bird_speed = 0
score = 0
state = "waiting"
loudness = 0
shown_loudness = 0
pause = 0


def mic_callback(indata, frames, time, status):
    global loudness
    loudness = max(loudness, float(np.abs(indata).max()))


def start_microphone():
    try:
        stream = sd.InputStream(channels=1, samplerate=44100, blocksize=1024, callback=mic_callback)
        stream.start()
        return stream
    except sd.PortAudioError:
        return None


def read_loudness():
    global loudness
    heard = loudness
    loudness = 0
    return heard


def jump():
    global state, bird_speed
    if state == "over":
        reset_game()
    else:
        state = "playing"
        bird_speed = JUMP


def draw_meter():
    pygame.draw.rect(screen, SHADOW, (20, 20, 160, 18))
    pygame.draw.rect(screen, TEXT, (22, 22, int(156 * min(shown_loudness, 1)), 14))
    limit_x = 22 + int(156 * CLAP_LEVEL)
    pygame.draw.line(screen, BODY, (limit_x, 16), (limit_x, 42), 3)


def bird_box():
    return pygame.Rect(BIRD_X - HITBOX, bird_y - HITBOX, HITBOX * 2, HITBOX * 2)


def hit_something():
    box = bird_box()
    if bird_y + BIRD_RADIUS >= HEIGHT or bird_y - BIRD_RADIUS <= 0:
        return True
    for pipe in pipes:
        x = pipe["x"]
        top = pipe["gap_y"]
        bottom = top + GAP
        boxes = [
            pygame.Rect(x, 0, PIPE_WIDTH, top),
            pygame.Rect(x, bottom, PIPE_WIDTH, HEIGHT - bottom),
            pygame.Rect(x - 4, top - 22, PIPE_WIDTH + 8, 22),
            pygame.Rect(x - 4, bottom, PIPE_WIDTH + 8, 22),
        ]
        if box.collidelist(boxes) != -1:
            return True
    return False


def update_score():
    global score
    for pipe in pipes:
        if not pipe["scored"] and pipe["x"] + PIPE_WIDTH < BIRD_X - BIRD_RADIUS:
            pipe["scored"] = True
            score += 1


def reset_game():
    global bird_y, bird_speed, score, state
    bird_y = HEIGHT // 2
    bird_speed = 0
    score = 0
    pipes[:] = [new_pipe(WIDTH + i * PIPE_SPACING) for i in range(3)]
    state = "waiting"


def draw_text(text, text_font, y):
    shadow = text_font.render(text, True, SHADOW)
    label = text_font.render(text, True, TEXT)
    x = WIDTH // 2 - label.get_width() // 2
    screen.blit(shadow, (x + 2, y + 2))
    screen.blit(label, (x, y))


def new_pipe(x):
    return {"x": x, "gap_y": random.randint(80, HEIGHT - 80 - GAP), "scored": False}


pipes = [new_pipe(WIDTH + i * PIPE_SPACING) for i in range(3)]


def move_pipes():
    for pipe in pipes:
        pipe["x"] -= PIPE_SPEED
        if pipe["x"] + PIPE_WIDTH < 0:
            pipe["x"] += len(pipes) * PIPE_SPACING
            pipe["gap_y"] = random.randint(80, HEIGHT - 80 - GAP)
            pipe["scored"] = False


def draw_pipes():
    for pipe in pipes:
        x = pipe["x"]
        top = pipe["gap_y"]
        bottom = top + GAP
        pygame.draw.rect(screen, PIPE, (x, 0, PIPE_WIDTH, top))
        pygame.draw.rect(screen, PIPE, (x, bottom, PIPE_WIDTH, HEIGHT - bottom))
        pygame.draw.rect(screen, PIPE_DARK, (x - 4, top - 22, PIPE_WIDTH + 8, 22))
        pygame.draw.rect(screen, PIPE_DARK, (x - 4, bottom, PIPE_WIDTH + 8, 22))


def move_bird():
    global bird_y, bird_speed
    bird_speed += GRAVITY
    bird_y += bird_speed
    if bird_y > HEIGHT - BIRD_RADIUS:
        bird_y = HEIGHT - BIRD_RADIUS
        bird_speed = 0
    if bird_y < BIRD_RADIUS:
        bird_y = BIRD_RADIUS
        bird_speed = 0


def draw_bird():
    x = BIRD_X
    y = int(bird_y)
    pygame.draw.circle(screen, BODY, (x, y), BIRD_RADIUS)
    pygame.draw.ellipse(screen, WING, (x - 18, y - 2, 20, 12))
    pygame.draw.polygon(screen, BEAK, [(x + 16, y - 4), (x + 30, y + 2), (x + 16, y + 8)])
    pygame.draw.circle(screen, WHITE, (x + 8, y - 7), 6)
    pygame.draw.circle(screen, BLACK, (x + 10, y - 7), 3)


def draw():
    screen.fill(SKY)
    draw_pipes()
    draw_bird()
    if stream:
        draw_meter()
    draw_text(str(score), font, 30)
    if state == "waiting":
        draw_text("Clap or press SPACE" if stream else "No microphone - press SPACE", small_font, 300)
    if state == "over":
        draw_text("Game over", font, 260)
        draw_text("Clap or press SPACE to try again" if stream else "Press SPACE to try again", small_font, 330)
    pygame.display.update()


stream = start_microphone()

running = True
while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
            jump()

    heard = read_loudness()
    shown_loudness = max(heard, shown_loudness * 0.9)
    if pause > 0:
        pause -= 1
    elif heard > CLAP_LEVEL:
        jump()
        pause = CLAP_PAUSE

    if state == "playing":
        move_bird()
        move_pipes()
        update_score()
        if hit_something():
            state = "over"
            pause = CRASH_PAUSE
    draw()
    clock.tick(FPS)

if stream:
    stream.stop()
    stream.close()
pygame.quit()
