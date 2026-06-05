from rest_framework import serializers


class GeometrySerializer(serializers.Serializer):
    geometry = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField())
    )


class TimeDeltaSerializer(serializers.Serializer):
    days = serializers.IntegerField()
    hours = serializers.IntegerField()
    minutes = serializers.IntegerField()


class LogSerializer(serializers.Serializer):
    type = serializers.CharField(max_length=100)
    start = TimeDeltaSerializer()
    end = TimeDeltaSerializer()


class RouteSerializer(serializers.Serializer):
    route = GeometrySerializer()
    logs = serializers.ListField(child=LogSerializer())


class RefuelStopSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    address = serializers.CharField(max_length=255, allow_blank=True)
    city = serializers.CharField(max_length=100)
    state = serializers.CharField(max_length=2)
    price = serializers.FloatField()
    distance_from_start_miles = serializers.FloatField()
    location = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)


class RouteInfoSerializer(serializers.Serializer):
    geometry = serializers.DictField()
    distance_miles = serializers.FloatField()
    duration_minutes = serializers.FloatField()
    fuel_cost = serializers.FloatField()


class RouteRefuelSerializer(serializers.Serializer):
    route = RouteInfoSerializer()
    optimal_refuel_stops = serializers.ListField(child=RefuelStopSerializer())
