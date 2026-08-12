import random
import math
import time
import threading
import pygame
import sys
import os

# ==============================================
#  FINAL: RIGHT TURN (A1→B1) + AMBULANCE (MOVES FREELY)
#  Ambulance now ignores other vehicles and crosses intersection
# ==============================================

defaultRed = 150
defaultYellow = 5
defaultGreen = 20
defaultMinimum = 10
defaultMaximum = 60

signals = []
noOfSignals = 4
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

x = {'right': [0,0,0], 'down': [755,727,697],
     'left': [1400,1400,1400], 'up': [602,627,657]}
y = {'right': [348,370,398], 'down': [0,0,0],
     'left': [498,466,436], 'up': [800,800,800]}

vehicles = {
    'right': {0:[], 1:[], 2:[], 'crossed':0},
    'down':  {0:[], 1:[], 2:[], 'crossed':0},
    'left':  {0:[], 1:[], 2:[], 'crossed':0},
    'up':    {0:[], 1:[], 2:[], 'crossed':0},
}
vehicleTypes = {0:'car', 1:'bus', 2:'truck', 3:'rickshaw', 4:'bike'}
directionNumbers = {0:'right', 1:'down', 2:'left', 3:'up'}

signalCoods = [(530,230),(810,230),(810,570),(530,570)]
signalTimerCoods = [(530,210),(810,210),(810,550),(530,550)]
vehicleCountCoods = [(480,210),(880,210),(880,550),(480,550)]
vehicleCountTexts = ["0", "0", "0", "0"]

stopLines = {'right':590, 'down':330, 'left':800, 'up':535}
defaultStop = {'right':580, 'down':320, 'left':810, 'up':545}
stops = {'right': [580,580,580], 'down': [320,320,320],
         'left': [810,810,810], 'up': [545,545,545]}

