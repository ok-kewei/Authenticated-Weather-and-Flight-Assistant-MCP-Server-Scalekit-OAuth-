import httpx
from dotenv import load_dotenv
from fastmcp import FastMCP
from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from src.config import config
from src.lib.auth import oauth_protected_resource_handler
from src.lib.logger import logger
from src.lib.middleware import auth_middleware

import os
import json
load_dotenv()
from datetime import date


mcp = FastMCP("Ignav Weather Flight Assistant")

# Produce the ASGI app (MCP at root "/")
# mcp_app = mcp.http_app(path="/")
mcp_app = mcp.http_app(path="/mcp/")

IGNAV_API_KEY = os.getenv("IGNAV_API_KEY")
BASE_URL = "https://ignav.com/api"

# app = FastAPI()
app = FastAPI(lifespan=mcp_app.lifespan, redirect_slashes=False)

# Your existing HTTP auth middleware (keeps 401 + WWW-Authenticate behavior)
app.middleware("http")(auth_middleware)

# CORS on the outer app (covers MCP too) - must be after auth middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["WWW-Authenticate"],
    max_age=86400,
)

# Public routes (declare BEFORE mounting MCP)
#MCP well-known endpoint
@app.get("/.well-known/oauth-protected-resource")
@app.get("/.well-known/oauth-protected-resource/mcp")
async def oauth_protected_resource_metadata():
    """
    Oauth 2.0 Protected Resource Metadata endpoint for MCP client discovery.
    Required by the MCP specification for authorization server discovery.
    """
    # response = json.loads(config.PROTECTED_RESOURCE_METADATA)
    # return json.loads(config.METADATA_JSON_RESPONSE)
    # return response
    return {
        "resource": config.EXPECTED_AUDIENCE,
        # "authorization_servers": [config.SK_ENV_URL],
        "authorization_servers": [f"{config.SK_ENV_URL}/resources/{config.MCP_SERVER_ID}"],
        "scopes_supported": ["search:read"],
        "bearer_methods_supported": ["header"],
    }

# @app.get("/.well-known/oauth-authorization-server")
# async def oauth_authorization_server_metadata():
#     """
#     OAuth 2.0 Authorization Server Metadata endpoint so clients with manual
#     OAuth Client IDs discover Scalekit's real authorize/token URLs.
#     """
#     return {
#         "issuer": config.SK_ENV_URL,
#         "authorization_endpoint": f"{config.SK_ENV_URL}/oauth/authorize",
#         "token_endpoint": f"{config.SK_ENV_URL}/oauth/token",
#         "response_types_supported": ["code"],
#         "grant_types_supported": ["authorization_code", "refresh_token"],
#         "code_challenge_methods_supported": ["S256"],
#         "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic"],
#     }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "server": config.SERVER_NAME,
        "version": config.SERVER_VERSION
    }


async def get_arrival_weather(city: str, arrival_date: str):
    """Get the weather forecast for a destination on the flight arrival date."""

    target_date = date.fromisoformat(arrival_date)
    days_ahead = (target_date - date.today()).days

    # Open-Meteo provides up to 16 forecast days, including today.
    if days_ahead < 0 or days_ahead > 15:
        return {
            "available": False,
            "message": "Weather forecast is outside the 16-day forecast window."
        }

    async with httpx.AsyncClient(timeout=20) as client:

        # Find the destination's coordinates.
        geo_response = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": city,
                "count": 1,
                "language": "en",
                "format": "json"
            }
        )
        geo_response.raise_for_status()
        geo_data = geo_response.json()

        locations = geo_data.get("results", [])

        if not locations:
            return {
                "available": False,
                "message": f"Could not find weather location for {city}."
            }

        location = locations[0]

        # Request weather for the exact arrival date.
        weather_response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": location["latitude"],
                "longitude": location["longitude"],
                "daily": (
                    "weather_code,"
                    "temperature_2m_max,"
                    "temperature_2m_min,"
                    "precipitation_probability_max"
                ),
                "timezone": "auto",
                "start_date": arrival_date,
                "end_date": arrival_date
            }
        )
        weather_response.raise_for_status()
        weather = weather_response.json()

    daily = weather.get("daily", {})

    if not daily.get("time"):
        return {
            "available": False,
            "message": "No forecast available for this date."
        }

    weather_codes = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Slight snow",
        73: "Moderate snow",
        75: "Heavy snow",
        80: "Rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        95: "Thunderstorm"
    }

    code = daily["weather_code"][0]

    return {
        "available": True,
        "location": location["name"],
        "date": arrival_date,
        "condition": weather_codes.get(code, "Variable conditions"),
        "temperature_min_c": daily["temperature_2m_min"][0],
        "temperature_max_c": daily["temperature_2m_max"][0],
        "rain_probability_percent": daily["precipitation_probability_max"][0]
    }


