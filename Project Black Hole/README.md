# 🌌 blackhole.py

Simulação em Python de uma **galáxia espiral de partículas** caindo num **buraco negro**, animada em tempo real com câmera 3D.

![Prévia da simulação](preview_blackhole.png)

São cerca de 20 mil partículas coloridas que nascem numa explosão central, se organizam em quatro braços espirais e vão espiralando lentamente até serem engolidas pelo horizonte de eventos, onde há um disco de acreção brilhante e um anel de fótons.

---

## ✨ Funcionalidades

- **Explosão inicial**: as partículas saem do centro e se organizam nos braços da galáxia
- **4 braços em espiral logarítmica** com cores diferentes (rosa, ciano, amarelo e roxo)
- **Queda contínua**: as partículas escorregam pelos braços em direção ao centro e renascem na borda ao cruzar o horizonte
- **Rotação diferencial**: quanto mais perto do centro, mais rápido giram (≈ r⁻¹·⁵, como órbitas de Kepler)
- **Disco de acreção** quente e **anel de fótons** em volta da sombra do buraco negro
- **Câmera 3D com perspectiva**: gire e dê zoom com o mouse
- **Efeitos visuais**: rastro de movimento, brilho (*glow*) e estrelas de fundo
- Tudo vetorizado com **NumPy**, sem laços por partícula

---

## 📦 Requisitos

- Python 3.9 ou superior
- [pygame](https://www.pygame.org/)
- [NumPy](https://numpy.org/)

```bash
pip install pygame numpy
```

---

## ▶️ Como executar

```bash
python blackhole.py
```

### Opções de linha de comando

| Opção | Padrão | Descrição |
|---|---|---|
| `--particles N` | `20000` | Quantidade de partículas da galáxia |
| `--width W` | `1000` | Largura da janela (arredondada para múltiplo de 4) |
| `--height H` | `720` | Altura da janela (arredondada para múltiplo de 4) |
| `--screenshot ARQ.png` | — | Salva um PNG depois de `--frames` quadros e fecha |
| `--frames N` | `150` | Número de quadros antes do screenshot |

Exemplos:

```bash
python blackhole.py --particles 40000                 # mais partículas
python blackhole.py --width 1280 --height 800         # janela maior
python blackhole.py --screenshot print.png --frames 200
```

---

## 🎮 Controles

| Tecla / Ação | Função |
|---|---|
| Arrastar com o mouse | Gira a câmera (horizontal = órbita, vertical = inclinação) |
| Roda do mouse | Zoom |
| `A` | Liga/desliga a rotação automática da câmera |
| `R` | Reinicia a simulação (refaz a explosão) |
| `Espaço` | Pausa/continua |
| `H` | Mostra/esconde o texto na tela |
| `Esc` | Sai |

---

## 🧠 Como funciona

### 1. Espiral logarítmica

Cada partícula tem um raio `r` e pertence a um dos braços. O ângulo dela é calculado assim:

```
ângulo = ângulo_do_braço + PITCH · log(r) + OMEGA · t + giro_extra
```

O termo `PITCH · log(r)` dá a forma de espiral. Como o raio **diminui com o tempo** (a partícula está caindo), o `log(r)` muda, e a partícula **desliza ao longo do braço** enquanto espirala para dentro. Os braços continuam estáveis.

### 2. Queda e rotação

A cada quadro:

```python
r -= INFLOW * (1 + 2.5 / r) * dt     # cai mais rápido perto do centro
giro_extra += SWIRL / r**1.5 * dt    # gira mais rápido perto do centro
```

Quando `r` fica menor que o horizonte de eventos, a partícula **renasce na borda** com novos atributos. Por isso a animação não termina.

### 3. Câmera 3D

As posições 3D são rotacionadas (órbita + inclinação) e projetadas na tela com **perspectiva**: `x_tela = x · f / (distância + profundidade)`. As partículas que ficam **atrás** do buraco negro e dentro da sombra são escondidas, o que cria a silhueta escura no centro.

### 4. Renderização

Em vez de desenhar círculos um por um, o programa usa um **buffer de pixels em NumPy**:

1. Cada partícula **soma sua cor** no pixel onde cai (`np.bincount`)
2. O buffer **desbota** um pouco a cada quadro, o que cria o rastro
3. Uma cópia reduzida e borrada é somada por cima, o que cria o brilho
4. Um *tone mapping* (`1 - exp(-x)`) suaviza as áreas muito claras
5. O resultado vai para a tela com `pygame.surfarray.blit_array`

---

## 🎛️ Parâmetros para experimentar

Todos ficam no topo do `blackhole.py`:

| Parâmetro | O que faz |
|---|---|
| `ARMS` | Número de braços da espiral |
| `PITCH` | Quão enrolados são os braços (mais negativo = mais voltas) |
| `OMEGA` | Velocidade de rotação da galáxia |
| `SWIRL` | Força do redemoinho perto do centro |
| `INFLOW` | Velocidade com que as partículas caem |
| `R_HORIZON` | Tamanho do buraco negro |
| `T_INTRO` | Duração da explosão inicial (segundos) |
| `DUST_FRACTION` | Fração de partículas espalhadas fora dos braços |
| `TRAIL` | Tamanho do rastro (`0` = sem rastro, perto de `1` = rastro longo) |
| `GLOW` | Intensidade do brilho |
| `EXPOSURE` | Brilho geral da imagem |
| `ARM_COLORS` | Cores RGB de cada braço |

Algumas ideias:
- `ARMS = 2` e `PITCH = -3.0` → galáxia de dois braços bem enrolados
- `TRAIL = 0.93` → rastros longos, efeito de longa exposição
- `INFLOW = 0.4` → buraco negro "faminto", engolindo tudo rápido

---

## 🛠️ Solução de problemas

- **Animação travando / FPS baixo**: diminua as partículas (`--particles 10000`) ou o tamanho da janela.
- **Imagem muito clara ou muito escura**: ajuste `EXPOSURE` e `GLOW`.
- **`ModuleNotFoundError: No module named 'pygame'`**: rode `pip install pygame numpy` no mesmo Python que executa o script.

---

## 📁 Estrutura

```
.
├── blackhole.py          # código da simulação
├── preview_blackhole.png # imagem de prévia
└── README.md             # este arquivo
```

---

Inspirado num vídeo de simulação de buraco negro com partículas visto no TikTok (@netcodeshirokuro).
