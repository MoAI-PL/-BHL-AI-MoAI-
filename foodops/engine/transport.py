"""Dobór kursu i rozliczenie czasu, udźwigu oraz paliwa."""
from datetime import timedelta
from decimal import Decimal
from math import floor

from foodops.domain.models import ReasonCode, Trip


class TransportProblem(Exception):
    def __init__(self, code, message, missing=None):
        self.code = code
        self.message = message
        self.missing = missing


def amount(value):
    return Decimal(str(value))


class Fleet:
    def __init__(self, vehicles, start, end, unload_min):
        self.vehicles = sorted(vehicles, key=lambda v: (v.refrigerated, v.vehicle_id))
        self.start = start
        self.end = end
        self.unload = timedelta(minutes=unload_min)
        self.free_from = {v.vehicle_id: max(start, v.available_from) for v in vehicles}
        self.spent = {v.vehicle_id: Decimal(0) for v in vehicles}
        self.trips = []

    def choose(self, request, route, product, lot, whole):
        """Zwróć kurs i wolną liczbę jednostek. Rezerwacja dopiero po przydziale."""
        problem = TransportProblem(ReasonCode.BRAK_CZASU_W_HORYZONCIE, "Brak dostępnego pojazdu.")
        missing = None
        for vehicle in self.vehicles:
            vid = vehicle.vehicle_id
            if product.transport_requirement != "ambient" and not vehicle.refrigerated:
                problem = TransportProblem(ReasonCode.BRAK_POJAZDU_CHLODZONEGO, "Produkt wymaga transportu chłodzonego.")
                continue
            fields = [key for key in ("capacity_kg", "fuel_l", "fuel_reserve_l", "consumption_l_per_100km")
                      if getattr(vehicle, key) is None]
            if fields:
                missing = TransportProblem(ReasonCode.BRAK_PARAMETRU_POJAZDU, f"Brak danych pojazdu {vid}.", ", ".join(fields))
                continue
            drive = timedelta(minutes=route.drive_min)
            fuel = 2 * amount(route.distance_km) * amount(vehicle.consumption_l_per_100km) / 100
            existing = [t for t in self.trips if t.vehicle_id == vid and t.recipient_id == request.recipient_id]
            for trip in [*existing, None]:
                depart = trip.depart if trip else self.free_from[vid]
                delivery = depart + drive + self.unload
                back = delivery + drive
                if delivery > request.due or back > min(self.end, vehicle.available_to):
                    problem = TransportProblem(ReasonCode.BRAK_CZASU_W_HORYZONCIE, "Termin dostawy lub powrotu nie jest osiągalny.")
                    continue
                if delivery.date() > lot.best_before:
                    problem = TransportProblem(ReasonCode.PRZETERMINOWANA, "Termin partii minie przed dostawą.")
                    continue
                space = amount(vehicle.capacity_kg) - amount(trip.load_kg if trip else 0)
                units = space / amount(product.unit_mass_kg)
                if whole:
                    units = Decimal(floor(units))
                if units <= 0:
                    problem = TransportProblem(ReasonCode.PRZEKROCZONA_LADOWNOSC, "Brak miejsca na ładunek.")
                    continue
                if trip is None:
                    if amount(vehicle.fuel_l) - self.spent[vid] - fuel < amount(vehicle.fuel_reserve_l):
                        problem = TransportProblem(ReasonCode.BRAK_PALIWA, "Brak paliwa na powrót z wymaganą rezerwą.")
                        continue
                    trip = Trip(trip_id=f"K-{len(self.trips)+1:03}", vehicle_id=vid, recipient_id=request.recipient_id,
                                depart=depart, return_=back, load_kg=0, fuel_needed_l=float(fuel))
                    self.trips.append(trip)
                    self.free_from[vid] = back
                    self.spent[vid] += fuel
                return trip, units
        raise missing or problem