async def ignav_request(method: str, endpoint: str, **kwargs):
    """Send an authenticated request to Ignav."""

    if not IGNAV_API_KEY:
        raise ValueError("IGNAV_API_KEY is missing from .env")

    headers = {
        "X-Api-Key": IGNAV_API_KEY,
        "Content-Type": "application/json"
    }

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.request(
            method,
            f"{BASE_URL}{endpoint}",
            headers=headers,
            **kwargs
        )

        # response.raise_for_status()
        if response.status_code >= 400:
            print("IGNAV API ERROR:", response.status_code)
            print("IGNAV RESPONSE:", response.text)

        response.raise_for_status()
        return response.json()


@mcp.tool()
async def search_airports(query: str, limit: int = 5) -> dict:
    """Find airports by city, airport name, or IATA code."""

    data = await ignav_request(
        "GET",
        "/airports",
        params={"q": query, "limit": limit}
    )
    return {"airports": data}


@mcp.tool()
async def search_flights(
    origin: str,
    destination: str,
    departure_date: str,
    adults: int = 1,
    cabin_class: str = "economy",
    max_stops: int | None = None,
    market: str = "SG"
) -> dict:
    """Search one-way flights between two airports."""

    payload = {
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "adults": adults,
        "cabin_class": cabin_class,
        "market": market
    }

    if max_stops is not None:
        payload["max_stops"] = max_stops

    result = await ignav_request(
        "POST",
        "/fares/one-way",
        json=payload
    )

    for itinerary in result.get("itineraries", []):
        segments = itinerary.get("outbound", {}).get("segments", [])

        if not segments:
            continue

        final_segment = segments[-1]

        arrival_time = final_segment.get("arrival_time_local")
        arrival_timezone = final_segment.get("arrival_timezone")

        if not arrival_time or not arrival_timezone:
            continue

        city = arrival_timezone.split("/")[-1].replace("_", " ")

        try:
            itinerary["destination_weather"] = await get_arrival_weather(
                city,
                arrival_time[:10]
            )
        except Exception as error:
            itinerary["destination_weather"] = {
                "available": False,
                "message": f"Weather lookup failed: {error}"
            }

    return result


@mcp.tool()
async def search_return_flights(
    origin: str,
    destination: str,
    departure_date: str,
    return_date: str,
    adults: int = 1,
    cabin_class: str = "economy",
    max_stops: int | None = None,
    market: str = "SG"
) -> dict:
    """Search round-trip flights between two airports."""

    payload = {
        "origin": origin,
        "destination": destination,
        "departure_date": departure_date,
        "return_date": return_date,
        "adults": adults,
        "cabin_class": cabin_class,
        "market": market
    }

    if max_stops is not None:
        payload["max_stops"] = max_stops

    return await ignav_request(
        "POST",
        "/fares/round-trip",
        json=payload
    )


@mcp.tool()
async def get_booking_links(ignav_id: str) -> dict:
    """Get booking links for a selected flight itinerary."""

    return await ignav_request(
        "POST",
        "/fares/booking-links",
        json={"ignav_id": ignav_id}
    )


@mcp.tool()
async def get_destination_weather(city: str, days: int = 3) -> dict:
    """
    Get the daily temperature forecast for a destination city.
    Returns minimum and maximum temperatures in Celsius.
    """

    if not city.strip():
        raise ValueError("Please provide a city name.")

    if not 1 <= days <= 16:
        raise ValueError("days must be between 1 and 16.")

    async with httpx.AsyncClient(timeout=30) as client:

        # 1. Find the city's coordinates
        geo_response = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={
                "name": city,
                "count": 1,
                "language": "en",
                "format": "json"
            }
        )
        geo_response.raise_for_status()
        geo_data = geo_response.json()

        results = geo_data.get("results", [])

        if not results:
            raise ValueError(f"Could not find the city: {city}")

        place = results[0]

        # 2. Get the weather forecast
        weather_response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "daily": "temperature_2m_max,temperature_2m_min",
                "timezone": "auto",
                "forecast_days": days
            }
        )
        weather_response.raise_for_status()
        weather_data = weather_response.json()

        daily = weather_data["daily"]

        # 3. Return a structured result
        forecast = []

        for i, date in enumerate(daily["time"]):
            forecast.append({
                "date": date,
                "min_temperature_c": daily["temperature_2m_min"][i],
                "max_temperature_c": daily["temperature_2m_max"][i]
            })

        return {
            "city": place["name"],
            "country": place.get("country"),
            "timezone": weather_data.get("timezone"),
            "forecast": forecast
        }

# ------------------------------------------------------------------------------
# Mount MCP at "/" LAST so the above routes still win on exact match
# ------------------------------------------------------------------------------
app.mount("/", mcp_app)


if __name__ == "__main__":
    # mcp.run()
#     mcp.run(
#     transport="http",
#     host="0.0.0.0",
#     port=8000
# )
    import uvicorn
    logger.info(f"Server running on http://0.0.0.0:{config.PORT} (MCP at /)")
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=config.PORT,
        log_level=config.LOG_LEVEL.lower(),
    )
