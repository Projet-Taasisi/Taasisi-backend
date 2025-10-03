"""
Monitoring utilities for API Gateway
"""
import time
import logging
from typing import Callable, Dict, Any
from fastapi import Request, Response
from prometheus_client import Counter, Histogram, Gauge

# Configure logger
logger = logging.getLogger("api-gateway.monitoring")

# Define metrics
REQUEST_COUNT = Counter(
    'gateway_request_total', 
    'Total number of requests processed',
    ['method', 'endpoint', 'service']
)

REQUEST_LATENCY = Histogram(
    'gateway_request_latency_seconds', 
    'Request latency in seconds',
    ['method', 'endpoint', 'service']
)

REQUESTS_IN_PROGRESS = Gauge(
    'gateway_requests_in_progress',
    'Number of requests currently being processed',
    ['method', 'endpoint', 'service']
)

ERROR_COUNT = Counter(
    'gateway_request_errors_total',
    'Total number of request errors',
    ['method', 'endpoint', 'service', 'error_code']
)

class RequestMetrics:
    """Middleware for tracking request metrics"""
    
    def __init__(self, app):
        self.app = app
    
    async def __call__(self, request: Request, call_next: Callable):
        # Extract method and path for metrics
        method = request.method
        endpoint = request.url.path
        
        # Extract service from path if possible
        service = "unknown"
        path_parts = endpoint.split("/")
        if len(path_parts) > 2 and path_parts[1] == "api" and len(path_parts) > 3:
            service = path_parts[2]
        
        # Track requests in progress
        REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint, service=service).inc()
        
        # Record start time
        start_time = time.time()
        
        # Process request
        try:
            response = await call_next(request)
            
            # Record metrics
            REQUEST_COUNT.labels(method=method, endpoint=endpoint, service=service).inc()
            REQUEST_LATENCY.labels(method=method, endpoint=endpoint, service=service).observe(
                time.time() - start_time
            )
            
            # Track errors
            if response.status_code >= 400:
                ERROR_COUNT.labels(
                    method=method, 
                    endpoint=endpoint, 
                    service=service, 
                    error_code=response.status_code
                ).inc()
            
            return response
        except Exception as e:
            # Track unexpected errors
            ERROR_COUNT.labels(
                method=method, 
                endpoint=endpoint, 
                service=service, 
                error_code=500
            ).inc()
            
            # Log the error
            logger.error(f"Unhandled error in request {method} {endpoint}: {e}")
            
            # Re-raise the exception
            raise
        finally:
            # Decrement in-progress counter
            REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint, service=service).dec()

async def log_request(request: Request, response: Response, processing_time: float):
    """
    Log details about a request after it's processed
    
    Args:
        request: The processed request
        response: The generated response
        processing_time: Request processing time in seconds
    """
    # Get client IP
    client_host = request.client.host if request.client else "unknown"
    
    # Get path and method
    path = request.url.path
    method = request.method
    
    # Get status code
    status_code = response.status_code
    
    # Log the request
    log_level = logging.WARNING if status_code >= 400 else logging.INFO
    logger.log(
        log_level,
        f"{client_host} - {method} {path} - {status_code} - {processing_time:.3f}s"
    )

# Cette classe a été remplaçée par une implémentation avec décorateur dans setup_monitoring

def setup_monitoring(app):
    """
    Configure monitoring and metrics for the application
    
    Args:
        app: FastAPI application instance
    """
    # Add middleware for metrics using decorator approach
    @app.middleware("http")
    async def request_metrics_middleware(request: Request, call_next):
        # Extract method and path for metrics
        method = request.method
        endpoint = request.url.path
        
        # Extract service from path if possible
        service = "unknown"
        path_parts = endpoint.split("/")
        if len(path_parts) > 2 and path_parts[1] == "api" and len(path_parts) > 3:
            service = path_parts[2]
        
        # Track requests in progress
        REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint, service=service).inc()
        
        # Record start time
        start_time = time.time()
        
        # Process request
        try:
            response = await call_next(request)
            
            # Record metrics
            REQUEST_COUNT.labels(method=method, endpoint=endpoint, service=service).inc()
            REQUEST_LATENCY.labels(method=method, endpoint=endpoint, service=service).observe(
                time.time() - start_time
            )
            
            # Track errors
            if response.status_code >= 400:
                ERROR_COUNT.labels(
                    method=method, 
                    endpoint=endpoint, 
                    service=service, 
                    error_code=response.status_code
                ).inc()
            
            return response
        except Exception as e:
            # Track unexpected errors
            ERROR_COUNT.labels(
                method=method, 
                endpoint=endpoint, 
                service=service, 
                error_code=500
            ).inc()
            
            # Log the error
            logger.error(f"Unhandled error in request {method} {endpoint}: {e}")
            
            # Re-raise the exception
            raise
        finally:
            # Decrement in-progress counter
            REQUESTS_IN_PROGRESS.labels(method=method, endpoint=endpoint, service=service).dec()
    
    # Add middleware for audit logging using decorator approach
    @app.middleware("http")
    async def audit_log_middleware(request: Request, call_next):
        # Record start time
        start_time = time.time()
        
        # Process request
        response = await call_next(request)
        
        # Calculate processing time
        processing_time = time.time() - start_time
        
        # Log the request
        await log_request(request, response, processing_time)
        
        return response
        
    logger.info("Monitoring middleware configured using FastAPI middleware system")
