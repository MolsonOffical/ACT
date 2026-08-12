import random
import math
import time
import threading
import pygame
import sys
import os

# ==============================================
#  T-JUNCTION VERSION: TOP + BOTTOM + RIGHT ROADS ONLY
#  (LEFT road removed entirely — this is now a 3-approach intersection)
#
#  Road roles:
#    'down' = TOP road    (vehicles spawn at top, travel downward)
#                          -> ALWAYS goes straight through to the bottom
#                          road. Turning onto the right road from here
#                          has been removed entirely.
#    'up'   = BOTTOM road (vehicles spawn at bottom, travel upward)
#                          -> ALWAYS goes straight through to the top road.
#                          Turning onto the right road from here has also
#                          been removed, so neither vertical road can ever
#                          turn.
#    'left' = RIGHT road  (vehicles spawn at the right edge, travel left,
#                          and MUST turn upward onto the top road — there
#                          is no straight-through movement for this road
#                          because the old LEFT road no longer exists)
#
#  AMBULANCE priority system preserved, restricted to these 3 roads.
# ==============================================

defaultRed = 150
defaultYellow = 5
defaultGreen = 20
defaultMinimum = 10
defaultMaximum = 60

signals = []
noOfSignals = 3
simTime = 300
timeElapsed = 0

currentGreen = 0
nextGreen = (currentGreen + 1) % noOfSignals
currentYellow = 0

ambulanceActive = False
ambulanceLane = -1
ambulanceLock = threading.Lock()

carTime = 2
bikeTime = 1
rickshawTime = 2.25
busTime = 2.5
truckTime = 2.5
noOfLanes = 2

speeds = {
    'car': 2.25, 'bus': 1.8, 'truck': 1.8,
    'rickshaw': 2, 'bike': 2.5, 'ambulance': 2.25
}

# 'right' road removed completely from all coordinate/state dictionaries below.
x = {'down': [755, 727, 697],
     'left': [1400, 1400, 1400],
     'up':   [602, 627, 657]}
y = {'down': [0, 0, 0],
     'left': [498, 466, 436],
     'up':   [800, 800, 800]}

vehicles = {
    'down': {0: [], 1: [], 2: [], 'crossed': 0},
    'left': {0: [], 1: [], 2: [], 'crossed': 0},
    'up':   {0: [], 1: [], 2: [], 'crossed': 0},
}
vehicleTypes = {0: 'car', 1: 'bus', 2: 'truck', 3: 'rickshaw', 4: 'bike'}

# Signal index 0 -> down (top road), 1 -> up (bottom road), 2 -> left (right road)
directionNumbers = {0: 'down', 1: 'up', 2: 'left'}

# Repositioned for a 3-signal T-junction. Tune these to match your actual
# background art if you swap in a dedicated T-junction image asset.
signalCoods = [(810, 230), (530, 570), (810, 570)]
signalTimerCoods = [(810, 210), (530, 550), (810, 550)]
vehicleCountCoods = [(880, 210), (480, 550), (880, 550)]
vehicleCountTexts = ["0", "0", "0"]

stopLines = {'down': 330, 'left': 800, 'up': 535}
defaultStop = {'down': 320, 'left': 810, 'up': 545}
stops = {'down': [320, 320, 320],
         'left': [810, 810, 810],
         'up':   [545, 545, 545]}

mid = {
    'down': {'x': 695, 'y': 450},
    'left': {'x': 695, 'y': 425},
    'up':   {'x': 695, 'y': 400},
}
# Only ONE turn exists anywhere in this T-junction now:
#   left  -> ALWAYS turns UP onto the top road (willTurn == 1, forced)
#   down  -> NO turn geometry; always goes straight.
#   up    -> NO turn geometry; always goes straight. (previously it could
#            turn onto the right road — this has been removed so that no
#            vehicle coming up/down the vertical road can ever head right.)
rightTurnMid = {
    'left': {'x': 790, 'y': 466},
}
rotationAngle = 3
gap = 15
gap2 = 15

pygame.init()
simulation = pygame.sprite.Group()


