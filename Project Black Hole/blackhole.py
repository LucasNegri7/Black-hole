"""
blackhole.py - Galáxia espiral de partículas caindo num buraco negro.

Requisitos:
    pip install pygame numpy

Como rodar:
    python blackhole.py
    python blackhole.py --particles 40000      # mais partículas
    python blackhole.py --width 1280 --height 800

Controles:
    Arrastar com o mouse  -> gira a câmera (horizontal = órbita, vertical = inclinação)
    Roda do mouse         -> zoom
    A                     -> liga/desliga a rotação automática da câmera
    R                     -> reinicia (refaz a "explosão" inicial)
    Espaço                -> pausa
    H                     -> mostra/esconde o texto na tela
    Esc                   -> sair

Ideia geral:
    - Cada partícula tem um raio r e fica num dos 4 braços de uma espiral
      logarítmica: angulo = braco + PITCH * log(r) + rotação.
    - Com o tempo o raio diminui (a partícula "cai"). Como o ângulo depende de
      log(r), ela escorrega ao longo do braço e espirala para dentro.
    - Perto do centro ela gira cada vez mais rápido (≈ r^-1.5, como uma órbita),
      formando o disco de acreção.
    - Quando cruza o horizonte de eventos, renasce na borda da galáxia.
    - O desenho é feito num buffer NumPy: as partículas somam luz nos pixels,
      o buffer desbota um pouco a cada quadro (rastro) e um brilho borrado
      (glow) é adicionado por cima.
"""

import argparse
import math
import time

import numpy as np
import pygame

# ----------------------------------------------------------------------------
# Parâmetros da simulação (brinque com eles!)
# ----------------------------------------------------------------------------
ARMS = 4                 # número de braços da espiral
PITCH = -1.9             # quão "enrolados" são os braços (negativo = braços arrastados)
R_HORIZON = 0.9          # raio do horizonte de eventos
R_MIN, R_MAX = 1.4, 10.0 # faixa de raios da galáxia
OMEGA = 0.18             # velocidade de rotação do padrão dos braços (rad/s)
SWIRL = 1.3              # rotação extra perto do centro (∝ r^-1.5)
INFLOW = 0.10            # velocidade com que as partículas caem para o centro
T_INTRO = 3.0            # duração da explosão inicial (s)
DUST_FRACTION = 0.18     # fração de partículas fora dos braços (poeira)

DISK_PARTICLES = 3500    # partículas do disco de acreção (perto do buraco)
DISK_SPIN = 2.6
PHOTON_PARTICLES = 1400  # anel de fótons em volta da sombra

TRAIL = 0.78             # 0 = sem rastro, perto de 1 = rastro longo
GLOW = 1.6               # intensidade do brilho
EXPOSURE = 1.1           # "exposição" da imagem final

# cores dos braços (rosa, ciano, amarelo, roxo)
ARM_COLORS = np.array([
    [255, 70, 180],
    [60, 190, 255],
    [255, 200, 60],
    [150, 90, 255],
], dtype=np.float32) / 255.0

rng = np.random.default_rng()


