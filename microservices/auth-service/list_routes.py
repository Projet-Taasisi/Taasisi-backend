import sys
import os

# Ajouter app au path
sys.path.append(os.getcwd())

from app.main import app


def list_routes():
    print(f"{'METHOD':<10} {'PATH':<50} {'NAME'}")
    print("-" * 75)
    for route in app.routes:
        if hasattr(route, "methods") and hasattr(route, "path"):
            methods = ", ".join(route.methods)
            print(f"{methods:<10} {route.path:<50} {route.name}")


if __name__ == "__main__":
    list_routes()
