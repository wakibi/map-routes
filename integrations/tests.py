from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import TestCase

from integrations.constants import METERS_PER_MILE, MAX_RANGE_IN_MILES
from integrations.mapbox import MapboxService


class MapboxServiceTests(TestCase):

    def setUp(self):
        self.service = MapboxService('test-token')

    def test_get_directions_builds_feature_list_and_forwards_kwargs(self):
        fake_directions = Mock()
        fake_directions.directions.return_value = 'fake-response'

        with patch('integrations.mapbox.Directions', return_value=fake_directions) as mock_directions:
            origin = {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [0.0, 0.0]}}
            destination = {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [1.0, 1.0]}}
            stop = {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [0.5, 0.5]}}

            response = self.service.get_directions(
                origin,
                destination,
                stops=[stop],
                profile='mapbox/driving',
                foo='bar',
            )

            self.assertEqual(response, 'fake-response')
            mock_directions.assert_called_once_with(access_token='test-token')
            fake_directions.directions.assert_called_once_with(
                [origin, stop, destination],
                'mapbox/driving',
                foo='bar',
            )

    def test_get_routes_parses_json_routes(self):
        response = Mock()
        response.json.return_value = {'routes': [{'distance': 1000}]}

        self.assertEqual(self.service.get_routes(response), [{'distance': 1000}])

    def test_get_legs_returns_legs(self):
        route = {'legs': ['leg1', 'leg2']}
        self.assertEqual(self.service.get_legs(route), ['leg1', 'leg2'])

    def test_get_steps_transforms_leg_steps(self):
        leg = {'steps': [{'distance': 100, 'geometry': 'geo', 'maneuver': {'location': [5.0, 6.0]}}]}
        self.assertEqual(
            self.service.get_steps(leg),
            [{'distance': 100, 'geometry': 'geo', 'location': [5.0, 6.0]}],
        )

    def test_get_all_steps_combines_steps_from_multiple_legs(self):
        route = {
            'legs': [
                {'steps': [{'distance': 100, 'geometry': 'geo1', 'maneuver': {'location': [1.0, 2.0]}}]},
                {'steps': [{'distance': 200, 'geometry': 'geo2', 'maneuver': {'location': [3.0, 4.0]}}]},
            ]
        }
        self.assertEqual(
            self.service.get_all_steps(route),
            [
                {'distance': 100, 'geometry': 'geo1', 'location': [1.0, 2.0]},
                {'distance': 200, 'geometry': 'geo2', 'location': [3.0, 4.0]},
            ],
        )

    def test_get_steps_with_distances_adds_cumulative_distance(self):
        route = {
            'legs': [
                {
                    'steps': [
                        {'distance': METERS_PER_MILE, 'geometry': 'geo1', 'maneuver': {'location': [1.0, 2.0]}},
                        {'distance': METERS_PER_MILE * 2, 'geometry': 'geo2', 'maneuver': {'location': [3.0, 4.0]}},
                    ]
                }
            ]
        }

        steps = self.service.get_steps_with_distances(route)

        self.assertEqual(len(steps), 2)
        self.assertEqual(steps[0]['distance_from_start_miles'], 1.0)
        self.assertEqual(steps[1]['distance_from_start_miles'], 3.0)

    def test_reverse_batch_posts_coordinates_and_parses_city_state(self):
        fake_response = Mock()
        fake_response.raise_for_status = Mock()
        fake_response.json.return_value = {
            'batch': [
                {
                    'features': [
                        {
                            'properties': {
                                'context': {
                                    'place': {'name': 'CityA'},
                                    'region': {'region_code': 'AA'},
                                }
                            }
                        }
                    ]
                },
                {
                    'features': [
                        {
                            'properties': {
                                'context': {
                                    'place': {'name': 'CityB'},
                                    'region': {'region_code': 'BB'},
                                }
                            }
                        }
                    ]
                },
            ]
        }

        with patch('integrations.mapbox.requests.post', return_value=fake_response) as post:
            result = self.service.reverse_batch([(1.0, 2.0), (3.0, 4.0)])

        self.assertEqual(result, [{'city': 'CityA', 'state': 'AA'}, {'city': 'CityB', 'state': 'BB'}])
        post.assert_called_once()
        _, kwargs = post.call_args
        self.assertEqual(kwargs['params'], {'access_token': 'test-token'})
        self.assertEqual(kwargs['json'], [
            {'longitude': 1.0, 'latitude': 2.0, 'types': ['address']},
            {'longitude': 3.0, 'latitude': 4.0, 'types': ['address']},
        ])

    def test_split_geocoded_data_by_route_splits_data_per_route(self):
        routes = [
            {'legs': [{'steps': [{'distance': 10, 'geometry': 'g', 'maneuver': {'location': [0, 0]}}]}]},
            {'legs': [{'steps': [{'distance': 10, 'geometry': 'g', 'maneuver': {'location': [1, 1]}}, {'distance': 10, 'geometry': 'h', 'maneuver': {'location': [2, 2]}}]}]},
        ]
        geocoded_data = [
            {'city': 'A', 'state': 'S'},
            {'city': 'B', 'state': 'T'},
            {'city': 'C', 'state': 'U'},
        ]

        result = self.service.split_geocoded_data_by_route(geocoded_data, routes)

        self.assertEqual(result, [[{'city': 'A', 'state': 'S'}], [{'city': 'B', 'state': 'T'}, {'city': 'C', 'state': 'U'}]])

    def test_get_cheapest_fuel_price_per_city_returns_lowest_city_price(self):
        prices = [
            SimpleNamespace(truckstop_id='1', city='Testville', state='st', retail_price=4.50, address='A', truckstop_name='Alpha'),
            SimpleNamespace(truckstop_id='2', city='Testville', state='ST', retail_price=4.25, address='B', truckstop_name='Beta'),
            SimpleNamespace(truckstop_id='3', city='Other', state='ST', retail_price=5.00, address='C', truckstop_name='Gamma'),
        ]

        result = self.service.get_cheapest_fuel_price_per_city(prices)

        self.assertEqual(result[('ST', 'testville')]['price'], 4.25)
        self.assertEqual(result[('ST', 'testville')]['truckstop_id'], '2')
        self.assertEqual(result[('ST', 'other')]['price'], 5.00)

    def test_generate_stops_with_distances_returns_first_city_stop_only(self):
        cheapest = {
            ('ST', 'testville'): {
                'truckstop_id': '2',
                'name': 'Beta',
                'address': 'B',
                'city': 'Testville',
                'state': 'ST',
                'price': 3.75,
            }
        }
        steps = [
            {'distance': METERS_PER_MILE, 'location': [0.0, 0.0]},
            {'distance': METERS_PER_MILE, 'location': [1.0, 1.0]},
        ]
        geocoded_steps = [
            {'city': 'Testville', 'state': 'ST'},
            {'city': 'Testville', 'state': 'ST'},
        ]

        result = self.service.generate_stops_with_distances(cheapest, steps, geocoded_steps)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['name'], 'Beta')
        self.assertEqual(result[0]['distance_from_start_miles'], 1.0)

    def test_get_steps_with_distance_from_start_returns_miles(self):
        route = {
            'legs': [
                {'steps': [{'distance': METERS_PER_MILE, 'geometry': 'g', 'maneuver': {'location': [0, 0]}}]},
                {'steps': [{'distance': METERS_PER_MILE * 2, 'geometry': 'g', 'maneuver': {'location': [1, 1]}}]},
            ]
        }

        result = self.service.get_steps_with_distance_from_start(route)

        self.assertEqual(result[0]['distance_from_start_miles'], 1.0)
        self.assertEqual(result[1]['distance_from_start_miles'], 3.0)

    @patch.object(MapboxService, 'reverse_batch')
    @patch.object(MapboxService, 'get_cheapest_fuel_price_per_city')
    def test_build_city_route_stops_uses_cheapest_stop_for_city(self, patched_cheapest, patched_reverse):
        route = {
            'legs': [
                {'steps': [
                    {'distance': METERS_PER_MILE, 'geometry': 'g', 'maneuver': {'location': [1.0, 1.0]}},
                    {'distance': METERS_PER_MILE, 'geometry': 'h', 'maneuver': {'location': [2.0, 2.0]}},
                ]}
            ]
        }
        patched_reverse.return_value = [
            {'city': 'City', 'state': 'ST'},
            {'city': 'City', 'state': 'ST'},
        ]
        patched_cheapest.return_value = {
            ('ST', 'city'): {
                'truckstop_id': 'T1',
                'name': 'Stop',
                'address': 'Addr',
                'city': 'City',
                'state': 'ST',
                'price': 3.50,
            }
        }

        result = self.service.build_city_route_stops(route, [])

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['truckstop_id'], 'T1')
        self.assertEqual(result[0]['distance_from_start_miles'], 1.0)

    def test_choose_refuel_stops_returns_empty_route_under_range(self):
        result = self.service.choose_refuel_stops(200, [], max_range_miles=500)
        self.assertEqual(result, [])

    def test_choose_refuel_stops_selects_cheapest_reachable_stops(self):
        candidate_stops = [
            {'price': 3.50, 'distance_from_start_miles': 200.0},
            {'price': 3.40, 'distance_from_start_miles': 250.0},
            {'price': 3.45, 'distance_from_start_miles': 500.0},
        ]

        result = self.service.choose_refuel_stops(900, candidate_stops, max_range_miles=500)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['price'], 3.40)
        self.assertEqual(result[1]['price'], 3.45)

    def test_min_cost_refuel_returns_zero_for_short_route_without_stations(self):
        cost, stops = self.service.min_cost_refuel(500, [], route_distance_miles=300)
        self.assertEqual(cost, 0.0)
        self.assertEqual(stops, [])

    def test_min_cost_refuel_returns_expected_cost_and_stops(self):
        stations = [
            {'truckstop_id': 'A', 'name': 'A', 'address': 'A', 'city': 'City', 'state': 'ST', 'price': 3.50, 'distance_from_start_miles': 100.0, 'location': [0, 0]},
            {'truckstop_id': 'B', 'name': 'B', 'address': 'B', 'city': 'City', 'state': 'ST', 'price': 3.40, 'distance_from_start_miles': 250.0, 'location': [0, 0]},
            {'truckstop_id': 'C', 'name': 'C', 'address': 'C', 'city': 'City', 'state': 'ST', 'price': 3.60, 'distance_from_start_miles': 450.0, 'location': [0, 0]},
        ]

        cost, stops = self.service.min_cost_refuel(500, stations, route_distance_miles=650.0)

        self.assertEqual(cost, 51.0)
        self.assertEqual(len(stops), 1)
        self.assertEqual(stops[0]['truckstop_id'], 'B')

    def test_calculate_min_fuel_price_per_route_returns_zero_for_short_route(self):
        route = {'distance': 100 * METERS_PER_MILE}
        result = self.service.calculate_min_fuel_price_per_route([route], [], MAX_RANGE_IN_MILES)
        self.assertEqual(result, [{'route_cost': 0.0, 'best_stops': []}])

    @patch.object(MapboxService, 'build_city_route_stops')
    def test_calculate_min_fuel_price_per_route_returns_none_when_no_stops(self, patched_build_route_stops):
        route = {'distance': 650 * METERS_PER_MILE}
        patched_build_route_stops.return_value = []

        result = self.service.calculate_min_fuel_price_per_route([route], [], MAX_RANGE_IN_MILES)

        self.assertEqual(result, [{'route_cost': None, 'best_stops': []}])

    @patch('integrations.mapbox.Directions')
    @patch.object(MapboxService, 'get_routes')
    @patch.object(MapboxService, 'calculate_min_fuel_price_per_route')
    def test_get_optimal_route_uses_lowest_cost_route(self, patched_calc, patched_get_routes, mock_directions):
        origin = {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [0.0, 0.0]}}
        destination = {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [1.0, 1.0]}}
        response = Mock()
        mock_directions.return_value.directions.return_value = response
        patched_get_routes.return_value = [
            {'distance': 600 * METERS_PER_MILE},
            {'distance': 650 * METERS_PER_MILE},
        ]
        patched_calc.return_value = [
            {'route_cost': 120.0, 'best_stops': []},
            {'route_cost': 95.0, 'best_stops': []},
        ]

        result = self.service.get_optimal_route(origin, destination, truck_stop_prices=['dummy'])

        self.assertEqual(result, patched_get_routes.return_value[1])
