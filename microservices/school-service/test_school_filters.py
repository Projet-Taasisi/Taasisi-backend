import httpx
import asyncio
import json

BASE_URL = "http://localhost:8000/api/school/api/ecoles/"

async def test_filters():
    print("--- Testing School Filters ---")
    
    # We need a token. Since I don't have a fresh one easily, I'll assume the gateway/service is running and accessible.
    # Actually, I can check the logs to see if I can find a token or just try without it if the service is in dev mode.
    # Wait, the GLOBAL_SUPER_ADMIN_ACCESS dependency usually requires a token.
    
    # For now, I'll just check if the endpoint structure is correct by calling it and seeing if it returns 200 or 401/403.
    # If it returns 401/403, at least I know the route exists.
    
    async with httpx.AsyncClient() as client:
        # Test 1: Basic list (should be paginated now)
        try:
            r = await client.get(BASE_URL)
            print(f"Status: {r.status_code}")
            if r.status_code == 200:
                data = r.json()
                print(f"Structure check: {'items' in data and 'total' in data}")
                print(f"Total: {data.get('total')}")
                print(f"Items count: {len(data.get('items', []))}")
            else:
                print(f"Error response: {r.text}")
        except Exception as e:
            print(f"Connection error: {e}")

        # Test 2: Search by code (assuming 'TEST' exists or just checking the query param handling)
        r = await client.get(BASE_URL, params={"search": "TEST"})
        print(f"Search 'TEST' Status: {r.status_code}")

if __name__ == "__main__":
    asyncio.run(test_filters())
