### Quick installation
The app is fully dockerized. Clone the repo, change your current working directory to the root of the application and run the following commands;
```
docker compose build
docker compose up
```

Also, we are utilizing mapbox for the maps components. Add a .env file in the root of application with the following entry;

```
MAPBOX_ACCESS_TOKEN="pk.map_boxapi_key"
```

Make sure you have docker and docker compose installed. Below is a sample request you can send to the application;

```
http://localhost:8080/api/route/refuel?start=-97.412411,35.6254064&end=-87.4182394,39.4290812
```