# ----------------------------------------------------------------------------
# Galáxia (braços em espiral)
# ----------------------------------------------------------------------------
class Galaxy:
    def __init__(self, n):
        self.n = n
        self.reset()

    def reset(self):
        n = self.n
        self.t = 0.0
        self.arm = np.empty(n, dtype=np.int64)
        self.r = np.empty(n, dtype=np.float32)
        self.off = np.empty(n, dtype=np.float32)
        self.z = np.empty(n, dtype=np.float32)
        self.bright = np.empty(n, dtype=np.float32)
        self.extra = np.zeros(n, dtype=np.float32)
        # mais partículas perto do centro (u**1.5 concentra perto de R_MIN)
        r = R_MIN + (R_MAX - R_MIN) * rng.random(n) ** 1.5
        self._fill(np.arange(n), r)

    def _fill(self, idx, r):
        """Sorteia braço, posição angular, altura e brilho para as partículas idx."""
        k = len(idx)
        arm = rng.integers(0, ARMS, k)
        # largura do braço ~ constante em distância, então em ângulo é ~1/r
        sigma = 0.35 / r + 0.05
        off = arm * (2 * np.pi / ARMS) + rng.normal(0, 1, k) * sigma
        # uma parte vira "poeira" espalhada fora dos braços
        dust = rng.random(k) < DUST_FRACTION
        off[dust] = rng.random(dust.sum()) * 2 * np.pi
        bright = rng.uniform(0.35, 1.0, k)
        bright[dust] *= 0.45
        stars = rng.random(k) < 0.04          # algumas estrelas bem brilhantes
        bright[stars] *= 3.0

        self.arm[idx] = arm
        self.r[idx] = r
        self.off[idx] = off
        self.z[idx] = rng.normal(0, 1, k) * (0.05 + 0.012 * r)
        self.bright[idx] = bright
        self.extra[idx] = 0.0

    def update(self, dt):
        self.t += dt
        # cai mais rápido perto do centro
        self.r -= INFLOW * (1.0 + 2.5 / self.r) * dt
        # gira mais rápido perto do centro (tipo órbita de Kepler)
        self.extra += SWIRL / self.r ** 1.5 * dt
        # quem passou do horizonte renasce na borda
        dead = np.nonzero(self.r < R_HORIZON * 1.08)[0]
        if len(dead):
            self._fill(dead, rng.uniform(0.75 * R_MAX, R_MAX, len(dead)).astype(np.float32))

    def points(self):
        """Retorna posições 3D (n,3) e cores RGB já multiplicadas pelo brilho (n,3)."""
        s = min(self.t / T_INTRO, 1.0)
        e = 1 - (1 - s) ** 3                       # easing da explosão
        r = self.r * e
        theta = (self.off + PITCH * np.log(self.r) + OMEGA * self.t
                 + self.extra + (1 - e) * 4.0)     # um giro extra durante a explosão

        pos = np.empty((self.n, 3), dtype=np.float32)
        pos[:, 0] = r * np.cos(theta)
        pos[:, 1] = r * np.sin(theta)
        pos[:, 2] = self.z * e

        # cor: cor do braço, puxando para branco perto do núcleo
        col = ARM_COLORS[self.arm]
        w = np.clip((R_MIN * 1.3 / self.r) ** 2, 0, 1)[:, None] * 0.6
        col = col * (1 - w) + w
        # mais brilho no centro, borda some suavemente
        edge = np.clip((R_MAX - self.r) / (0.25 * R_MAX), 0, 1)
        b = self.bright * (0.75 + 0.8 * (R_MIN / self.r) ** 0.8) * edge
        b *= 1 + 2.5 * (1 - e)                     # explosão começa bem brilhante
        return pos, col * b[:, None] * 0.32


# ----------------------------------------------------------------------------
# Disco de acreção (anel quente e rápido colado no buraco negro)
# ----------------------------------------------------------------------------
class AccretionDisk:
    def __init__(self, n):
        self.n = n
        self.r = rng.uniform(R_HORIZON * 1.15, R_HORIZON * 2.0, n).astype(np.float32)
        self.theta = rng.random(n).astype(np.float32) * 2 * np.pi
        self.z = rng.normal(0, 0.015, n).astype(np.float32)
        hot = np.array([1.0, 0.85, 0.7], dtype=np.float32)
        warm = np.array([1.0, 0.45, 0.15], dtype=np.float32)
        w = ((self.r - R_HORIZON * 1.15) / (R_HORIZON * 0.85))[:, None]
        self.col = (hot * (1 - w) + warm * w) * rng.uniform(0.3, 0.8, n)[:, None]

    def update(self, dt):
        self.theta += DISK_SPIN / self.r ** 1.5 * dt

    def points(self, intro):
        pos = np.empty((self.n, 3), dtype=np.float32)
        pos[:, 0] = self.r * np.cos(self.theta)
        pos[:, 1] = self.r * np.sin(self.theta)
        pos[:, 2] = self.z
        return pos, self.col * intro


