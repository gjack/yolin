"""Water each plant when its soil gets dry."""

import time

from bot import notify, plants, pump

START_BELOW = 30  # percent
REST = 6 * 60 * 60  # seconds between waterings


def is_thirsty(plant):
    rested = time.time() - plant.last_watered > REST
    return plant.moisture() < START_BELOW and rested


def water(plant):
    pump.run(plant.valve, seconds=4)
    plant.last_watered = time.time()
    notify(f"Watered the {plant.name}")


def main():
    while True:
        for plant in plants:
            if is_thirsty(plant):
                water(plant)
        time.sleep(600)


main()
