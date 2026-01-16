"""Client pour communiquer avec les autres services"""

import httpx
import json
from typing import Dict, Any, Optional
import logging
from fastapi import HTTPException, status

from app.core.config import settings
from app.exceptions import ServiceUnavailableException

# Logger
logger = logging.getLogger(settings.SERVICE_NAME)


class ServiceClient:
    """Client pour interagir avec les autres microservices"""

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.client = httpx.AsyncClient(timeout=timeout)

    async def close(self):
        """Ferme le client HTTP"""
        await self.client.aclose()

    async def request(
        self,
        method: str,
        endpoint: str,
        token: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Effectue une requu00eate vers un service externe"""
        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        headers = headers or {}

        if token:
            headers["Authorization"] = f"Bearer {token}"

        try:
            response = await self.client.request(
                method=method, url=url, params=params, json=data, headers=headers
            )

            if response.status_code >= 400:
                error_detail = "Erreur du service externe"
                try:
                    error_data = response.json()
                    if "detail" in error_data:
                        error_detail = error_data["detail"]
                except (json.JSONDecodeError, ValueError):
                    error_detail = response.text or error_detail

                logger.error(
                    f"Service error: {url} - {response.status_code} - {error_detail}"
                )

                if response.status_code == 404:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND, detail=error_detail
                    )
                elif response.status_code == 401:
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED, detail=error_detail
                    )
                elif response.status_code == 403:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN, detail=error_detail
                    )
                elif response.status_code == 422:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=error_detail,
                    )
                else:
                    raise ServiceUnavailableException(error_detail)

            return response.json()
        except httpx.TimeoutException:
            logger.error(f"Timeout reaching service: {url}")
            raise ServiceUnavailableException("Service timeout")
        except httpx.RequestError as e:
            logger.error(f"Error reaching service {url}: {str(e)}")
            raise ServiceUnavailableException(f"Service unreachable: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error communicating with service {url}: {str(e)}")
            raise ServiceUnavailableException(f"Service error: {str(e)}")

    async def get(
        self,
        endpoint: str,
        token: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Effectue une requu00eate GET"""
        return await self.request("GET", endpoint, token, params=params)

    async def post(
        self, endpoint: str, data: Dict[str, Any], token: Optional[str] = None
    ) -> Dict[str, Any]:
        """Effectue une requu00eate POST"""
        return await self.request("POST", endpoint, token, data=data)

    async def put(
        self, endpoint: str, data: Dict[str, Any], token: Optional[str] = None
    ) -> Dict[str, Any]:
        """Effectue une requu00eate PUT"""
        return await self.request("PUT", endpoint, token, data=data)

    async def delete(
        self, endpoint: str, token: Optional[str] = None
    ) -> Dict[str, Any]:
        """Effectue une requu00eate DELETE"""
        return await self.request("DELETE", endpoint, token)


# Instances des clients pour chaque service
user_service = ServiceClient(settings.USER_SERVICE_URL)
student_service = ServiceClient(settings.STUDENT_SERVICE_URL)
grading_service = ServiceClient(settings.GRADING_SERVICE_URL)
attendance_service = ServiceClient(settings.ATTENDANCE_SERVICE_URL)
schedule_service = ServiceClient(settings.SCHEDULE_SERVICE_URL)
communication_service = ServiceClient(settings.COMMUNICATION_SERVICE_URL)
accounting_service = ServiceClient(settings.ACCOUNTING_SERVICE_URL)
gateway_service = ServiceClient(settings.GATEWAY_URL)


async def close_service_clients():
    """Ferme tous les clients de service"""
    await user_service.close()
    await student_service.close()
    await grading_service.close()
    await attendance_service.close()
    await schedule_service.close()
    await communication_service.close()
    await accounting_service.close()
    await gateway_service.close()
