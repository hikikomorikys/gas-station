import random
import heapq
import math
from collections import deque

# Входные параметры
class Config:
    simulationDays = 7 # длительность симуляции
    initialPumps = 2 # начальное количество доступных колонок
    maxPumps = 10 # максимальный лимит колонок
    defaultFlowRate = 20.0  # скорость подачи топлива, л/мин
    queueThreshold = 12.0  # порог ожидания, после которого мы расширяем АЗС, мин.
    expansionDelay = 2 * 24 * 60  # (2880 мин) - задержка в 2 дня перед открытием новой колонки
    initialFuel = 10000.0  # начальный запас бензина в резервуарах, л
    maxFuelCapacity = 15000.0  # объем всех цистерн АЗС, л
    deliveryInterval = 24 * 60  # частота приезда бензовоза (раз в 24 часа)
    deliveryVolume = 10000.0  # сколько литров бензина привозит бензовоз за один рейс
    deliveryDuration = 30.0  # время, которое бензовоз тратит на слив топлива
    randomSeed = 42

# Сущности и их параметры
class Car:
    def __init__(self, car_id, tank_cap, fuel_level, desired, arr_time):
        self.id = car_id
        self.tankCapacity = tank_cap
        self.fuelLevel = fuel_level
        self.desiredFuel = desired
        self.arrivalTime = arr_time
        self.startServiceTime = None
        self.endServiceTime = None

class FuelPump:
    def __init__(self, pump_id, flow_rate, opened_at_day):
        self.id = pump_id
        self.flowRate = flow_rate
        self.busy = False
        self.currentCar = None
        self.openedAtDay = opened_at_day
        self.totalWorkTime = 0.0

class Event:
    def __init__(self, time, type_name, car=None, pump=None):
        self.time = time
        self.type_name = type_name
        self.car = car
        self.pump = pump
    def __lt__(self, other):
        return self.time < other.time