class TrafficSignal:
    def __init__(self, red, yellow, green, minimum, maximum):
        self.red = red
        self.yellow = yellow
        self.green = green
        self.minimum = minimum
        self.maximum = maximum
        self.signalText = "30"
        self.totalGreenTime = 0


class Vehicle(pygame.sprite.Sprite):
    def __init__(self, lane, vehicleClass, direction_number, direction, will_turn):
        pygame.sprite.Sprite.__init__(self)
        self.lane = lane
        self.vehicleClass = vehicleClass
        self.speed = speeds[vehicleClass]
        self.direction_number = direction_number
        self.direction = direction
        self.x = x[direction][lane]
        self.y = y[direction][lane]
        self.crossed = 0
        self.willTurn = will_turn
        self.turned = 0
        self.rotateAngle = 0
        self.isAmbulance = (vehicleClass == 'ambulance')

        vehicles[direction][lane].append(self)
        self.index = len(vehicles[direction][lane]) - 1

        script_dir = os.path.dirname(os.path.abspath(__file__))
        path = f"Simulator/images/{direction}/{vehicleClass}.png"
        self.originalImage = pygame.image.load(path).convert_alpha()
        self.currentImage = self.originalImage.copy()

        # Set initial stop position (queueing behind vehicles ahead)
        if direction == 'left':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index - 1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index - 1].stop + \
                    vehicles[direction][lane][self.index - 1].currentImage.get_rect().width + gap
            else:
                self.stop = defaultStop[direction]
            temp = self.currentImage.get_rect().width + gap
            x[direction][lane] += temp
            stops[direction][lane] += temp
        elif direction == 'down':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index - 1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index - 1].stop - \
                    vehicles[direction][lane][self.index - 1].currentImage.get_rect().height - gap
            else:
                self.stop = defaultStop[direction]
            temp = self.currentImage.get_rect().height + gap
            y[direction][lane] -= temp
            stops[direction][lane] -= temp
        elif direction == 'up':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index - 1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index - 1].stop + \
                    vehicles[direction][lane][self.index - 1].currentImage.get_rect().height + gap
            else:
                self.stop = defaultStop[direction]
            temp = self.currentImage.get_rect().height + gap
            y[direction][lane] += temp
            stops[direction][lane] += temp

        # Neither 'down' nor 'up' ever turn anymore, so no free-turn-on-red
        # stop-line override is needed for them. The RIGHT ROAD ('left')
        # intentionally has no override either: per the required behaviour
        # it must fully stop at red and only proceed on green.

        # Ambulance never stops for anyone
        if self.isAmbulance:
            self.stop = 9999

        simulation.add(self)

    def move(self):
        if self.isAmbulance:
            self._move_ambulance()
            return

        dir_name = self.direction

        # ---------------- DOWN direction (TOP ROAD, travels downward) ----------------
        # Always goes straight through to the bottom road. No turn geometry
        # exists for this direction anymore -- it can never go left or right.
        if dir_name == 'down':
            if self.crossed == 0 and self.y + self.currentImage.get_rect().height > stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if ((self.y + self.currentImage.get_rect().height <= self.stop or self.crossed == 1 or
                 (currentGreen == 0 and currentYellow == 0)) and
                (self.index == 0 or self.y + self.currentImage.get_rect().height <
                 (vehicles[dir_name][self.lane][self.index - 1].y - gap2) or
                 vehicles[dir_name][self.lane][self.index - 1].turned == 1)):
                self.y += self.speed

        # ---------------- UP direction (BOTTOM ROAD, travels upward) ----------------
        # Always goes straight through to the top road. No turn geometry
        # exists for this direction anymore -- it can never go left or right.
        elif dir_name == 'up':
            if self.crossed == 0 and self.y < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if ((self.y >= self.stop or self.crossed == 1 or (currentGreen == 1 and currentYellow == 0)) and
                (self.index == 0 or self.y > (vehicles[dir_name][self.lane][self.index - 1].y +
                                               vehicles[dir_name][self.lane][self.index - 1].currentImage.get_rect().height + gap2) or
                 vehicles[dir_name][self.lane][self.index - 1].turned == 1)):
                self.y -= self.speed

        # ---------------- LEFT direction (RIGHT ROAD) ----------------
        # No straight movement exists for this road (there is no exit to the
        # left). Every vehicle here MUST stop at red, and on green cross the
        # intersection then rotate 90 degrees to continue upward on the top
        # road. will_turn is always forced to 1 for this direction at spawn time.
        elif dir_name == 'left':
            if self.crossed == 0 and self.x < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if self.crossed == 0 or self.x > mid[dir_name]['x']:
                if ((self.x >= self.stop or (currentGreen == 2 and currentYellow == 0) or self.crossed == 1) and
                    (self.index == 0 or self.x > (vehicles[dir_name][self.lane][self.index - 1].x +
                                                   vehicles[dir_name][self.lane][self.index - 1].currentImage.get_rect().width + gap2) or
                     vehicles[dir_name][self.lane][self.index - 1].turned == 1)):
                    self.x -= self.speed
            else:
                if self.turned == 0:
                    self.rotateAngle += rotationAngle
                    self.currentImage = pygame.transform.rotate(self.originalImage, -self.rotateAngle)
                    self.x -= 1.8
                    self.y -= 2.5
                    if self.rotateAngle >= 90:
                        self.rotateAngle = 90
                        self.turned = 1
                        self.index = 0
                        self.stop = 9999
                else:
                    if (self.index == 0 or self.y > (vehicles[self.direction][self.lane][self.index - 1].y +
                                                      vehicles[self.direction][self.lane][self.index - 1].currentImage.get_rect().height + gap2)):
                        self.y -= self.speed

    def _move_ambulance(self):
        dir_name = self.direction

        if dir_name == 'down':
            if self.crossed == 0 and self.y + self.currentImage.get_rect().height > stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()
            self.y += self.speed

        elif dir_name == 'up':
            if self.crossed == 0 and self.y < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()
            self.y -= self.speed

        elif dir_name == 'left':
            if self.crossed == 0 and self.x < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()

            if self.crossed == 0 or self.x > mid[dir_name]['x']:
                self.x -= self.speed
            else:
                if self.turned == 0:
                    self.rotateAngle += rotationAngle
                    self.currentImage = pygame.transform.rotate(self.originalImage, -self.rotateAngle)
                    self.x -= 1.8
                    self.y -= 2.5
                    if self.rotateAngle >= 90:
                        self.rotateAngle = 90
                        self.turned = 1
                else:
                    self.y -= self.speed


