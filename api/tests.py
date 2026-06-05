from django.test import TestCase
from django.urls import reverse
from unittest.mock import Mock, patch


class RouteRefuelViewTests(TestCase):

    def test_invalid_coordinates_return_400(self):
        url = reverse('get_route_with_refuel_stops')
        response = self.client.get(url, {'start': 'bad', 'end': '0,0'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('Invalid or missing coordinates', response.json().get('detail', ''))

    @patch('api.views.MapboxService')
    def test_get_route_with_refuel_stops_chooses_cheapest_route(self, MockMapboxService):
        fake_service = Mock()
        MockMapboxService.return_value = fake_service

        fake_response = Mock(status_code=200)
        fake_response.json.return_value = {'routes': []}
        fake_service.get_directions.return_value = fake_response

        routes = [
            {
                'geometry': {'type': 'Point', 'coordinates': [-100.0, 40.0]},
                'distance': 1000.0,
                'duration': 600.0,
            },
            {
                'geometry': {'type': 'Point', 'coordinates': [-90.0, 45.0]},
                'distance': 2000.0,
                'duration': 1200.0,
            },
        ]
        fake_service.get_routes.return_value = routes
        fake_service.calculate_min_fuel_price_per_route.return_value = [
            {
                'route_cost': 120.0,
                'best_stops': [
                    {
                        'name': 'Alpha Truck Stop',
                        'address': '100 Main St',
                        'city': 'Testville',
                        'state': 'TS',
                        'price': 3.75,
                        'distance_from_start_miles': 120.0,
                        'location': [-99.0, 39.0],
                    }
                ],
            },
            {
                'route_cost': 95.0,
                'best_stops': [
                    {
                        'name': 'Beta Truck Stop',
                        'address': '200 Main St',
                        'city': 'Testville',
                        'state': 'TS',
                        'price': 3.55,
                        'distance_from_start_miles': 110.0,
                        'location': [-89.0, 44.0],
                    }
                ],
            },
        ]

        url = reverse('get_route_with_refuel_stops')
        response = self.client.get(
            url,
            {
                'start': '-121.3588944,38.552009',
                'end': '-84.5127703,38.9485204',
            },
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['route']['fuel_cost'], 95.0)
        self.assertEqual(payload['route']['geometry'], routes[1]['geometry'])
        self.assertEqual(payload['optimal_refuel_stops'][0]['name'], 'Beta Truck Stop')