mid = {
    'right': {'x':705,'y':445}, 'down': {'x':695,'y':450},
    'left':  {'x':695,'y':425}, 'up':   {'x':695,'y':400}
}
rightTurnMid = {
    'right': {'x': 600, 'y': 370},
    'down':  {'x': 697, 'y': 340},
    'left':  {'x': 790, 'y': 466},
    'up':    {'x': 627, 'y': 525},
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

        # Set initial stop position
        if direction == 'right':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index-1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index-1].stop - vehicles[direction][lane][self.index-1].currentImage.get_rect().width - gap
            else:
                self.stop = defaultStop[direction]  # Initialize with default, will be adjusted below
            temp = self.currentImage.get_rect().width + gap
            x[direction][lane] -= temp
            stops[direction][lane] -= temp
        elif direction == 'left':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index-1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index-1].stop + vehicles[direction][lane][self.index-1].currentImage.get_rect().width + gap
            else:
                self.stop = defaultStop[direction]  # Initialize with default, will be adjusted below
            temp = self.currentImage.get_rect().width + gap
            x[direction][lane] += temp
            stops[direction][lane] += temp
        elif direction == 'down':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index-1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index-1].stop - vehicles[direction][lane][self.index-1].currentImage.get_rect().height - gap
            else:
                self.stop = defaultStop[direction]  # Initialize with default, will be adjusted below
            temp = self.currentImage.get_rect().height + gap
            y[direction][lane] -= temp
            stops[direction][lane] -= temp
        elif direction == 'up':
            if len(vehicles[direction][lane]) > 1 and vehicles[direction][lane][self.index-1].crossed == 0:
                self.stop = vehicles[direction][lane][self.index-1].stop + vehicles[direction][lane][self.index-1].currentImage.get_rect().height + gap
            else:
                self.stop = defaultStop[direction]  # Initialize with default, will be adjusted below
            temp = self.currentImage.get_rect().height + gap
            y[direction][lane] += temp
            stops[direction][lane] += temp

        # Free right turn (will_turn == 2) – ignore red light
        if will_turn == 2:
            if direction == 'right':
                self.stop = stopLines[direction] + 50
            elif direction == 'left':
                self.stop = stopLines[direction] - 50
            elif direction == 'down':
                self.stop = stopLines[direction] + 50
            elif direction == 'up':
                self.stop = stopLines[direction] - 50

        # For ambulance, set stop far ahead so it never stops
        if self.isAmbulance:
            self.stop = 9999

        simulation.add(self)

    def move(self):
        if self.isAmbulance:
            self._move_ambulance()
            return

        dir_name = self.direction

        # RIGHT direction
        if dir_name == 'right':
            if self.crossed == 0 and self.x + self.currentImage.get_rect().width > stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if self.willTurn == 1:   # LEFT turn (to down)
                if self.crossed == 0 or self.x + self.currentImage.get_rect().width < mid[dir_name]['x']:
                    if ((self.x + self.currentImage.get_rect().width <= self.stop or
                         (currentGreen == 0 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.x + self.currentImage.get_rect().width <
                         (vehicles[dir_name][self.lane][self.index-1].x - gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.x += self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, -self.rotateAngle)
                        self.x += 2
                        self.y += 1.8
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            # After turn, stop looking ahead
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.y + self.currentImage.get_rect().height <
                            (vehicles[self.direction][self.lane][self.index-1].y - gap2) or
                            self.x + self.currentImage.get_rect().width <
                            (vehicles[self.direction][self.lane][self.index-1].x - gap2)):
                            self.y += self.speed

            elif self.willTurn == 2:   # RIGHT turn (to up) – Lane A1 → B1
                if self.crossed == 0 or self.x + self.currentImage.get_rect().width < rightTurnMid[dir_name]['x']:
                    if ((self.x + self.currentImage.get_rect().width <= self.stop or
                         (currentGreen == 0 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.x + self.currentImage.get_rect().width <
                         (vehicles[dir_name][self.lane][self.index-1].x - gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.x += self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, self.rotateAngle)
                        self.x += 1.8
                        self.y -= 2.5
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.y > (vehicles[self.direction][self.lane][self.index-1].y +
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().height + gap2)):
                            self.y -= self.speed

            else:   # straight
                if ((self.x + self.currentImage.get_rect().width <= self.stop or self.crossed == 1 or
                     (currentGreen == 0 and currentYellow == 0)) and
                    (self.index == 0 or self.x + self.currentImage.get_rect().width <
                     (vehicles[dir_name][self.lane][self.index-1].x - gap2) or
                     vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                    self.x += self.speed

        # DOWN direction
        elif dir_name == 'down':
            if self.crossed == 0 and self.y + self.currentImage.get_rect().height > stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if self.willTurn == 1:   # LEFT turn (to right)
                if self.crossed == 0 or self.y + self.currentImage.get_rect().height < mid[dir_name]['y']:
                    if ((self.y + self.currentImage.get_rect().height <= self.stop or
                         (currentGreen == 1 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.y + self.currentImage.get_rect().height <
                         (vehicles[dir_name][self.lane][self.index-1].y - gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.y += self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, -self.rotateAngle)
                        self.x -= 2.5
                        self.y += 2
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.x > (vehicles[self.direction][self.lane][self.index-1].x +
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().width + gap2)):
                            self.x -= self.speed

            elif self.willTurn == 2:   # RIGHT turn (to left)
                if self.crossed == 0 or self.y + self.currentImage.get_rect().height < rightTurnMid[dir_name]['y']:
                    if ((self.y + self.currentImage.get_rect().height <= self.stop or
                         (currentGreen == 1 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.y + self.currentImage.get_rect().height <
                         (vehicles[dir_name][self.lane][self.index-1].y - gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.y += self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, self.rotateAngle)
                        self.x += 2.5
                        self.y += 2
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.x < (vehicles[self.direction][self.lane][self.index-1].x -
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().width - gap2)):
                            self.x += self.speed

            else:   # straight
                if ((self.y + self.currentImage.get_rect().height <= self.stop or self.crossed == 1 or
                     (currentGreen == 1 and currentYellow == 0)) and
                    (self.index == 0 or self.y + self.currentImage.get_rect().height <
                     (vehicles[dir_name][self.lane][self.index-1].y - gap2) or
                     vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                    self.y += self.speed

        # LEFT direction
        elif dir_name == 'left':
            if self.crossed == 0 and self.x < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if self.willTurn == 1:   # LEFT turn (to up)
                if self.crossed == 0 or self.x > mid[dir_name]['x']:
                    if ((self.x >= self.stop or (currentGreen == 2 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.x > (vehicles[dir_name][self.lane][self.index-1].x +
                         vehicles[dir_name][self.lane][self.index-1].currentImage.get_rect().width + gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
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
                        if (self.index == 0 or self.y > (vehicles[self.direction][self.lane][self.index-1].y +
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().height + gap2)):
                            self.y -= self.speed

            elif self.willTurn == 2:   # RIGHT turn (to down)
                if self.crossed == 0 or self.x > rightTurnMid[dir_name]['x']:
                    if ((self.x >= self.stop or (currentGreen == 2 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.x > (vehicles[dir_name][self.lane][self.index-1].x +
                         vehicles[dir_name][self.lane][self.index-1].currentImage.get_rect().width + gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.x -= self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, self.rotateAngle)
                        self.x -= 1.8
                        self.y += 2.5
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.y < (vehicles[self.direction][self.lane][self.index-1].y -
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().height - gap2)):
                            self.y += self.speed

            else:   # straight
                if ((self.x >= self.stop or self.crossed == 1 or (currentGreen == 2 and currentYellow == 0)) and
                    (self.index == 0 or self.x > (vehicles[dir_name][self.lane][self.index-1].x +
                     vehicles[dir_name][self.lane][self.index-1].currentImage.get_rect().width + gap2) or
                     vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                    self.x -= self.speed

        # UP direction
        elif dir_name == 'up':
            if self.crossed == 0 and self.y < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1

            if self.willTurn == 1:   # LEFT turn (to right)
                if self.crossed == 0 or self.y > mid[dir_name]['y']:
                    if ((self.y >= self.stop or (currentGreen == 3 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.y > (vehicles[dir_name][self.lane][self.index-1].y +
                         vehicles[dir_name][self.lane][self.index-1].currentImage.get_rect().height + gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.y -= self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, -self.rotateAngle)
                        self.x += 1
                        self.y -= 1
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.x < (vehicles[self.direction][self.lane][self.index-1].x -
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().width - gap2)):
                            self.x += self.speed

            elif self.willTurn == 2:   # RIGHT turn (to left)
                if self.crossed == 0 or self.y > rightTurnMid[dir_name]['y']:
                    if ((self.y >= self.stop or (currentGreen == 3 and currentYellow == 0) or self.crossed == 1) and
                        (self.index == 0 or self.y > (vehicles[dir_name][self.lane][self.index-1].y +
                         vehicles[dir_name][self.lane][self.index-1].currentImage.get_rect().height + gap2) or
                         vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                        self.y -= self.speed
                else:
                    if self.turned == 0:
                        self.rotateAngle += rotationAngle
                        self.currentImage = pygame.transform.rotate(self.originalImage, self.rotateAngle)
                        self.x -= 2
                        self.y -= 1.8
                        if self.rotateAngle >= 90:
                            self.rotateAngle = 90
                            self.turned = 1
                            self.index = 0
                            self.stop = 9999
                    else:
                        if (self.index == 0 or self.x > (vehicles[self.direction][self.lane][self.index-1].x +
                            vehicles[self.direction][self.lane][self.index-1].currentImage.get_rect().width + gap2)):
                            self.x -= self.speed

            else:   # straight
                if ((self.y >= self.stop or self.crossed == 1 or (currentGreen == 3 and currentYellow == 0)) and
                    (self.index == 0 or self.y > (vehicles[dir_name][self.lane][self.index-1].y +
                     vehicles[dir_name][self.lane][self.index-1].currentImage.get_rect().height + gap2) or
                     vehicles[dir_name][self.lane][self.index-1].turned == 1)):
                    self.y -= self.speed

    def _move_ambulance(self):
        # Ambulance moves straight, ignoring all other vehicles and signals
        dir_name = self.direction
        if dir_name == 'right':
            if self.crossed == 0 and self.x + self.currentImage.get_rect().width > stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()
            # Move forward regardless of other vehicles
            self.x += self.speed
        elif dir_name == 'down':
            if self.crossed == 0 and self.y + self.currentImage.get_rect().height > stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()
            self.y += self.speed
        elif dir_name == 'left':
            if self.crossed == 0 and self.x < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()
            self.x -= self.speed
        elif dir_name == 'up':
            if self.crossed == 0 and self.y < stopLines[dir_name]:
                self.crossed = 1
                vehicles[dir_name]['crossed'] += 1
                _on_ambulance_crossed()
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
            signals[i].green = 30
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
                if vc == 'car': nCars += 1
                elif vc == 'bus': nBuses += 1
                elif vc == 'truck': nTrucks += 1
                elif vc == 'rickshaw': nRickshaws += 1
    for v in vehicles[direction][0]:
        if v.crossed == 0:
            nBikes += 1

    gt = math.ceil((nCars*carTime + nRickshaws*rickshawTime + nBuses*busTime +
                    nTrucks*truckTime + nBikes*bikeTime) / (noOfLanes + 1))
    gt = max(defaultMinimum, min(defaultMaximum, gt))
    return gt

def initialize():
    ts1 = TrafficSignal(0, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts1)
    ts2 = TrafficSignal(ts1.red + ts1.yellow + ts1.green, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts2)
    ts3 = TrafficSignal(defaultRed, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts3)
    ts4 = TrafficSignal(defaultRed, defaultYellow, defaultGreen, defaultMinimum, defaultMaximum)
    signals.append(ts4)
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

        vehicle_type = random.randint(0,4)
        lane_number = 0 if vehicle_type == 4 else random.randint(1,2)
        will_turn = 0
        if lane_number == 2:
            temp = random.randint(0,4)
            will_turn = 1 if temp <= 2 else 0
        elif lane_number == 1:
            if random.randint(0,4) <= 2:
                will_turn = 2

        temp = random.randint(0,999)
        a = [400,800,900,1000]
        direction_number = next(i for i, t in enumerate(a) if temp < t)

        Vehicle(lane_number, vehicleTypes[vehicle_type], direction_number,
                directionNumbers[direction_number], will_turn)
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
    pygame.display.set_caption("ATCS - Right Turn A1→B1 + Ambulance (Fixed)")

    background = pygame.image.load(os.path.join(script_dir, 'images', 'mod_int.png')).convert()
    redSignal = pygame.image.load(os.path.join(script_dir, 'images', 'signals', 'red.png')).convert_alpha()
    yellowSignal = pygame.image.load(os.path.join(script_dir, 'images', 'signals', 'yellow.png')).convert_alpha()
    greenSignal = pygame.image.load(os.path.join(script_dir, 'images', 'signals', 'green.png')).convert_alpha()

    font = pygame.font.Font(None, 30)
    fontSmall = pygame.font.Font(None, 22)
    fontTitle = pygame.font.Font(None, 38)

    white = (255, 255, 255)
    black = (0, 0, 0)

    btnW, btnH = 160, 36
    ambulanceButtons = [
        {'rect': pygame.Rect(10, 355, btnW, btnH), 'dir': 0, 'label': 'AMBULANCE → RIGHT'},
        {'rect': pygame.Rect(620, 10, btnW, btnH), 'dir': 1, 'label': 'AMBULANCE ↓ DOWN'},
        {'rect': pygame.Rect(1230, 460, btnW, btnH), 'dir': 2, 'label': 'AMBULANCE ← LEFT'},
        {'rect': pygame.Rect(620, 750, btnW, btnH), 'dir': 3, 'label': 'AMBULANCE ↑ UP'},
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

        screen.blit(background, (0,0))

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
            banner = fontTitle.render(f"🚑 AMBULANCE PRIORITY — {directionNumbers[ambulanceLane].upper()} LANE", True, white, (180, 0, 0))
            screen.blit(banner, (screen.get_width()//2 - banner.get_width()//2, 758))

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