def _on_ambulance_crossed():
    global ambulanceActive, ambulanceLane
    with ambulanceLock:
        ambulanceActive = False
        ambulanceLane = -1
    print("✅ Ambulance has crossed. Resuming normal control.")


def spawnAmbulance(direction_number):
    global ambulanceActive, ambulanceLane, currentGreen, currentYellow, nextGreen
    direction = directionNumbers[direction_number]
    with ambulanceLock:
        if ambulanceActive:
            print("Ambulance already active!")
            return
        ambulanceActive = True
        ambulanceLane = direction_number

    currentYellow = 0
    for i in range(noOfSignals):
        if i == direction_number:
            signals[i].green = 10
            signals[i].yellow = defaultYellow
            signals[i].red = 0
        else:
            signals[i].green = 0
            signals[i].yellow = 0
            signals[i].red = 40
    currentGreen = direction_number
    nextGreen = (currentGreen + 1) % noOfSignals

    Vehicle(1, 'ambulance', direction_number, direction, 0)
    print(f"🚑 AMBULANCE spawned in {direction.upper()} lane")


def countVehiclesWaiting(direction):
    total = 0
    for lane in range(3):
        for v in vehicles[direction][lane]:
            if v.crossed == 0:
                total += 1
    return total


def pickNextGreenMinMax():
    global nextGreen
    counts = [countVehiclesWaiting(directionNumbers[i]) for i in range(noOfSignals)]
    best, bestCount = -1, -1
    for i in range(noOfSignals):
        if i == currentGreen:
            continue
        if counts[i] > bestCount:
            bestCount = counts[i]
            best = i
    nextGreen = best if best != -1 else (currentGreen + 1) % noOfSignals


