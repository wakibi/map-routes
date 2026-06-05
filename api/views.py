
from typing import List, Optional

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from integrations.constants import MAX_RANGE_IN_MILES, METERS_PER_MILE
from integrations.mapbox import MapboxService
from trucking.models import TruckStopPrice
from api.serializers import RouteRefuelSerializer


def parse_coordinate_param(param: Optional[str]) -> Optional[List[float]]:
    if not param:
        return None

    parts = [part.strip() for part in param.split(',') if part.strip()]
    if len(parts) != 2:
        return None

    try:
        lon = float(parts[0])
        lat = float(parts[1])
    except ValueError:
        return None

    return {
        'type': 'Feature',
        'geometry': {
            'type': 'Point',
            'coordinates': [lon, lat],
        },
    }


@api_view(['GET'])
def get_route_with_refuel_stops(request: Request) -> Response:
    # Expecting 'start' and 'end' query parameters in the format 'lon,lat'
    start_coordinates = parse_coordinate_param(request.GET.get('start'))
    end_coordinates = parse_coordinate_param(request.GET.get('end'))
    if not start_coordinates or not end_coordinates:
        return Response(
            {
                'detail': "Invalid or missing coordinates. Provide 'start' and 'end' as 'lon,lat'."
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    max_range_miles = MAX_RANGE_IN_MILES

    mapbox_service = MapboxService(settings.MAPBOX_ACCESS_TOKEN)
    directions_response = mapbox_service.get_directions(
        start_coordinates,
        end_coordinates,
        profile='mapbox/driving-traffic',
        steps=True,
        overview='full',
        annotations=['distance', 'duration'],
        waypoints_per_route=True,
        geometries='geojson',
        alternatives=True,
    )

    if directions_response.status_code != 200:
        return Response(
            {'detail': 'Mapbox directions lookup failed.'},
            status=directions_response.status_code,
        )

    routes = mapbox_service.get_routes(directions_response)
    if not routes:
        return Response(
            {'detail': 'No route found for the provided coordinates.'},
            status=status.HTTP_404_NOT_FOUND,
        )

    route_costs = mapbox_service.calculate_min_fuel_price_per_route(
        routes,
        TruckStopPrice.objects.all(),
        max_range_miles,
    )

    best_route_index = None
    best_route_cost = float('inf')
    for index, route_cost in enumerate(route_costs):
        cost = route_cost.get('route_cost')
        if cost is None:
            continue
        if cost < best_route_cost:
            best_route_cost = cost
            best_route_index = index

    if best_route_index is None:
        return Response(
            {'detail': 'No route can be completed with available fuel stops.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    route = routes[best_route_index]
    meta = route_costs[best_route_index]
    route_distance_miles = float(route.get('distance', 0)) / METERS_PER_MILE
    route_duration_minutes = float(route.get('duration', 0)) / 60.0
    optimal_stops = meta.get('best_stops') or []

    payload = {
        'route': {
            'geometry': route.get('geometry', {}),
            'distance_miles': round(route_distance_miles, 2),
            'duration_minutes': round(route_duration_minutes, 2),
            'fuel_cost': round(float(best_route_cost), 2),
        },
        'optimal_refuel_stops': optimal_stops,
    }

    serializer = RouteRefuelSerializer(data=payload)
    serializer.is_valid(raise_exception=True)
    return Response(serializer.data)
