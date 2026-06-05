import heapq
import itertools
import requests
from typing import Any, Dict, Iterable, List, Optional, Tuple

from django.conf import settings
from mapbox import Directions

from .constants import MAPBOX_BASE_GEOCODE_URI, MAX_RANGE_IN_MILES, METERS_PER_MILE, MILES_MOVED_PER_GALLON

JsonDict = Dict[str, Any]
RouteType = Dict[str, Any]
StepType = Dict[str, Any]
TruckStopType = Dict[str, Any]

# -121.3588944,38.552009
# -84.5127703,38.9485204,

# -97.412411,35.6254064
# -91.025253,38.3390128
# -87.4182394,39.4290812



class MapboxService:

    def __init__(self, token: str) -> None:
        self.token = token
        
    # &steps=true&overview=full&annotations=distance,duration&waypoints_per_route=true&geometries=geojson
    def get_directions(
        self,
        origin: Any,
        destination: Any,
        stops: Optional[List[Any]] = None,
        profile: str = 'mapbox/driving',
        **kwargs: Any,
    ) -> Any:  # response object from mapbox.Directions
        service = Directions(access_token=self.token)
        features = [origin, *stops, destination] if stops else [origin, destination]
        response = service.directions(features, profile, **kwargs)
        return response
    
    def get_routes(self, response: Any) -> List[RouteType]:
        # route['duration'] in seconds
        # route['distance'] in meters
        json_data = response.json()
        return json_data['routes']

    def get_legs(self, route: RouteType) -> List[RouteType]:
        return route['legs']

    def get_steps(self, leg: RouteType) -> List[StepType]:
        return [
                {
                    "distance": step['distance'], # in meters
                    "geometry": step['geometry'], # in geojson format
                    "location": step['maneuver']['location'], # [lon, lat]
                }
                for step in leg['steps']
            ]
    
    def get_all_steps(self, route: RouteType) -> List[StepType]:
        steps: List[StepType] = []
        for leg in self.get_legs(route):
            steps.extend(self.get_steps(leg))
        return steps
    
    def get_steps_with_distances(self, route: RouteType) -> List[StepType]:
        steps: List[StepType] = []
        miles_from_start = 0.0
        for leg in self.get_legs(route):
            steps_for_leg = self.get_steps(leg)
            for step_for_leg in steps_for_leg:
                miles_from_start += float(step_for_leg['distance']) / METERS_PER_MILE
                step_for_leg['distance_from_start_miles'] = miles_from_start
                steps.append(step_for_leg)
        return steps

    def reverse_batch(self, coordinates: Iterable[Tuple[float, float]]) -> List[JsonDict]:
        payload = [
            {
                "longitude": lon,
                "latitude": lat,
                "types": ["address"]
            }
            for lon, lat in coordinates
        ]

        response = requests.post(
            MAPBOX_BASE_GEOCODE_URI,
            params={"access_token": self.token},
            json=payload,
            timeout=30,
        )

        response.raise_for_status()

        results: List[JsonDict] = []

        for item in response.json()["batch"]:
            if not item["features"]:
                continue
            feature = item["features"][0]
            context = feature["properties"]["context"]

            results.append(
                {
                    "city": context.get("place", {}).get("name"),
                    "state": context.get("region", {}).get(
                        "region_code"
                    ),
                }
            )

        return results
    
    def split_geocoded_data_by_route(
        self,
        geocoded_data: List[JsonDict],
        routes: List[RouteType],
    ) -> List[List[JsonDict]]:
        split_data: List[List[JsonDict]] = []
        index = 0
        for route in routes:
            num_steps = len(self.get_all_steps(route))
            split_data.append(geocoded_data[index:index + num_steps])
            index += num_steps
        return split_data
    
    def get_cheapest_fuel_price_per_city(
        self,
        truck_stop_prices: Iterable[Any],
    ) -> Dict[Tuple[str, str], JsonDict]:
        prices_by_state_city: Dict[Tuple[str, str], JsonDict] = {}
        
        for truck_stop_price in truck_stop_prices:
            # Here you would determine the city and state for the step, possibly using reverse geocoding
            city = truck_stop_price.city.lower()
            state = truck_stop_price.state.upper()

            # Check if there's a truck stop price for this city and state
            if (state, city) not in prices_by_state_city:
                prices_by_state_city[(state, city)] = {
                    'truckstop_id': truck_stop_price.truckstop_id,
                    'price': truck_stop_price.retail_price,
                    'address': truck_stop_price.address,
                    'name': truck_stop_price.truckstop_name,
                    'city': truck_stop_price.city,
                    'state': truck_stop_price.state,
                }
            if prices_by_state_city[(state, city)]['price'] > truck_stop_price.retail_price:
                prices_by_state_city[(state, city)] = {
                    'truckstop_id': truck_stop_price.truckstop_id,
                    'price': truck_stop_price.retail_price,
                    'address': truck_stop_price.address,
                    'name': truck_stop_price.truckstop_name,
                    'city': truck_stop_price.city,
                    'state': truck_stop_price.state,
                }
        return prices_by_state_city
    
    def generate_stops_with_distances(
        self,
        cheapest_prices_per_city: Dict[Tuple[str, str], JsonDict],
        steps_with_distances: List[StepType],
        geocoded_steps: List[JsonDict],
    ) -> List[JsonDict]:
        processed_cities: set[Tuple[str, str]] = set()
        stops_with_distances: List[JsonDict] = []
        miles_from_start = 0.0
        
        for step, geocoded_step in zip(steps_with_distances, geocoded_steps):
            city = (geocoded_step.get('city') or '').strip().lower()
            state = (geocoded_step.get('state') or '').strip().upper()
            if (state, city) in cheapest_prices_per_city and (state, city) not in processed_cities:
                stop = cheapest_prices_per_city[(state, city)]
                miles_from_start += float(step['distance']) / METERS_PER_MILE
                stops_with_distances.append({
                    'name': stop['name'],
                    'address': stop['address'],
                    'city': stop['city'],
                    'state': stop['state'],
                    'price': float(stop['price']),
                    'distance_from_start_miles': miles_from_start,
                })
                processed_cities.add((state, city))
        return stops_with_distances
    
    def get_steps_with_distance_from_start(self, route: RouteType) -> List[JsonDict]:
        steps: List[JsonDict] = []
        miles_from_start = 0.0

        for leg in self.get_legs(route):
            for step in self.get_steps(leg):
                miles_from_start += float(step['distance']) / METERS_PER_MILE
                step_info: JsonDict = {
                    'location': step['location'],
                    'distance': step['distance'],
                    'distance_from_start_miles': miles_from_start,
                }
                steps.append(step_info)

        return steps

    def build_city_route_stops(
        self,
        route: RouteType,
        truck_stop_prices: Iterable[Any],
    ) -> List[JsonDict]:
        steps = self.get_steps_with_distance_from_start(route)
        geocoded_data = self.reverse_batch([tuple(step['location']) for step in steps])
        cheapest_prices_per_city = self.get_cheapest_fuel_price_per_city(truck_stop_prices)

        stops: List[JsonDict] = []
        seen: set[Tuple[str, str]] = set()
        for step, geocoded_step in zip(steps, geocoded_data):
            city = (geocoded_step.get('city') or '').strip().lower()
            state = (geocoded_step.get('state') or '').strip().upper()
            key = (state, city)
            if not city or not state or key in seen:
                continue

            price_info = cheapest_prices_per_city.get(key)
            if not price_info:
                continue

            seen.add(key)
            stops.append(
                {
                    'truckstop_id': price_info['truckstop_id'],
                    'name': price_info['name'],
                    'address': price_info['address'],
                    'city': price_info['city'],
                    'state': price_info['state'],
                    'price': float(price_info['price']),
                    'distance_from_start_miles': step['distance_from_start_miles'],
                    'location': step['location'],
                }
            )

        return stops

    def choose_refuel_stops(
        self,
        route_distance_miles: float,
        candidate_stops: List[JsonDict],
        max_range_miles: float = MAX_RANGE_IN_MILES,
    ) -> List[JsonDict]:
        candidate_stops = sorted(candidate_stops, key=lambda stop: stop['distance_from_start_miles'])
        if route_distance_miles <= max_range_miles:
            return []

        chosen: List[JsonDict] = []
        current_position = 0.0
        while current_position + max_range_miles < route_distance_miles:
            reachable = [
                stop
                for stop in candidate_stops
                if current_position < stop['distance_from_start_miles'] <= current_position + max_range_miles
            ]
            if not reachable:
                break

            next_stop = min(reachable, key=lambda stop: stop['price'])
            if chosen and next_stop['distance_from_start_miles'] <= chosen[-1]['distance_from_start_miles']:
                break

            chosen.append(next_stop)
            current_position = next_stop['distance_from_start_miles']

        return chosen
    
    def min_cost_refuel(
        self,
        max_range_miles: float,
        stations: List[JsonDict],
        route_distance_miles: Optional[float] = None,
    ) -> Tuple[Optional[float], Optional[List[JsonDict]]]:
        if not stations and route_distance_miles is None:
            return None, None

        stations = sorted(stations, key=lambda x: x['distance_from_start_miles'])

        if route_distance_miles is not None:
            stations = [*stations, {
                'truckstop_id': '__destination__',
                'price': float('inf'),
                'distance_from_start_miles': route_distance_miles,
                'state': None,
                'city': None,
            }]

        fuel_capacity = max_range_miles / MILES_MOVED_PER_GALLON
        current_fuel = fuel_capacity
        current_location = 0.0
        stops: set[str] = set()
        min_heap: List[Tuple[float, str, float]] = []
        total_spent_on_fuel = 0.0

        for station in stations:
            distance_to_travel = station['distance_from_start_miles'] - current_location
            fuel_needed_for_step = distance_to_travel / MILES_MOVED_PER_GALLON

            while current_fuel < fuel_needed_for_step:
                if not min_heap:
                    return None, None
                cheapest_price, stop_id, max_fuel_available = heapq.heappop(min_heap)
                fuel_needed = fuel_needed_for_step - current_fuel
                max_we_can_buy = fuel_capacity - current_fuel
                refill_amount = min(max_fuel_available, max_we_can_buy, fuel_needed)
                if refill_amount > 0:
                    stops.add(stop_id)
                    current_fuel += refill_amount
                    total_spent_on_fuel += refill_amount * cheapest_price
                leftover_fuel = max_fuel_available - refill_amount
                if leftover_fuel > 0:
                    heapq.heappush(min_heap, (cheapest_price, stop_id, leftover_fuel))
                if current_fuel == fuel_capacity and current_fuel < fuel_needed_for_step:
                    return None, None

            current_fuel -= fuel_needed_for_step
            current_location = station['distance_from_start_miles']
            if station.get('truckstop_id') != '__destination__':
                heapq.heappush(min_heap, (station['price'], station['truckstop_id'], fuel_capacity))

        unique_stops = {(station['state'], station['city']): station for station in stations if station.get('truckstop_id') in stops}
        return total_spent_on_fuel, list(unique_stops.values())
    
    def calculate_min_fuel_price_per_route(
        self,
        routes: List[RouteType],
        truck_stop_prices: Iterable[Any],
        range_in_miles: float,
    ) -> List[JsonDict]:
        cost_per_route: List[JsonDict] = []

        for route in routes:
            route_distance_miles = float(route.get('distance', 0)) / METERS_PER_MILE
            if route_distance_miles <= range_in_miles:
                cost_per_route.append({'route_cost': 0.0, 'best_stops': []})
                continue

            route_stops = self.build_city_route_stops(route, truck_stop_prices)
            if not route_stops:
                cost_per_route.append({'route_cost': None, 'best_stops': []})
                continue

            total_spent_on_fuel, best_stops = self.min_cost_refuel(
                range_in_miles,
                route_stops,
                route_distance_miles,
            )
            cost_per_route.append({'route_cost': total_spent_on_fuel, 'best_stops': best_stops or []})

        return cost_per_route

    def get_optimal_route(
        self,
        origin: Any,
        destination: Any,
        stops: Optional[List[Any]] = None,
        truck_stop_prices: Optional[Iterable[Any]] = None,
    ) -> Optional[RouteType]:
        directions = self.get_directions(
            origin,
            destination,
            stops=stops,
            profile="mapbox/driving-traffic",
            steps=True,
            overview="full",
            annotations="distance,duration",
            waypoints_per_route=True,
            geometries="geojson",
        )
        potential_routes = self.get_routes(directions)
        if truck_stop_prices is None:
            return potential_routes[0]

        route_costs = self.calculate_min_fuel_price_per_route(
            potential_routes,
            truck_stop_prices,
            MAX_RANGE_IN_MILES,
        )
        valid_routes = [
            (index, route_cost)
            for index, route_cost in enumerate(route_costs)
            if route_cost.get('route_cost') is not None
        ]
        if not valid_routes:
            return None

        best_index, _ = min(valid_routes, key=lambda item: item[1]['route_cost'])
        return potential_routes[best_index]