def computeGreenTime(direction):
    nCars = nBikes = nBuses = nTrucks = nRickshaws = 0
    for lane in range(1, 3):
        for v in vehicles[direction][lane]:
            if v.crossed == 0:
                vc = v.vehicleClass
                if vc == 'car':
                    nCars += 1
                elif vc == 'bus':
                    nBuses += 1
                elif vc == 'truck':
                    nTrucks += 1
                elif vc == 'rickshaw':
                    nRickshaws += 1
    for v in vehicles[direction][0]:
        if v.crossed == 0:
            nBikes += 1

    gt = math.ceil((nCars * carTime + nRickshaws * rickshawTime + nBuses * busTime +
                     nTrucks * truckTime + nBikes * bikeTime) / (noOfLanes + 1))
    gt = max(defaultMinimum, min(defaultMaximum, gt))
    return gt


def initialize():
    ts1 = TrafficSignal(0, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts1)
    ts2 = TrafficSignal(ts1.red + ts1.yellow + ts1.green, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts2)
    ts3 = TrafficSignal(defaultRed, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts3)
    repeat()


def repeat():
    global currentGreen, currentYellow, nextGreen
    while signals[currentGreen].green > 0:
        if ambulanceActive and ambulanceLane != currentGreen:
            break
        updateValues()
        time.sleep(1)

    currentYellow = 1
    for i in range(3):
        stops[directionNumbers[currentGreen]][i] = defaultStop[directionNumbers[currentGreen]]
        for vehicle in vehicles[directionNumbers[currentGreen]][i]:
            vehicle.stop = defaultStop[directionNumbers[currentGreen]]

    while signals[currentGreen].yellow > 0:
        updateValues()
        time.sleep(1)
    currentYellow = 0

    signals[currentGreen].green = defaultGreen
    signals[currentGreen].yellow = defaultYellow
    signals[currentGreen].red = defaultRed

    if not ambulanceActive:
        pickNextGreenMinMax()
        signals[nextGreen].green = computeGreenTime(directionNumbers[nextGreen])

    currentGreen = nextGreen
    nextGreen = (currentGreen + 1) % noOfSignals
    signals[nextGreen].red = signals[currentGreen].yellow + signals[currentGreen].green
    repeat()


def updateValues():
    for i in range(noOfSignals):
        if i == currentGreen:
            if currentYellow == 0:
                signals[i].green -= 1
                signals[i].totalGreenTime += 1
            else:
                signals[i].yellow -= 1
        else:
            signals[i].red -= 1


def generateVehicles():
    while True:
        total = sum(len(vehicles[d][lane]) for d in vehicles for lane in range(3))
        if total > 65:
            time.sleep(1.0)
            continue

        vehicle_type = random.randint(0, 4)
        lane_number = 0 if vehicle_type == 4 else random.randint(1, 2)

        temp = random.randint(0, 999)
        # spawn distribution across the 3 remaining roads: down 40%, up 30%, left(right road) 30%
        a = [400, 700, 1000]
        direction_number = next(i for i, t in enumerate(a) if temp < t)
        direction = directionNumbers[direction_number]

        will_turn = 0
        if direction == 'left':
            # Right-road vehicles ALWAYS turn up — no straight movement is possible
            will_turn = 1
        # direction == 'down' or 'up' -> will_turn stays 0 always; neither
        # vertical road ever turns anymore, so no vehicle from either can
        # head left or right.

        Vehicle(lane_number, vehicleTypes[vehicle_type], direction_number, direction, will_turn)
        time.sleep(0.9)


def simulationTime():
    global timeElapsed
    while True:
        timeElapsed += 1
        time.sleep(1)
        if timeElapsed == simTime:
            total = sum(vehicles[d]['crossed'] for d in vehicles)
            print(f"\n=== SIMULATION ENDED ===\nTotal vehicles passed: {total} | Time: {timeElapsed}s")
            os._exit(1)