class GasStationSimulation:
    def __init__(self, config):
        self.cfg = config
        self.time = 0.0
        self.events = []
        self.queue = deque()
        self.pumps = [FuelPump(i + 1, self.cfg.defaultFlowRate, 0) for i in range(self.cfg.initialPumps)]
        self.fuelReserve = self.cfg.initialFuel
        self.allocatedFuel = 0.0
        self.expansionScheduled = False
        self.car_id_counter = 0
        self.stats_arrived = 0
        self.stats_served = 0
        self.stats_refused = 0
        self.stats_total_wait = 0.0
        self.stats_max_wait = 0.0
        self.stats_total_service = 0.0
        self.stats_max_queue = 0
        self.stats_expansions = 0
        self.stats_deliveries = 0
        self.stats_fuel_at_delivery = []
        self.stats_min_fuel = self.cfg.initialFuel

    # Интенсивность прибытия по часам
    def get_lambda(self, t_minutes):
        hour = (int(t_minutes) // 60) % 24
        if 0 <= hour < 6:
            return 0.03
        elif 6 <= hour < 10:
            return 0.25
        elif 10 <= hour < 16:
            return 0.12
        elif 16 <= hour < 20:
            return 0.30
        else:
            return 0.08

    # Алгоритм генерации следующего автомобиля
    def schedule_next_arrival(self):
        lam = self.get_lambda(self.time)
        u = 1.0 - random.random()
        dt = -math.log(u) / lam
        next_time = self.time + dt
        self.car_id_counter += 1
        tank = random.choice([40, 50, 60, 70, 80])
        lvl = random.uniform(0.1, 0.9) * tank
        max_desired = tank - lvl
        desired = random.uniform(5, max_desired) if max_desired >= 5 else max_desired
        desired = min(desired, max_desired)
        car = Car(self.car_id_counter, tank, lvl, desired, next_time)
        heapq.heappush(self.events, Event(next_time, 'CAR_ARRIVAL', car=car))

    # Основной цикл
    def run(self):
        random.seed(self.cfg.randomSeed)
        self.schedule_next_arrival()
        heapq.heappush(self.events, Event(self.cfg.deliveryInterval, 'DELIVERY_ARRIVAL'))
        max_simulation_time = self.cfg.simulationDays * 24 * 60.0
        while self.events:
            event = heapq.heappop(self.events)
            if event.time > max_simulation_time:
                self.time = max_simulation_time
                break
            self.time = event.time
            if event.type_name == 'CAR_ARRIVAL':
                self.handle_arrival(event)
            elif event.type_name == 'SERVICE_END':
                self.handle_service_end(event)
            elif event.type_name == 'DELIVERY_ARRIVAL':
                self.handle_delivery_arrival(event)
            elif event.type_name == 'DELIVERY_FINISH':
                self.handle_delivery_finish(event)
            elif event.type_name == 'PUMP_OPEN':
                self.handle_pump_open(event)
        self.print_statistics()

    def handle_arrival(self, event):
        car = event.car
        self.stats_arrived += 1
        free_pump = next((p for p in self.pumps if p.currentCar is None), None)
        if free_pump and len(self.queue) == 0:
            available_fuel = self.fuelReserve - self.allocatedFuel
            if available_fuel < car.desiredFuel:
                self.stats_refused += 1
            else:
                self.assign_pump(car, free_pump)
        else:
            self.queue.append(car)
            if len(self.queue) > self.stats_max_queue:
                self.stats_max_queue = len(self.queue)
        self.schedule_next_arrival()

    def assign_pump(self, car, pump):
        car.startServiceTime = self.time
        wait_time = car.startServiceTime - car.arrivalTime
        self.stats_total_wait += wait_time
        if wait_time > self.stats_max_wait:
            self.stats_max_wait = wait_time
        if wait_time > self.cfg.queueThreshold and not self.expansionScheduled and len(self.pumps) < self.cfg.maxPumps:
            self.expansionScheduled = True
            self.stats_expansions += 1
            heapq.heappush(self.events, Event(self.time + self.cfg.expansionDelay, 'PUMP_OPEN'))
        pump.currentCar = car
        pump.busy = True
        self.allocatedFuel += car.desiredFuel
        service_duration = car.desiredFuel / pump.flowRate
        pump.totalWorkTime += service_duration
        car.endServiceTime = self.time + service_duration
        heapq.heappush(self.events, Event(car.endServiceTime, 'SERVICE_END', car=car, pump=pump))

    def handle_service_end(self, event):
        car = event.car
        pump = event.pump
        self.stats_served += 1
        self.stats_total_service += (car.endServiceTime - car.startServiceTime)
        self.fuelReserve -= car.desiredFuel
        self.allocatedFuel -= car.desiredFuel
        if self.fuelReserve < self.stats_min_fuel:
            self.stats_min_fuel = self.fuelReserve
        pump.currentCar = None
        pump.busy = False
        self.check_queue_for_pump(pump)

    def check_queue_for_pump(self, pump):
        while self.queue and pump.currentCar is None:
            car = self.queue.popleft()
            available_fuel = self.fuelReserve - self.allocatedFuel
            if available_fuel < car.desiredFuel:
                self.stats_refused += 1
            else:
                self.assign_pump(car, pump)

    def handle_delivery_arrival(self, event):
        self.stats_fuel_at_delivery.append(self.fuelReserve)
        heapq.heappush(self.events, Event(self.time + self.cfg.deliveryDuration, 'DELIVERY_FINISH'))
        heapq.heappush(self.events, Event(self.time + self.cfg.deliveryInterval, 'DELIVERY_ARRIVAL'))

    def handle_delivery_finish(self, event):
        self.stats_deliveries += 1
        self.fuelReserve = min(self.fuelReserve + self.cfg.deliveryVolume, self.cfg.maxFuelCapacity)

    def handle_pump_open(self, event):
        new_pump_id = len(self.pumps) + 1
        new_pump = FuelPump(new_pump_id, self.cfg.defaultFlowRate, self.time)  # Сохраняем момент открытия
        self.pumps.append(new_pump)
        self.expansionScheduled = False
        self.check_queue_for_pump(new_pump)

    # Выходной статистический отчёт
    def print_statistics(self):
        print(f"=== Результаты симуляции АЗС ({self.cfg.simulationDays} дней) ===")
        print(f"Прибыло автомобилей:    {self.stats_arrived}")
        print(f"Обслужено:              {self.stats_served}")
        print(f"Отказов (нет топлива):  {self.stats_refused}")
        avg_wait = self.stats_total_wait / self.stats_served if self.stats_served > 0 else 0
        print(f"Ср. ожидание в очереди: {avg_wait:.1f} мин")
        print(f"Макс. ожидание:         {self.stats_max_wait:.1f} мин")
        avg_service = self.stats_total_service / self.stats_served if self.stats_served > 0 else 0
        print(f"Ср. время обслуживания: {avg_service:.1f} мин")
        print(f"Макс. длина очереди:    {self.stats_max_queue}")
        print(f"Колонок в начале:       {self.cfg.initialPumps}")
        extra_pumps = len(self.pumps) - self.cfg.initialPumps
        pump_str = f"{len(self.pumps)}" + (f" (+{extra_pumps} открыто)" if extra_pumps > 0 else "")
        print(f"Колонок в конце:        {pump_str}")
        print(f"Доставок топлива:       {self.stats_deliveries}")
        avg_fuel = sum(self.stats_fuel_at_delivery) / len(self.stats_fuel_at_delivery) if self.stats_fuel_at_delivery else 0
        print(f"Средний остаток топлива:{avg_fuel:.0f} л")
        print(f"Мин. остаток топлива:   {self.stats_min_fuel:.0f} л")
        load_strings = []
        max_sim_time = self.cfg.simulationDays * 24 * 60.0  # 10080 минут

        for p in self.pumps:
            time_open = max_sim_time - p.openedAtDay
            actual_work = p.totalWorkTime
            if p.currentCar and p.currentCar.endServiceTime > max_sim_time:
                overtime = p.currentCar.endServiceTime - max_sim_time
                actual_work -= overtime
            actual_work = min(actual_work, time_open)
            load_percent = (actual_work / time_open * 100) if time_open > 0 else 0
            load_strings.append(f"#{p.id}: {load_percent:.0f}%")
        print(f"Загрузка колонок:       {'  '.join(load_strings)}")

if __name__ == "__main__":
    config = Config()
    simulation = GasStationSimulation(config)
    simulation.run()