# ----------------------------------------------------------------------------
# Câmera 3D simples com perspectiva
# ----------------------------------------------------------------------------
class Camera:
    def __init__(self):
        self.yaw = 0.0
        self.tilt = 1.15        # 0 = vista de cima, ~1.57 = de lado
        self.dist = 22.0
        self.auto = True

    def project(self, pos, w, h):
        """Projeta pontos 3D na tela. Retorna x, y (pixels), profundidade e escala."""
        cy_, sy_ = math.cos(self.yaw), math.sin(self.yaw)
        ct, st = math.cos(self.tilt), math.sin(self.tilt)
        x, y, z = pos[:, 0], pos[:, 1], pos[:, 2]
        x1 = x * cy_ - y * sy_
        y1 = x * sy_ + y * cy_
        y2 = y1 * ct - z * st            # vertical na tela
        depth = y1 * st + z * ct         # positivo = mais longe
        denom = self.dist + depth
        f = min(w, h) * 1.25
        scale = f / np.maximum(denom, 0.1)
        sx = w / 2 + x1 * scale
        sy = h / 2 + y2 * scale
        return sx, sy, depth, scale, denom

    def shadow_radius(self, w, h):
        f = min(w, h) * 1.25
        return f * R_HORIZON * 1.3 / self.dist