class Main:
    script_dir = os.path.dirname(os.path.abspath(__file__))

    threading.Thread(target=simulationTime, daemon=True).start()
    threading.Thread(target=initialize, daemon=True).start()
    threading.Thread(target=generateVehicles, daemon=True).start()

    screen = pygame.display.set_mode((1400, 800))
    pygame.display.set_caption("ATCS - T-Junction (Top + Bottom + Right Road) + Ambulance")

    background = pygame.image.load(os.path.join(script_dir, 'images', 'mod_int.png')).convert()
    redSignal = pygame.image.load(os.path.join(script_dir, 'images', 'signals', 'red.png')).convert_alpha()
    yellowSignal = pygame.image.load(os.path.join(script_dir, 'images', 'signals', 'yellow.png')).convert_alpha()
    greenSignal = pygame.image.load(os.path.join(script_dir, 'images', 'signals', 'green.png')).convert_alpha()

    font = pygame.font.Font(None, 30)
    fontSmall = pygame.font.Font(None, 22)
    fontTitle = pygame.font.Font(None, 38)

    white = (255, 255, 255)
    black = (0, 0, 0)

    maskGrassColor = background.get_at((20, 20))
    leftRoadMaskRect = pygame.Rect(-7, 0, 600, 900)

    btnW, btnH = 160, 36
    ambulanceButtons = [
        {'rect': pygame.Rect(620, 10, btnW, btnH), 'dir': 0, 'label': 'AMBULANCE \u2193 DOWN'},
        {'rect': pygame.Rect(620, 750, btnW, btnH), 'dir': 1, 'label': 'AMBULANCE \u2191 UP'},
        {'rect': pygame.Rect(1230, 460, btnW, btnH), 'dir': 2, 'label': 'AMBULANCE \u2190 RIGHT ROAD'},
    ]

    clock = pygame.time.Clock()

    while True:
        mousePos = pygame.mouse.get_pos()
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                sys.exit()
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                for btn in ambulanceButtons:
                    if btn['rect'].collidepoint(event.pos):
                        threading.Thread(target=spawnAmbulance, args=(btn['dir'],), daemon=True).start()

        screen.blit(background, (0, 0))
        pygame.draw.rect(screen, maskGrassColor, leftRoadMaskRect)

        for i in range(noOfSignals):
            if i == currentGreen:
                if currentYellow == 1:
                    signals[i].signalText = signals[i].yellow if signals[i].yellow > 0 else "STOP"
                    screen.blit(yellowSignal, signalCoods[i])
                else:
                    signals[i].signalText = signals[i].green if signals[i].green > 0 else "SLOW"
                    screen.blit(greenSignal, signalCoods[i])
            else:
                signals[i].signalText = signals[i].red if signals[i].red <= 10 else "---"
                screen.blit(redSignal, signalCoods[i])

        for i in range(noOfSignals):
            screen.blit(font.render(str(signals[i].signalText), True, white, black), signalTimerCoods[i])
            screen.blit(font.render(str(vehicles[directionNumbers[i]]['crossed']), True, black, white), vehicleCountCoods[i])

        screen.blit(font.render(f"Time: {timeElapsed}s", True, black, white), (1100, 50))

        if ambulanceActive:
            banner = fontTitle.render(f"\U0001F691 AMBULANCE PRIORITY — {directionNumbers[ambulanceLane].upper()} LANE", True, white, (180, 0, 0))
            screen.blit(banner, (screen.get_width() // 2 - banner.get_width() // 2, 758))

        for btn in ambulanceButtons:
            hovering = btn['rect'].collidepoint(mousePos)
            col = (80, 0, 0) if ambulanceActive else (220, 50, 50) if hovering else (160, 20, 20)
            pygame.draw.rect(screen, col, btn['rect'], border_radius=6)
            label = fontSmall.render(btn['label'], True, white)
            screen.blit(label, (btn['rect'].x + 8, btn['rect'].y + 8))

        for vehicle in list(simulation):
            if vehicle.isAmbulance:
                t = pygame.time.get_ticks()
                if (t // 250) % 2 == 0:
                    flash = pygame.Rect(vehicle.x - 4, vehicle.y - 4,
                                        vehicle.currentImage.get_width() + 8,
                                        vehicle.currentImage.get_height() + 8)
                    pygame.draw.rect(screen, (255, 0, 0), flash, 3)
            screen.blit(vehicle.currentImage, (vehicle.x, vehicle.y))
            vehicle.move()

        pygame.display.update()
        clock.tick(60)


if __name__ == "__main__":
    Main()