# ----------------------------------------------------------------------------
# Renderização num buffer NumPy
# ----------------------------------------------------------------------------
class Renderer:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = np.zeros((h, w, 3), dtype=np.float32)
        # estrelas de fundo fixas
        k = 500
        self.bg_idx = rng.integers(0, w * h, k)
        self.bg_col = (rng.uniform(0.05, 0.35, k)[:, None]
                       * np.array([0.8, 0.85, 1.0], dtype=np.float32))
        self.photon_ang = rng.random(PHOTON_PARTICLES) * 2 * np.pi
        self.photon_jit = rng.normal(0, 1, PHOTON_PARTICLES)

    def clear(self):
        self.buf[:] = 0

    def splat(self, sx, sy, col):
        """Soma a cor de cada ponto no pixel correspondente."""
        w, h = self.w, self.h
        ix = sx.astype(np.int32)
        iy = sy.astype(np.int32)
        ok = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
        idx = iy[ok] * w + ix[ok]
        c = col[ok]
        flat = self.buf.reshape(-1, 3)
        for ch in range(3):
            flat[:, ch] += np.bincount(idx, weights=c[:, ch], minlength=w * h)

    def glow(self, img):
        """Brilho: reduz 4x, borra e amplia de novo (barato e bonito)."""
        h, w = self.h, self.w
        small = img.reshape(h // 4, 4, w // 4, 4, 3).mean(axis=(1, 3))
        for _ in range(3):
            small = (small + np.roll(small, 1, 0) + np.roll(small, -1, 0)) / 3
            small = (small + np.roll(small, 1, 1) + np.roll(small, -1, 1)) / 3
        return np.repeat(np.repeat(small, 4, axis=0), 4, axis=1)

    def draw(self, cam, galaxy, disk, t_scene):
        w, h = self.w, self.h
        self.buf *= TRAIL

        intro = min(galaxy.t / T_INTRO, 1.0)
        p1, c1 = galaxy.points()
        p2, c2 = disk.points(intro)
        pos = np.concatenate([p1, p2])
        col = np.concatenate([c1, c2])

        sx, sy, depth, scale, denom = cam.project(pos, w, h)
        # perto da câmera = um pouco mais brilhante
        col = col * np.clip(cam.dist / denom, 0.3, 3.0)[:, None]

        # sombra do buraco negro: esconde o que está ATRÁS do centro
        rs = cam.shadow_radius(w, h)
        d2 = (sx - w / 2) ** 2 + (sy - h / 2) ** 2
        hidden = (depth > 0) & (d2 < rs * rs)
        visible = ~hidden & (denom > 0.5)
        self.splat(sx[visible], sy[visible], col[visible])

        # anel de fótons (sempre de frente para a câmera)
        ang = self.photon_ang + t_scene * 0.6
        rr = rs * 1.06 + self.photon_jit * 0.9
        px = w / 2 + rr * np.cos(ang)
        py = h / 2 + rr * np.sin(ang)
        flick = 0.10 + 0.08 * np.sin(ang * 7 + t_scene * 3)
        pcol = np.array([1.0, 0.85, 0.7], dtype=np.float32) * (flick * intro)[:, None]
        self.splat(px, py, pcol)

        img = self.buf + GLOW * self.glow(self.buf)
        flat = img.reshape(-1, 3)
        flat[self.bg_idx] += self.bg_col
        out = 1.0 - np.exp(-img * EXPOSURE)      # tone mapping suave
        return (out * 255).astype(np.uint8)


# ----------------------------------------------------------------------------
# Loop principal
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Galáxia espiral de partículas")
    ap.add_argument("--particles", type=int, default=20000)
    ap.add_argument("--width", type=int, default=1000)
    ap.add_argument("--height", type=int, default=720)
    ap.add_argument("--screenshot", help="salva um PNG depois de --frames quadros e sai")
    ap.add_argument("--frames", type=int, default=150)
    args = ap.parse_args()

    w = args.width // 4 * 4                       # múltiplos de 4 (por causa do glow)
    h = args.height // 4 * 4

    pygame.init()
    screen = pygame.display.set_mode((w, h))
    pygame.display.set_caption("blackhole.py")
    font = pygame.font.SysFont("consolas,menlo,monospace", 14)
    clock = pygame.time.Clock()

    galaxy = Galaxy(args.particles)
    disk = AccretionDisk(DISK_PARTICLES)
    cam = Camera()
    rend = Renderer(w, h)

    paused = False
    show_hud = True
    dragging = False
    t_scene = 0.0
    frame = 0
    fps_smooth = 30.0
    last = time.perf_counter()

    running = True
    while running:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    running = False
                elif ev.key == pygame.K_SPACE:
                    paused = not paused
                elif ev.key == pygame.K_r:
                    galaxy.reset()
                    rend.clear()
                elif ev.key == pygame.K_a:
                    cam.auto = not cam.auto
                elif ev.key == pygame.K_h:
                    show_hud = not show_hud
            elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                dragging = True
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                dragging = False
            elif ev.type == pygame.MOUSEMOTION and dragging:
                dx, dy = ev.rel
                cam.yaw -= dx * 0.006
                cam.tilt = min(max(cam.tilt + dy * 0.006, 0.0), 1.55)
            elif ev.type == pygame.MOUSEWHEEL:
                cam.dist = min(max(cam.dist * (0.9 ** ev.y), 6.0), 60.0)

        # passo de tempo (fixo no modo screenshot, real no modo normal)
        if args.screenshot:
            dt = 1 / 30
        else:
            dt = min(clock.tick(60) / 1000.0, 0.05)

        if not paused:
            galaxy.update(dt)
            disk.update(dt)
            t_scene += dt
            if cam.auto and not dragging:
                cam.yaw += 0.08 * dt

        frame_rgb = rend.draw(cam, galaxy, disk, t_scene)
        pygame.surfarray.blit_array(screen, frame_rgb.transpose(1, 0, 2))

        now = time.perf_counter()
        fps_smooth = 0.9 * fps_smooth + 0.1 * (1.0 / max(now - last, 1e-6))
        last = now

        if show_hud:
            info = (f"> python blackhole.py    particles: {args.particles}  |  "
                    f"3d camera  |  {fps_smooth:4.0f} fps")
            help_ = "arrastar: girar   roda: zoom   A: auto-rotação   R: reiniciar   espaço: pausa   H: esconder"
            screen.blit(font.render(info, True, (170, 170, 170)), (12, h - 40))
            screen.blit(font.render(help_, True, (100, 100, 100)), (12, h - 22))

        pygame.display.flip()
        frame += 1
        if args.screenshot and frame >= args.frames:
            pygame.image.save(screen, args.screenshot)
            running = False

    pygame.quit()


if __name__ == "__main__":
    main()
